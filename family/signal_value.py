"""Chronological, train-only value scoring for a declared binary role signal.

No source acquisition, file access, ticket-probability conversion, or release
authority lives here. Bootstrap uncertainty is conditional on one fixed fit.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import math
import random

SCHEMA = "FAMILY_SIGNAL_VALUE_V1"
LOG_LOSS_EPSILON = 1e-15
METRICS = ("brier", "log_loss", "accuracy")


def _safe(value, active=None):
    """Retain malformed records in JSON-safe form without changing the input."""
    active = set() if active is None else active
    if type(value) is int and value.bit_length() > 128:
        return {"oversized_integer_hex": hex(value)}
    if isinstance(value, float) and not math.isfinite(value):
        return {"non_finite_number": str(value)}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (dict, list, tuple)):
        if id(value) in active:
            return {"invalid_cycle": True}
        active.add(id(value))
        result = ({("integer_key:" + hex(k) if type(k) is int and k.bit_length() > 128 else str(k)): _safe(v, active) for k, v in value.items()}
                  if isinstance(value, dict) else [_safe(v, active) for v in value])
        active.remove(id(value))
        return result
    return {"unsupported_type": type(value).__name__}


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip() and len(value) <= 2000


def _scores(probability, outcome):
    clipped = min(1 - LOG_LOSS_EPSILON, max(LOG_LOSS_EPSILON, probability))
    return {"brier": (probability - outcome) ** 2,
            "log_loss": -(outcome * math.log(clipped) + (1 - outcome) * math.log1p(-clipped)),
            "accuracy": int((probability >= 0.5) == bool(outcome))}


def _average(values):
    return math.fsum(values) / len(values) if values else None


def _quantile(values, probability):
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lo, hi = math.floor(position), math.ceil(position)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (position - lo)


def evaluate_signal(records, *, train_season, test_season, bootstrap_samples=1000,
                    seed=20261020, outcome_scope="UNBOUND_BINARY_OUTCOME"):
    """Fit on one earlier season and compare paired scores on one later season.

    Records contain record_id, season, cluster_id, group and outcome (0/1/None).
    Invalid global parameters raise ValueError. Invalid individual records are
    retained with errors; duplicate IDs reject every occurrence. Unseen test
    groups are unscored, never silently given the global prediction.
    """
    if (type(train_season) is not int or type(test_season) is not int
            or train_season <= 0 or test_season <= 0 or train_season >= test_season):
        raise ValueError("Distinct positive integer seasons in chronological order are required")
    if train_season.bit_length() > 128 or test_season.bit_length() > 128:
        raise ValueError("Season integers exceed the supported JSON-safe parameter size")
    if type(bootstrap_samples) is not int or not 1 <= bootstrap_samples <= 10000:
        raise ValueError("bootstrap_samples must be an integer from 1 through 10000")
    if type(seed) is not int or not 0 <= seed <= 2**64 - 1:
        raise ValueError("seed must be an unsigned 64-bit integer")
    if not _text(outcome_scope):
        raise ValueError("A nonempty outcome_scope string is required")
    if not isinstance(records, (list, tuple)):
        raise ValueError("records must be a list or tuple of record objects")

    id_counts = Counter(raw.get("record_id") for raw in records
                        if isinstance(raw, dict) and isinstance(raw.get("record_id"), str))
    rows = []
    for index, raw in enumerate(records):
        row = {"index": index, "source_record": _safe(raw), "record_id": None,
               "season": None, "cluster_id": None, "group": None, "outcome": None,
               "season_role": None, "status": "REJECTED", "errors": [],
               "baseline_probability": None, "candidate_probability": None,
               "scores": None, "improvement": None}
        if not isinstance(raw, dict):
            row["errors"].append("RECORD_NOT_OBJECT")
            rows.append(row)
            continue
        for field in ("record_id", "season", "cluster_id", "group", "outcome"):
            row[field] = _safe(raw.get(field))
        for field in ("record_id", "cluster_id", "group"):
            if not _text(raw.get(field)):
                row["errors"].append(field.upper() + "_INVALID")
        if type(raw.get("season")) is not int or raw["season"] <= 0:
            row["errors"].append("SEASON_INVALID")
        if "outcome" not in raw:
            row["errors"].append("OUTCOME_FIELD_MISSING")
        elif raw["outcome"] is not None and (type(raw["outcome"]) is not int or raw["outcome"] not in (0, 1)):
            row["errors"].append("OUTCOME_INVALID")
        if isinstance(raw.get("record_id"), str) and id_counts[raw["record_id"]] > 1:
            row["errors"].append("DUPLICATE_RECORD_ID")
        if not row["errors"]:
            row["season_role"] = "TRAIN" if raw["season"] == train_season else "TEST" if raw["season"] == test_season else "OTHER"
            row["status"] = ("OTHER_SEASON" if row["season_role"] == "OTHER" else
                             "UNKNOWN_OUTCOME" if raw["outcome"] is None else
                             "TRAINED" if row["season_role"] == "TRAIN" else "PENDING_TEST")
        rows.append(row)

    train_rows = [row for row in rows if row["status"] == "TRAINED"]
    baseline = _average([row["outcome"] for row in train_rows])
    train_groups = defaultdict(list)
    for row in train_rows:
        train_groups[row["group"]].append(row)
    fits = {group: {"count": len(group_rows), "positives": sum(r["outcome"] for r in group_rows),
                    "probability": _average([r["outcome"] for r in group_rows]),
                    "record_ids": [r["record_id"] for r in group_rows]}
            for group, group_rows in sorted(train_groups.items())}
    for row in train_rows:
        row["baseline_probability"] = baseline
        row["candidate_probability"] = fits[row["group"]]["probability"]

    scored = []
    for row in rows:
        if row["status"] != "PENDING_TEST":
            continue
        if baseline is None:
            row["status"] = "UNSCORED_NO_TRAINING_DATA"
            row["errors"].append("NO_VALID_TRAINING_OUTCOMES")
        elif row["group"] not in fits:
            row["status"] = "UNSCORED_UNKNOWN_GROUP"
            row["errors"].append("GROUP_ABSENT_FROM_VALID_TRAINING_DATA")
        else:
            probability = fits[row["group"]]["probability"]
            base_score = _scores(baseline, row["outcome"])
            candidate_score = _scores(probability, row["outcome"])
            row.update(status="SCORED", baseline_probability=baseline, candidate_probability=probability,
                       scores={"baseline": base_score, "candidate": candidate_score},
                       improvement={metric: (candidate_score[metric] - base_score[metric] if metric == "accuracy"
                                             else base_score[metric] - candidate_score[metric]) for metric in METRICS})
            scored.append(row)
    evaluation = {"status": "SCORED" if scored else "NO_SCORED_TEST_ROWS", "scored_count": len(scored),
                  "scored_record_ids": [r["record_id"] for r in scored],
                  "comparison": "SAME_SCORED_TEST_ROWS_ONLY", "baseline": {}, "candidate": {}, "improvement": {}}
    for metric in METRICS:
        for method in ("baseline", "candidate"):
            evaluation[method][metric] = _average([r["scores"][method][metric] for r in scored])
        evaluation["improvement"][metric] = _average([r["improvement"][metric] for r in scored])
    observed_test = [r for r in rows if not any(e in r["errors"] for e in ("RECORD_NOT_OBJECT", "RECORD_ID_INVALID", "CLUSTER_ID_INVALID", "GROUP_INVALID", "SEASON_INVALID", "OUTCOME_INVALID", "OUTCOME_FIELD_MISSING", "DUPLICATE_RECORD_ID"))
                     and r["season_role"] == "TEST" and r["outcome"] is not None]
    scored_overall_rate = _average([r["outcome"] for r in scored])
    test_overall_rate = _average([r["outcome"] for r in observed_test])
    per_group = []
    all_groups = sorted({r["group"] for r in rows if r["season_role"] in ("TRAIN", "TEST") and _text(r["group"])})
    for group in all_groups:
        training = train_groups.get(group, [])
        testing = [r for r in observed_test if r["group"] == group]
        group_scored = [r for r in scored if r["group"] == group]
        probability = fits.get(group, {}).get("probability")
        observed = _average([r["outcome"] for r in testing])
        per_group.append({"group": group, "train_count": len(training),
                          "train_record_ids": [r["record_id"] for r in training],
                          "test_count": len(testing), "test_record_ids": [r["record_id"] for r in testing],
                          "scored_count": len(group_scored), "train_probability": probability,
                          "baseline_train_probability": baseline, "test_observed_rate": observed,
                          "train_lift_vs_global_pp": 100 * (probability - baseline) if probability is not None and baseline is not None else None,
                          "test_lift_vs_scored_overall_pp": 100 * (observed - scored_overall_rate) if group_scored and observed is not None and scored_overall_rate is not None else None,
                          "test_lift_vs_all_valid_test_overall_pp": 100 * (observed - test_overall_rate) if observed is not None and test_overall_rate is not None else None,
                          "calibration_gap_pp": 100 * (observed - probability) if observed is not None and probability is not None else None,
                          "unknown_train_count": sum(r["group"] == group and r["season_role"] == "TRAIN" and r["status"] == "UNKNOWN_OUTCOME" for r in rows),
                          "unknown_test_count": sum(r["group"] == group and r["season_role"] == "TEST" and r["status"] == "UNKNOWN_OUTCOME" for r in rows)})

    clusters = defaultdict(list)
    for row in scored:
        clusters[row["cluster_id"]].append(row)
    cluster_ids = sorted(clusters)
    cluster_totals = [(len(clusters[c]), {metric: math.fsum(r["improvement"][metric] for r in clusters[c]) for metric in METRICS})
                      for c in cluster_ids]
    draws = {metric: [] for metric in METRICS}
    rng = random.Random(seed)
    if len(cluster_totals) >= 2:
        for _ in range(bootstrap_samples):
            selected = rng.choices(cluster_totals, k=len(cluster_totals))
            count = sum(cluster[0] for cluster in selected)
            for metric in METRICS:
                draws[metric].append(math.fsum(cluster[1][metric] for cluster in selected) / count)
    bootstrap = {"status": "COMPUTED" if len(cluster_totals) >= 2 else "INSUFFICIENT_CLUSTERS" if scored else "NO_SCORED_TEST_ROWS",
                 "cluster_unit": "cluster_id", "cluster_ids": cluster_ids,
                 "cluster_count": len(cluster_ids), "test_row_count": len(scored),
                 "fixed_fit": True, "refit_train": False, "resamples": bootstrap_samples if len(cluster_totals) >= 2 else 0,
                 "requested_resamples": bootstrap_samples, "seed": seed, "confidence_level": 0.95,
                 "interval_method": "LINEAR_PERCENTILE_OVER_RESAMPLED_TEST_CLUSTERS",
                 "improvement_intervals": {metric: {"lower": _quantile(draws[metric], 0.025),
                                                    "upper": _quantile(draws[metric], 0.975)} for metric in METRICS},
                 "conditioning": "Training fit held fixed; all paired rows of each selected test cluster travel together",
                 "warning": "Between-cluster uncertainty requires at least two test clusters" if len(cluster_totals) == 1 else None,
                 "limitation": "Conditional test-cluster sensitivity only; does not include training-fit or model-selection uncertainty"}
    counts = Counter(row["status"] for row in rows)
    return {"schema": SCHEMA, "parameters": {"train_season": train_season, "test_season": test_season,
                                               "bootstrap_samples": bootstrap_samples, "seed": seed,
                                               "outcome_scope": outcome_scope, "log_loss_epsilon": LOG_LOSS_EPSILON,
                                               "positive_prediction_rule": "probability >= 0.5"},
            "fit": {"status": "FITTED" if train_rows else "NO_VALID_TRAIN_ROWS", "train_count": len(train_rows),
                    "baseline_probability": baseline, "groups": fits,
                    "group_probabilities": {group: fit["probability"] for group, fit in fits.items()},
                    "record_ids": [row["record_id"] for row in train_rows],
                    "method": "Unsmoothed empirical rates on train_season only"},
            "evaluation": evaluation, "per_group": per_group, "rows": rows, "bootstrap": bootstrap,
            "exclusions": {"input_count": len(rows), "counts_by_status": dict(sorted(counts.items())),
                           "rejected_count": counts["REJECTED"], "unknown_outcome_count": counts["UNKNOWN_OUTCOME"],
                           "other_season_count": counts["OTHER_SEASON"],
                           "unscored_test_count": counts["UNSCORED_NO_TRAINING_DATA"] + counts["UNSCORED_UNKNOWN_GROUP"],
                           "unknown_outcomes_in_other_seasons": sum(r["status"] == "OTHER_SEASON" and r["outcome"] is None for r in rows)},
            "release": "HOLD", "automatic_clearance": False,
            "ticket_leg_probability": None, "outcome_scope": outcome_scope,
            "limitations": ["This evaluates a declared binary role signal, not a ticket-leg win probability",
                            "Retrospective chronological scoring on the supplied records is not untouched external validation",
                            "Unsmoothed group rates can be unstable in small groups; no tuning or shrinkage is performed",
                            "Positive loss improvement can occur with unchanged threshold accuracy",
                            "Bootstrap intervals condition on one fixed train fit and supplied cluster identities",
                            "Same-source dependence, selection bias and unavailable outcomes can remain",
                            "No odds, ROI, market value, medical clearance, causal effect or release approval is established"]}
