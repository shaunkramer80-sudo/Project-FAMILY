"""Time-ordered, shrinkage team-rating baseline; no player or betting-price inputs.

All games on the target's New York calendar day are withheld together.
Empirical win estimates use only residuals of earlier, out-of-sample forecasts.
This is an experimental baseline, not a calibrated profitable betting model.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

MODEL_ID = "TEAM_MARGIN_BASELINE_V1"
MIN_TRAIN_GAMES = 60
TEAM_PENALTY = 10.0
HOME_PRIOR = 3.0
HOME_PENALTY = 10.0
MIN_CALIBRATION_GAMES = 20
TZ = ZoneInfo("America/New_York")


def stamp(value):
    if not isinstance(value, str):
        raise ValueError("Offset-aware date required")
    when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if when.tzinfo is None or when.utcoffset() is None:
        raise ValueError("Offset-aware date required")
    return when


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Finite numeric value required")
    return float(value)


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Nonempty identity required")
    return value


def normalize(rows, *, outcomes=True):
    if not isinstance(rows, list):
        raise ValueError("Games must be a list")
    result, ids = [], set()
    for raw in rows:
        if not isinstance(raw, dict):
            raise ValueError("Game must be an object")
        ident, home, away = (text(raw.get(k)) for k in ("id", "home", "away"))
        if ident in ids or home == away:
            raise ValueError("Duplicate game or identical opponents")
        ids.add(ident)
        date = stamp(raw.get("date"))
        row = dict(raw, id=ident, home=home, away=away,
                   date=date.isoformat(), day=date.astimezone(TZ).date().isoformat())
        if type(raw.get("neutral", False)) is not bool:
            raise ValueError("Neutral must be boolean")
        row["neutral"] = raw.get("neutral", False)
        if outcomes:
            h, a = number(raw.get("home_points")), number(raw.get("away_points"))
            if min(h, a) < 0 or max(h, a) > 10000 or h != int(h) or a != int(a) or h == a:
                raise ValueError("Completed, non-tied, whole-point game scores required")
            row.update(home_points=h, away_points=a, margin=h-a)
        elif any(k in raw for k in ("home_points", "away_points", "margin", "outcome")):
            raise ValueError("Forecast event must not contain an outcome")
        result.append(row)
    return sorted(result, key=lambda r: (r["day"], r["date"], r["id"]))


def solve(matrix, target):
    """Pivoted elimination for the small positive-definite ridge system."""
    n = len(target)
    rows = [list(row)+[value] for row, value in zip(matrix, target)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < 1e-12:
            raise ValueError("Singular team-rating system")
        rows[col], rows[pivot] = rows[pivot], rows[col]
        factor = rows[col][col]
        rows[col] = [v/factor for v in rows[col]]
        for r in range(n):
            if r == col:
                continue
            factor = rows[r][col]
            if factor:
                rows[r] = [v-factor*p for v, p in zip(rows[r], rows[col])]
    return [r[-1] for r in rows]


def fit(games):
    if not games:
        raise ValueError("Training history required")
    teams = sorted({r[k] for r in games for k in ("home", "away")})
    indices = {team: i for i, team in enumerate(teams)}
    n = len(teams)+1
    matrix = [[0.0]*n for _ in range(n)]
    target = [0.0]*n
    for i in range(n):
        matrix[i][i] = TEAM_PENALTY if i < n-1 else HOME_PENALTY
    target[-1] = HOME_PENALTY*HOME_PRIOR
    for g in games:
        features = [(indices[g["home"]], 1.0), (indices[g["away"]], -1.0)]
        if not g["neutral"]:
            features.append((n-1, 1.0))
        for i, x in features:
            target[i] += x*g["margin"]
            for j, y in features:
                matrix[i][j] += x*y
    weights = solve(matrix, target)
    return {"ratings": dict(zip(teams, weights[:-1])),
            "home_advantage": weights[-1], "training_games": len(games),
            "training_max_day": max(r["day"] for r in games)}


def margin(model, event):
    return (model["ratings"].get(event["home"], 0.0)
            - model["ratings"].get(event["away"], 0.0)
            + (0 if event["neutral"] else model["home_advantage"]))


def probability(predicted_margin, residuals):
    if len(residuals) < MIN_CALIBRATION_GAMES:
        return None
    # Laplace smoothing avoids claims of certainty from a finite residual sample.
    wins = sum(r > -predicted_margin for r in residuals)
    ties = sum(r == -predicted_margin for r in residuals)
    return (wins + .5*ties + 1)/(len(residuals)+2)


def model_card():
    return {"model_id": MODEL_ID, "team_penalty": TEAM_PENALTY,
            "home_prior": HOME_PRIOR, "home_penalty": HOME_PENALTY,
            "min_train_games": MIN_TRAIN_GAMES,
            "min_calibration_games": MIN_CALIBRATION_GAMES,
            "method_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
            "clock_rule": "STRICTLY_EARLIER_AMERICA_NEW_YORK_CALENDAR_DAY",
            "source_timing": "Historical availability is assumed by prior day; not authenticated publication time",
            "probability_method": "LAPLACE_SMOOTHED_PRIOR_OUT_OF_SAMPLE_MARGIN_RESIDUALS",
            "uses_market_prices": False, "uses_player_injury_coefficients": False,
            "validated_betting_edge": False}


def _mean(values):
    return math.fsum(values)/len(values) if values else None


def replay(games):
    """Generate and score forecasts before adding each day's actual outcomes."""
    games = normalize(games)
    days = defaultdict(list)
    for game in games:
        days[game["day"]].append(game)
    history, residuals, forecasts = [], [], []
    for day, group in sorted(days.items()):
        if len(history) >= MIN_TRAIN_GAMES:
            model = fit(history)
            prior_home_probability = (sum(g["margin"] > 0 for g in history)+1)/(len(history)+2)
            pending_residuals = []
            for g in group:
                m = margin(model, g)
                p = probability(m, residuals)
                actual = int(g["margin"] > 0)
                winner = g["home"] if (p >= .5 if p is not None else m >= 0) else g["away"]
                forecasts.append({
                    "id": g["id"], "day": day, "home": g["home"], "away": g["away"],
                    "predicted_home_margin": m, "home_win_probability": p,
                    "winner": winner, "actual_home_margin": g["margin"],
                    "winner_correct": (winner == g["home"]) == bool(actual),
                    "train_count": len(history), "training_max_day": model["training_max_day"],
                    "residual_count": len(residuals),
                    "home_baseline_probability": prior_home_probability,
                    "brier": None if p is None else (p-actual)**2,
                    "baseline_brier": None if p is None else (prior_home_probability-actual)**2,
                    "absolute_error": abs(g["margin"]-m),
                    "baseline_absolute_error": abs(g["margin"]-(0 if g["neutral"] else HOME_PRIOR))})
                pending_residuals.append(g["margin"]-m)
            residuals.extend(pending_residuals)
        history.extend(group)
    paired = [r for r in forecasts if r["home_win_probability"] is not None]
    return {"model": model_card(), "evidence_type": "RETROSPECTIVE_CHRONOLOGICAL_REPLAY",
            "input_count": len(games), "warmup_excluded": len(games)-len(forecasts),
            "evaluated_games": len(forecasts), "probability_paired_games": len(paired),
            "winner_accuracy": _mean([int(r["winner_correct"]) for r in forecasts]),
            "always_home_accuracy": _mean([int(r["actual_home_margin"] > 0) for r in forecasts]),
            "margin_mae": _mean([r["absolute_error"] for r in forecasts]),
            "constant_margin_mae": _mean([r["baseline_absolute_error"] for r in forecasts]),
            "brier": _mean([r["brier"] for r in paired]),
            "home_rate_baseline_brier": _mean([r["baseline_brier"] for r in paired]),
            "forecasts": forecasts,
            "limitations": ["Previously observed historical cohort; not a blind forward test.",
                            "Same-day games share training data; results are dependent.",
                            "Injury, matchup tracking, current lineups and odds are not model features.",
                            "No historical price series: profitability cannot be evaluated."]}


def forecast(games, events, *, as_of):
    """Forecast future games without admitting target-day or post-cutoff results."""
    cutoff = stamp(as_of)
    history = normalize(games)
    targets = normalize(events, outcomes=False)
    if set(g["id"] for g in history) & set(g["id"] for g in targets):
        raise ValueError("A forecast target is already present in outcomes")
    rows = []
    # All targets on a calendar day have the same admissible history at this
    # fixed cutoff. Reuse its fit/replay, keeping event-specific margins separate.
    day_models = {}
    for event in targets:
        if stamp(event["date"]) <= cutoff:
            raise ValueError("Target has already started")
        usable = [g for g in history if g["day"] < event["day"] and stamp(g["date"]) < cutoff]
        if len(usable) < MIN_TRAIN_GAMES:
            raise ValueError("Insufficient prior-day training history")
        if event["day"] not in day_models:
            model = fit(usable)
            backtest = replay(usable)
            residuals = [g["actual_home_margin"]-g["predicted_home_margin"] for g in backtest["forecasts"]]
            day_models[event["day"]] = (model, residuals)
        model, residuals = day_models[event["day"]]
        m = margin(model, event)
        p = probability(m, residuals)
        home_pick = p >= .5 if p is not None else m >= 0
        rows.append({"event_id": event["id"], "starts_at": event["date"],
                     "home": event["home"], "away": event["away"],
                     "predicted_home_margin": m, "home_win_probability": p,
                     "away_win_probability": None if p is None else 1-p,
                     "winner": event["home"] if home_pick else event["away"],
                     "winner_probability": None if p is None else p if home_pick else 1-p,
                     "training_games": len(usable), "training_max_day": model["training_max_day"],
                     "out_of_sample_residuals": len(residuals),
                     "unseen_teams": [t for t in (event["home"], event["away"]) if t not in model["ratings"]],
                     "bet_recommended": False, "current_personnel_assessed": False})
    return {"as_of": cutoff.isoformat(), "model": model_card(), "forecasts": rows,
            "forecast_input_sha256": sha256(json.dumps({"games": games, "events": events},
                sort_keys=True, allow_nan=False).encode()).hexdigest(),
            "prediction_is_not_a_guarantee": True,
            "limitations": ["Pure team-strength baseline; requires separate current personnel review.",
                            "A market price is not used to create the forecast.",
                            "No automatic wagering or verified edge claim."]}
