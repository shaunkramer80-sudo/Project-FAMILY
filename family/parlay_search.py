"""Compare single/cross-game moneyline scenarios against a return target.

A product of marginal model probabilities is optional and explicitly hypothetical.
Neither model agreement nor calculated positive EV establishes a betting edge.
"""
from itertools import combinations
import math

from .game_model import stamp
from .parlay_value import evaluate_parlay


def american_decimal(odds):
    if type(odds) is not int or abs(odds) < 100:
        raise ValueError("American odds must be an integer with magnitude at least 100")
    return 1+odds/100 if odds > 0 else 1+100/abs(odds)


def compare_tickets(report, offers, *, decision_at, minimum_return=2.0,
                    max_legs=2, independence_scenario=False, max_quote_age_minutes=60):
    if type(max_legs) is not int or not 1 <= max_legs <= 3:
        raise ValueError("Choose one, two or three legs")
    if type(minimum_return) not in (int, float) or not math.isfinite(minimum_return) or minimum_return <= 1:
        raise ValueError("Minimum return must exceed the stake")
    if type(max_quote_age_minutes) is not int or max_quote_age_minutes < 1:
        raise ValueError("Positive quote-age policy required")
    if type(independence_scenario) is not bool:
        raise ValueError("Independence scenario must be explicitly boolean")
    if not isinstance(offers, list) or len(offers)>64:
        raise ValueError("Offers must be a list of at most 64 quotes")
    at = stamp(decision_at)
    if at < stamp(report["frozen_at"]):
        raise ValueError("Decision clock precedes frozen forecast")
    forecasts = {f["event_id"]: f for f in report["forecasts"]}
    rows, rejected, seen = [], [], set()
    for q in offers:
        if not isinstance(q, dict):
            raise ValueError("Offer must be an object")
        event, side, book = q.get("event_id"), q.get("side"), q.get("book")
        if event not in forecasts or side not in {"home", "away"} or not isinstance(book,str) or not book.strip():
            raise ValueError("Exact event, side and book required")
        key = (event, side, book)
        if key in seen:
            raise ValueError("Duplicate offer identity")
        seen.add(key)
        f = forecasts[event]
        odds = american_decimal(q.get("american_odds"))
        quoted = stamp(q["quoted_at"])
        if quoted > at:
            raise ValueError("Quote comes from after the decision")
        source = q.get("source")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("Quote source required")
        reason = None
        if stamp(f["starts_at"]) <= at:
            reason = "EVENT_STARTED"
        elif q['american_odds'] < -700:
            reason = "EXCEEDS_USER_MINUS_700_CAP"
        elif (at-quoted).total_seconds() > max_quote_age_minutes*60:
            reason = "QUOTE_STALE_UNDER_DECLARED_POLICY"
        elif f[side] != f["winner"]:
            reason = "NOT_MODEL_WINNER"
        elif f.get("unseen_teams"):
            reason = "TEAM_ABSENT_FROM_TRAINING"
        if reason:
            rejected.append({"event_id": event, "side": side, "reason": reason})
            continue
        rows.append({"key": f"{event}:{side}", "event_id": event, "side": side,
                     "team_id": f[side], "book": book, "source": source,
                     "quoted_at": q["quoted_at"], "decimal_odds": odds,
                     "model_probability": f.get("home_win_probability") if side=="home" else f.get("away_win_probability")})
    candidates = []
    for n in range(1, max_legs+1):
        for group in combinations(rows, n):
            if len({r["event_id"] for r in group}) != n or len({r["book"] for r in group}) != 1:
                continue
            price = math.prod(r["decimal_odds"] for r in group)
            if price < minimum_return:
                continue
            result = evaluate_parlay({
                "scenario_id": "|".join(r["key"] for r in group),
                "outcome_scope": "EXACT_TICKET_LEG_OUTCOME",
                "dependence": "INDEPENDENCE_SCENARIO" if independence_scenario else "UNKNOWN",
                "stake": 1, "decimal_odds": price,
                "legs": [{"leg_id": r["key"], "event_id": r["event_id"],
                          "baseline_probability": None,
                          "candidate_probability": r["model_probability"]} for r in group]})
            point = result["candidate"]["joint_probability"]
            candidates.append({"legs": list(group), "leg_count": n,
                "indicative_total_return_per_unit": price, "indicative_net_if_win": price-1,
                "net_if_loss": -1, "break_even_probability": 1/price,
                "scenario_joint_probability": point,
                "scenario_ev_per_unit": result["candidate"]["ev_per_unit_stake"],
                "scenario_positive_ev": None if point is None else result['candidate']['ev_per_unit_stake']>0,
                "joint_bounds": result["candidate"]["joint_probability_bounds"],
                "price_basis": "PRODUCT_OF_INDIVIDUAL_QUOTES_NOT_ACCEPTED_COMBINED_OFFER",
                "actual_combined_price_verified": False, "bet_recommended": False})
    candidates.sort(key=lambda c: (-(c["scenario_joint_probability"] if c["scenario_joint_probability"] is not None else c["joint_bounds"]["lower"]),
                                   -(c["scenario_ev_per_unit"] or 0),
                                   c["leg_count"], [x["key"] for x in c["legs"]]))
    return {"run_id": report["run_id"], "decision_at": decision_at,
            "goal": f"1U to at least {minimum_return:g}U total return",
            "max_legs": max_legs, "quote_age_policy_minutes": max_quote_age_minutes,
            "most_negative_allowed_american_odds": -700,
            "independence_is_assumed_not_validated": independence_scenario,
            "candidates": candidates, "excluded_offers": rejected,
            "positive_scenario_count": sum(c['scenario_positive_ev'] is True for c in candidates),
            "candidate_count": len(candidates), "validated_edge": False,
            "limitations": ["Uses frozen model estimates, not validated probabilities.",
                           "No same-game combinations or cross-book products.",
                           "The book must supply the actual combined offer before wagering.",
                           "Reaching a payout target does not establish positive value.",
                           "Ranking favors scenario win probability among return-target candidates."]}
