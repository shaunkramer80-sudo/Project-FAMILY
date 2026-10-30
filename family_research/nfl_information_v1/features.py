"""Small, inspectable receiving-usage research baseline; never a live betting model.

Identity is exact GSIS/season/team. Six preceding team games must all have an
observed player row; missing games remain missing. Current-game outcomes never
enter features. This reused historical development sample is not a holdout.
"""
from collections import defaultdict
import math
import statistics

ALLOWED_SEASONS = {2023, 2024}
POSITIONS = {"RB", "WR", "TE"}
FEATURES = ["prior6_receiving_yards", "targets_recent3_minus_previous3",
            "prior6_receiving_air_yards", "opponent_prior6_position_receiving_yards",
            "team_prior6_targets"]


def number(value):
    if value is None or value == "":
        return None
    result = float(value)
    if not math.isfinite(result):
        return None
    return result


def normalized(rows):
    result = []
    seen = set()
    for raw in rows:
        season = int(raw["season"])
        if season not in ALLOWED_SEASONS:
            raise ValueError("Only declared 2023/2024 development seasons are allowed")
        if raw["season_type"] != "REG":
            continue
        week = int(raw["week"])
        if not 1 <= week <= 18:
            raise ValueError("Invalid regular season week")
        player = raw["player_id"]
        if not player:
            continue
        key = (season, week, raw["recent_team"], player)
        if key in seen:
            raise ValueError("Duplicate exact player/week/team identity")
        seen.add(key)
        row = dict(raw, season=season, week=week)
        for field in ("targets", "receiving_yards", "receiving_air_yards", "carries",
                      "rushing_yards", "passing_yards", "attempts"):
            row[field] = number(raw.get(field))
        result.append(row)
    return result


def build_examples(raw_rows):
    rows = normalized(raw_rows)
    team_games = defaultdict(dict)
    player_games = {}
    defense = defaultdict(dict)
    for row in rows:
        season, week, team = row["season"], row["week"], row["recent_team"]
        player_games[(season, team, row["player_id"], week)] = row
        # Opponent identity also proves that a team played that week. This keeps
        # a wholly missing offensive block from silently shortening its history.
        team_games[(season, row['opponent_team'])].setdefault(week, {"targets":0.,"target_missing":True,"observed":False})
        game = team_games[(season, team)].setdefault(week, {"targets": 0., "target_missing": False,"observed":False})
        if not game['observed']:
            game['observed'] = True
            game['target_missing'] = False
        if row["targets"] is None:
            game["target_missing"] = True
        else:
            game["targets"] += row["targets"]
        # Use every known opponent game in each position denominator, including
        # a true observed zero. Do not infer zeros for absent player records.
        for position in POSITIONS:
            d = defense[(season, row["opponent_team"], position)].setdefault(week, {"yards": 0., "missing": False})
            if row["position"] == position:
                if row["receiving_yards"] is None:
                    d["missing"] = True
                else:
                    d["yards"] += row["receiving_yards"]
    examples, rejected = [], []
    for row in rows:
        if row["position"] not in POSITIONS:
            continue
        season, week, team, pid = row["season"], row["week"], row["recent_team"], row["player_id"]
        key = f"{season}:{week}:{team}:{pid}"
        weeks = sorted(w for w in team_games[(season, team)] if w < week)[-6:]
        reason = None
        if len(weeks) != 6:
            reason = "FEWER_THAN_SIX_PRIOR_TEAM_GAMES"
        prior = [player_games.get((season, team, pid, w)) for w in weeks]
        if reason is None and any(p is None for p in prior):
            reason = "MISSING_PLAYER_ROW_IN_PRIOR_TEAM_GAME"
        if reason is None and any(p[f] is None for p in prior for f in ("targets", "receiving_yards", "receiving_air_yards")):
            reason = "MISSING_PRIOR_STAT"
        opponent = row["opponent_team"]
        dw = sorted(w for w in defense[(season, opponent, row["position"])] if w < week)[-6:]
        if reason is None and (len(dw) != 6 or any(defense[(season, opponent, row["position"])][w]["missing"] for w in dw)):
            reason = "MISSING_OPPONENT_HISTORY"
        if reason is None and any(team_games[(season, team)][w]["target_missing"] for w in weeks):
            reason = "MISSING_TEAM_TARGETS"
        if reason is None and row["receiving_yards"] is None:
            reason = "MISSING_OUTCOME"
        if reason:
            rejected.append({"id": key, "reason": reason})
            continue
        avg = statistics.fmean
        x = [avg(p["receiving_yards"] for p in prior),
             avg(p["targets"] for p in prior[-3:]) - avg(p["targets"] for p in prior[:3]),
             avg(p["receiving_air_yards"] for p in prior),
             avg(defense[(season, opponent, row["position"])][w]["yards"] for w in dw),
             avg(team_games[(season, team)][w]["targets"] for w in weeks)]
        examples.append({"id": key, "season": season, "week": week,
                         "player_id": pid, "team": team, "position": row["position"],
                         "x": x, "outcome": row["receiving_yards"],
                         "prior_weeks": weeks, "opponent_prior_weeks": dw})
    return examples, rejected


def solve(matrix, values):
    a = [list(row) + [value] for row, value in zip(matrix, values)]
    for column in range(len(values)):
        pivot = max(range(column, len(a)), key=lambda i: abs(a[i][column]))
        a[column], a[pivot] = a[pivot], a[column]
        if abs(a[column][column]) < 1e-12:
            raise ValueError("Singular fit")
        divisor = a[column][column]
        a[column] = [v / divisor for v in a[column]]
        for i in range(len(a)):
            if i != column:
                amount = a[i][column]
                a[i] = [x - amount*y for x, y in zip(a[i], a[column])]
    return [row[-1] for row in a]


def fit(train, ridge=10.0):
    if not train or any(row["season"] != 2023 for row in train):
        raise ValueError("Fit only on declared 2023 training cases")
    means = [statistics.fmean(row["x"][j] for row in train) for j in range(len(FEATURES))]
    scales = [statistics.pstdev(row["x"][j] for row in train) or 1. for j in range(len(FEATURES))]
    design = [[1.] + [(x-m)/s for x, m, s in zip(row["x"], means, scales)] for row in train]
    width = len(FEATURES)+1
    matrix = [[sum(x[i]*x[j] for x in design)+(ridge if i == j and i > 0 else 0.) for j in range(width)] for i in range(width)]
    target = [sum(x[i]*row["outcome"] for x, row in zip(design, train)) for i in range(width)]
    return {"means": means, "scales": scales, "coefficients": solve(matrix, target),
            "ridge": ridge, "training_season": 2023, "features": FEATURES}


def predict(model, x):
    z = [1.] + [(v-m)/s for v, m, s in zip(x, model["means"], model["scales"])]
    return max(0., sum(a*b for a, b in zip(z, model["coefficients"])))


def evaluate(examples):
    train = [e for e in examples if e["season"] == 2023]
    test = [e for e in examples if e["season"] == 2024]
    if not train or not test:
        raise ValueError("Both declared development seasons are required")
    model = fit(train)
    baseline = [max(0., e["x"][0]) for e in test]
    candidate = [predict(model, e["x"]) for e in test]
    mae = lambda predictions: statistics.fmean(abs(p-e["outcome"]) for p,e in zip(predictions,test))
    rmse = lambda predictions: math.sqrt(statistics.fmean((p-e["outcome"])**2 for p,e in zip(predictions,test)))
    return {"status": "RETROSPECTIVE_DEVELOPMENT_DIAGNOSTIC", "holdout": False,
            "train_count": len(train), "test_count": len(test),
            "baseline_mae_yards": mae(baseline), "candidate_mae_yards": mae(candidate),
            "mae_gain_yards": mae(baseline)-mae(candidate),
            "baseline_rmse_yards": rmse(baseline), "candidate_rmse_yards": rmse(candidate),
            "candidate_fit": model, "live_edge": None,
            "limitation": "Reused seasons and today-captured historical files; no verified pregame publication clocks, odds, calibration, independent review or profitable edge."}


def american_decimal(odds):
    if type(odds) not in (int, float) or not math.isfinite(odds) or abs(odds) < 100:
        raise ValueError("American odds must be finite and at least +/-100")
    return 1+odds/100 if odds > 0 else 1+100/abs(odds)


def market_value(probability, odds):
    if type(probability) not in (int, float) or not math.isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError("Probability must be in [0,1]")
    price = american_decimal(odds)
    return {"decimal_odds": price, "break_even_probability": 1/price,
            "expected_profit_per_unit_if_probability_correct": probability*price-1,
            "status": "CONDITIONAL_ARITHMETIC_NOT_VALIDATED_EDGE"}
