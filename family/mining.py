"""Replay preserved research and mine its declared historical groups.

This adapter uses the original workers and source records. It never trains a
replacement model, opens sealed holdouts, fetches current prices, or releases a bet.
"""
from __future__ import annotations

import hashlib
import csv
from collections import defaultdict
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from datetime import datetime, timezone
import zipfile

from family_edge.domain import canonical, digest, FamilyError
from family_edge.storage import Repository

ARCHIVE_SHA256 = "68ba07fb7a191f3f489ec33f9fe04f873f32628207181b250a3c28773852a368"
STAGES = ("restore_inputs.py", "score_study.py", "verify_study.py")
OFFLINE_LAUNCHER = """import runpy,socket,sys
def denied(*args,**kwargs): raise RuntimeError('Historical replay network disabled')
socket.create_connection=denied
socket.getaddrinfo=denied
socket.socket.connect=denied
socket.socket.connect_ex=denied
sys.path.insert(0,sys.argv[1])
runpy.run_path(sys.argv[1]+'/'+sys.argv[2],run_name='__main__')
"""
THRESHOLDS = {
    ("NFL", "QB", "passing_yards"): (150, 200, 250),
    ("NFL", "RB", "rushing_yards"): (20, 40, 60),
    ("NFL", "WR", "receiving_yards"): (20, 40, 60),
    ("NFL", "TE", "receiving_yards"): (20, 40, 60),
    ("NBA", "NBA", "POINTS"): (10, 15, 20),
    ("NBA", "NBA", "REBOUNDS"): (4, 6, 8),
    ("NHL", "NHL", "SHOTS_ON_GOAL"): (1, 2, 3),
}
OPPORTUNITY_CUTS = {"QB": (30, "passing attempts"), "RB": (15, "carries"),
                    "WR": (6, "targets"), "TE": (6, "targets"),
                    "NBA": (30, "minutes"), "NHL": (1080, "ice-time seconds")}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def verified_extract(archive: Path, destination: Path) -> dict:
    """Allow only the recovered, pinned public-data checkpoint; reject unsafe ZIPs."""
    archive, destination = Path(archive), Path(destination)
    if sha256(archive) != ARCHIVE_SHA256:
        raise FamilyError("Archive differs from the recovered FOUR_SPORT_BACKWARD_03 pin")
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        names = [r.filename for r in entries]
        if len(names) != len(set(names)):
            raise FamilyError("Duplicate archive members")
        for r in entries:
            p = Path(r.filename)
            if p.is_absolute() or ".." in p.parts or stat.S_ISLNK(r.external_attr >> 16):
                raise FamilyError("Unsafe archive member")
        manifest = json.loads(z.read("FILES_MANIFEST.json"))
        expected = {r["path"] for r in manifest} | {"FILES_MANIFEST.json"}
        if set(names) != expected:
            raise FamilyError("Archive member set differs from its manifest")
        for row in manifest:
            b = z.read(row["path"])
            if len(b) != row["bytes"] or hashlib.sha256(b).hexdigest() != row["sha256"]:
                raise FamilyError("Archive member integrity failure: " + row["path"])
        destination.mkdir(parents=True, exist_ok=False)
        z.extractall(destination)
    return {"archive_sha256": ARCHIVE_SHA256, "members_verified": len(manifest)}


def patterns_from_groups(groups: list[dict]) -> list[dict]:
    """Retain every predeclared group, including misses and contrary directions."""
    cells = {}
    for r in groups:
        key = tuple(r[k] for k in ("sport", "position", "stat", "tier", "phase", "bin"))
        if key in cells:
            raise FamilyError("Duplicate historical group")
        if type(r["n"]) is not int or type(r["hits"]) is not int or not 0 <= r["hits"] <= r["n"]:
            raise FamilyError("Invalid historical counts")
        if r["n"] <= 0 or abs(r["hit_rate"] - r["hits"] / r["n"]) > 1e-12:
            raise FamilyError("Historical rate/count mismatch")
        cells[key] = r
    result = []
    for (sport, position, statistic), levels in THRESHOLDS.items():
        cut, unit = OPPORTUNITY_CUTS[position]
        for tier, threshold in zip(("SILVER", "GOLD", "PLATINUM"), levels):
            epochs = {}
            for phase in ("DISCOVERY", "LATER_EVALUATION"):
                pair = {}
                for short, label in (("high", "HIGH_PRIOR_OPPORTUNITY"), ("low", "LOW_PRIOR_OPPORTUNITY")):
                    r = cells.get((sport, position, statistic, tier, phase, label))
                    if r is None:
                        raise FamilyError("Missing predeclared group; do not drop it")
                    pair[short] = {"n": r["n"], "hits": r["hits"], "misses": r["n"] - r["hits"],
                                   "observed_rate": r["hit_rate"]}
                pair["observed_difference"] = pair["high"]["observed_rate"] - pair["low"]["observed_rate"]
                epochs[phase] = pair
            result.append({"sport": sport, "position": position, "stat": statistic,
                           "operator": ">=", "threshold": threshold, "original_tier": tier,
                           "prior_three_opportunity_cut": cut, "opportunity_unit": unit,
                           "epochs": epochs,
                           "positive_direction_repeated": all(x["observed_difference"] > 0 for x in epochs.values()),
                           "status": "EXPLORATORY_HISTORICAL_ASSOCIATION",
                           "current_player_probability": None, "priced_edge": None})
    if len(cells) != len(result) * 4:
        raise FamilyError("Unaccounted historical groups")
    return result


def date_block_contrasts(path: Path) -> dict:
    """Declared date-block uncertainty on existing exposed groups, no new model fit."""
    import numpy as np
    dates = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
    with Path(path).open(newline="") as f:
        for r in csv.DictReader(f):
            key = tuple(r[k] for k in ("sport", "position", "stat", "tier", "phase"))
            high = r["opportunity_bin"] == "HIGH_PRIOR_OPPORTUNITY"
            if r["opportunity_bin"] not in {"HIGH_PRIOR_OPPORTUNITY", "LOW_PRIOR_OPPORTUNITY"}:
                raise FamilyError("Unknown workload group in scored rows")
            cell = dates[key][r["date"]]
            offset = 0 if high else 2
            cell[offset] += 1
            cell[offset + 1] += int(r["hit"])
    result = {}
    for key, mapping in dates.items():
        a = np.array([mapping[d] for d in sorted(mapping)], dtype=np.int64)
        rng = np.random.default_rng(830)
        indexes = rng.integers(0, len(a), (2000, len(a)))
        totals = a[indexes].sum(axis=1)
        valid = (totals[:, 0] > 0) & (totals[:, 2] > 0)
        values = totals[valid, 1] / totals[valid, 0] - totals[valid, 3] / totals[valid, 2]
        result[key] = {"date_blocks": len(a), "requested_draws": 2000, "valid_draws": int(valid.sum()),
                       "high_minus_low_date_block_95_interval":
                           [float(v) for v in np.quantile(values, [.025, .975])] if len(values) else None}
    return result


def build_report(work: Path) -> dict:
    work = Path(work)
    summary = json.loads((work / "results/SUMMARY.json").read_text())
    verification = json.loads((work / "results/VERIFICATION.json").read_text())
    groups = json.loads((work / "results/OPPORTUNITY_ASSOCIATIONS.json").read_text())
    coverage = json.loads((work / "results/COVERAGE.json").read_text())
    signals = patterns_from_groups(groups)
    intervals = date_block_contrasts(work / "output/player_scores.csv")
    for signal in signals:
        for phase, epoch in signal["epochs"].items():
            key = (signal["sport"], signal["position"], signal["stat"], signal["original_tier"], phase)
            epoch["descriptive_uncertainty"] = intervals[key]
    # Existing recorded comparison errors are retained; no unsuccessful formula is hidden.
    comparisons = {"player_methods": summary["player_results"],
                   "NFL_team_turnovers": summary["NFL_turnovers"], "CFB_team_strength": summary["CFB_strength"]}
    payload = {"schema": "FAMILY_HISTORICAL_MINE_V1", "source_archive_sha256": ARCHIVE_SHA256,
               "analysis_revision": "HISTORICAL_GROUP_DATE_BLOCK_01",
               "analysis_lock_sha256": sha256(Path(__file__).resolve().parents[1] / "research/MINING_ANALYSIS_LOCK.json"),
               "scope": ["NFL", "NBA", "NHL", "CFB"], "excluded": ["MLB", "WNBA", "COLLEGE_PLAYER_PROPS"],
               "historical_games": sum(coverage["games"].values()), "coverage": coverage["games"],
               "sealed_daily_packets": summary["sealed_packets"],
               "observed_threshold_rows": summary["observed_threshold_rows"],
               "missing_candidate_stat_rows": summary["missing_candidate_stat_rows"],
               "source_group_cells": len(groups), "patterns": signals, "comparisons": comparisons,
               "original_worker_checks": verification,
               "original_source_timing": "Prior statistics assumed available next calendar date 12:00 ET; not authenticated publication clocks",
               "inspection_status": "ALREADY_INSPECTED_EXPLORATORY_REPRODUCTION",
               "college_to_nfl_career_join": "NOT_RUN_NO_VERIFIED_CAREER_TABLE_IN_THIS_CHECKPOINT",
               "historical_prices": "MISSING", "ROI": None, "causal_proof": False,
               "fortress": "HOLD", "vault": "NO_PROMOTION"}
    payload["id"] = "history-mine:" + digest(payload)
    return payload


def import_report(repo: Repository, report: dict) -> dict:
    """Use the current unmodified Repository; same content never creates duplicates."""
    if report.get("schema") != "FAMILY_HISTORICAL_MINE_V1":
        raise FamilyError("Unknown mining report schema")
    if report.get("source_archive_sha256") != ARCHIVE_SHA256 or report.get("scope") != ["NFL", "NBA", "NHL", "CFB"]:
        raise FamilyError("Unrecognized source or sport scope")
    if report.get("ROI") is not None or any(p.get("current_player_probability") is not None or p.get("priced_edge") is not None
                                            for p in report.get("patterns", [])):
        raise FamilyError("Historical counts cannot be imported as current probabilities or value")
    expected = "history-mine:" + digest({k: v for k, v in report.items() if k != "id"})
    if report.get("id") != expected:
        raise FamilyError("Mining report digest mismatch")
    if report.get("fortress") != "HOLD" or report.get("vault") != "NO_PROMOTION":
        raise FamilyError("Mining records cannot release or promote")
    repo.initialize()
    before = len(repo.rows("patterns", "historical_mine"))
    raw_hash = repo.put_raw(canonical(report))
    repo.append("patterns", "historical_mine", report["id"], report,
                datetime.now(timezone.utc).isoformat())
    if repo.get("patterns", report["id"]) != report:
        raise FamilyError("Mining exact readback failed")
    repo.append("patterns", "historical_mine", report["id"], report,
                datetime.now(timezone.utc).isoformat())
    after = len(repo.rows("patterns", "historical_mine"))
    if after not in (before, before + 1):
        raise FamilyError("Duplicate mining import")
    return {"stored_record_id": report["id"], "raw_sha256": raw_hash,
            "before": before, "after": after, "duplicate_reimport_added": 0,
            "exact_readback": True, "integration": "CURRENT_REPOSITORY_LOCAL_RUNTIME"}


def status_report(store: Path) -> dict:
    """Read-only application view of the actual mining store, not a saved demo."""
    store = Path(store)
    if not (store / "patterns.sqlite3").is_file():
        return {"status": "NOT_RUN", "records": 0}
    rows = Repository(store).rows("patterns", "historical_mine")
    if not rows:
        return {"status": "NOT_RUN", "records": 0}
    report = rows[-1]
    expected = "history-mine:" + digest({k: v for k, v in report.items() if k != "id"})
    if report.get("id") != expected:
        return {"status": "INTEGRITY_FAILED", "records": len(rows), "fortress": "HOLD"}
    return {"status": "HISTORICAL_REPORT_PRESENT", "records": len(rows), "report_id": report["id"],
            "historical_games": report["historical_games"], "sealed_daily_packets": report["sealed_daily_packets"],
            "observed_threshold_rows": report["observed_threshold_rows"],
            "missing_candidate_stat_rows": report["missing_candidate_stat_rows"],
            "patterns": len(report["patterns"]), "inspection_status": report["inspection_status"],
            "fortress": "HOLD", "vault": "NO_PROMOTION"}


def replay(archive: Path, output_root: Path, store: Path) -> dict:
    """One bounded offline reproduction; preserved parent archive remains untouched."""
    output_root = Path(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    run = output_root / datetime.now(timezone.utc).strftime("FL01_MINE_%Y%m%dT%H%M%S%fZ")
    run.mkdir(exist_ok=False)
    receipt = verified_extract(archive, run / "source")
    receipt["stages"] = []
    for script in STAGES:
        started = datetime.now(timezone.utc).isoformat()
        try:
            r = subprocess.run([sys.executable, "-c", OFFLINE_LAUNCHER, str((run / "source").resolve()), script],
                               cwd=run / "source", text=True, capture_output=True, timeout=180)
        except subprocess.TimeoutExpired as exc:
            receipt["stages"].append({"script": script, "started_utc": started, "status": "TIMEOUT"})
            (run / "EXECUTION.json").write_text(json.dumps(receipt, indent=2))
            raise FamilyError(f"{script} timed out; run preserved at {run}") from exc
        (run / (script + ".stdout")).write_text(r.stdout)
        (run / (script + ".stderr")).write_text(r.stderr)
        receipt["stages"].append({"script": script, "started_utc": started,
                                   "ended_utc": datetime.now(timezone.utc).isoformat(), "exit_code": r.returncode})
        (run / "EXECUTION.json").write_text(json.dumps(receipt, indent=2))
        if r.returncode:
            raise FamilyError(f"{script} failed; preserved diagnostics in {run}")
    report = build_report(run / "source")
    (run / "MINING_REPORT.json").write_bytes(canonical(report) + b"\n")
    receipt["integration"] = import_report(Repository(store), report)
    receipt["network"] = "DISABLED_FOR_REPLAY"
    receipt["report_sha256"] = sha256(run / "MINING_REPORT.json")
    (run / "EXECUTION.json").write_text(json.dumps(receipt, indent=2))
    return {"run_directory": str(run.resolve()), "report_id": report["id"],
            "games": report["historical_games"], "patterns": len(report["patterns"]),
            "historical_threshold_rows": report["observed_threshold_rows"],
            "integration": receipt["integration"], "fortress": "HOLD", "vault": "NO_PROMOTION"}
