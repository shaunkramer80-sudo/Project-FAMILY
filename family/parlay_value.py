"""Pure, explicit-assumption arithmetic for binary parlay value scenarios.

No supplied probability, contract hash, or scope label is authenticated here.
Marginal Frechet bounds remain visible even when an explicit dependence
scenario supplies a point estimate.  Pushes, voids, refunds and adjusted
settlements require a different payout model.
"""
from __future__ import annotations

from collections import defaultdict
import math
import re


SCHEMA = "FAMILY_PARLAY_VALUE_V1"
DEPENDENCE_MODES = {"UNKNOWN", "INDEPENDENCE_SCENARIO", "JOINT_SCENARIO"}
_SCOPE = re.compile(r"[A-Z][A-Z0-9_]{0,127}\Z")
_HASH = re.compile(r"[0-9a-fA-F]{64}\Z")
_BOUND_TOLERANCE = 1e-12


def _text(value, field):
    if (not isinstance(value, str) or not value or value != value.strip()
            or len(value) > 2000 or any(ord(c) < 32 for c in value)):
        raise ValueError(field + " must be a nonempty, trimmed string")
    return value


def _number(value, field, *, nullable=True, probability=False):
    if value is None and nullable:
        return None
    if type(value) not in (int, float):
        raise ValueError(field + " must be a finite number, not a boolean or string")
    try:
        number = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(field + " must be finite") from exc
    if not math.isfinite(number):
        raise ValueError(field + " must be finite")
    if probability and not 0.0 <= number <= 1.0:
        raise ValueError(field + " must be between zero and one")
    return number


def _finite(value, field):
    if not math.isfinite(value):
        raise ValueError(field + " exceeds finite arithmetic limits")
    return value


def _frechet(probabilities):
    """Unknown marginals range independently over [0, 1], never become zero."""
    lower = max(0.0, math.fsum(p if p is not None else 0.0
                               for p in probabilities) - (len(probabilities) - 1))
    upper = min(p if p is not None else 1.0 for p in probabilities)
    # A sum of rounded floats can exceed an exact marginal by roundoff only.
    if lower > upper and math.isclose(lower, upper, rel_tol=0.0,
                                     abs_tol=_BOUND_TOLERANCE):
        lower = upper
    return {"lower": lower, "upper": upper}


def _side(point, bounds, stake, odds, field, gaps):
    fair_odds = None
    if point is not None:
        if point == 0.0:
            gaps.add(field + "_FAIR_ODDS_UNBOUNDED")
        else:
            inverse = 1.0 / point
            if math.isfinite(inverse):
                fair_odds = inverse
            else:
                gaps.add(field + "_FAIR_ODDS_EXCEED_FLOAT_RANGE")
    unit_ev = None
    unit_bounds = None
    profit = None
    profit_bounds = None
    if odds is not None:
        unit_bounds = {name: _finite(p * odds - 1.0, field + " EV bound")
                       for name, p in bounds.items()}
        if point is not None:
            unit_ev = _finite(point * odds - 1.0, field + " EV")
        if stake is not None:
            profit_bounds = {
                name: _finite(stake * ev, field + " profit bound")
                for name, ev in unit_bounds.items()}
            if unit_ev is not None:
                profit = _finite(stake * unit_ev, field + " profit")
    return {"joint_probability": point,
            "joint_probability_bounds": dict(bounds),
            "bounds_basis": "MARGINAL_FRECHET_UNKNOWN_DEPENDENCE",
            "fair_decimal_odds": fair_odds,
            "ev_per_unit_stake": unit_ev,
            "ev_per_unit_bounds": unit_bounds,
            "expected_profit": profit,
            "expected_profit_bounds": profit_bounds}


def evaluate_parlay(payload):
    """Evaluate a declared binary scenario without approving a wager.

    Invalid input raises ValueError.  Missing probabilities, quoted odds and
    stake are retained as unknown.  No input is mutated and no I/O occurs.
    """
    if not isinstance(payload, dict):
        raise ValueError("Parlay scenario must be an object")
    scenario_id = _text(payload.get("scenario_id"), "scenario_id")
    scope = _text(payload.get("outcome_scope", "UNBOUND_BINARY_OUTCOME"),
                  "outcome_scope")
    if not _SCOPE.fullmatch(scope):
        raise ValueError("outcome_scope must be a canonical uppercase scope tag")
    dependence = payload.get("dependence", "UNKNOWN")
    if not isinstance(dependence, str) or dependence not in DEPENDENCE_MODES:
        raise ValueError("Unsupported dependence mode")
    stake = _number(payload.get("stake"), "stake")
    odds = _number(payload.get("decimal_odds"), "decimal_odds")
    if stake is not None and stake < 0.0:
        raise ValueError("stake cannot be negative")
    if odds is not None and odds <= 1.0:
        raise ValueError("decimal_odds must exceed one and include returned stake")
    supplied_assumptions = payload.get("assumptions", [])
    if not isinstance(supplied_assumptions, list):
        raise ValueError("assumptions must be a list of strings")
    assumptions = [_text(value, "assumption") for value in supplied_assumptions]
    raw_legs = payload.get("legs")
    if not isinstance(raw_legs, list) or not raw_legs:
        raise ValueError("At least one explicit leg is required")
    gaps = {"PROBABILITY_VALIDATION_NOT_ESTABLISHED",
            "VERIFIED_ACCEPTED_LEG_BINDING_NOT_ESTABLISHED"}
    if scope != "EXACT_TICKET_LEG_OUTCOME":
        gaps.add("OUTCOME_NOT_BOUND_TO_VERIFIED_TICKET_RESULT")
    if odds is None:
        gaps.add("QUOTED_DECIMAL_ODDS_UNKNOWN")
    if stake is None:
        gaps.add("STAKE_UNKNOWN")
    legs, ids, contracts = [], set(), set()
    events = defaultdict(list)
    for index, raw in enumerate(raw_legs):
        if not isinstance(raw, dict):
            raise ValueError("Every leg must be an object")
        leg_id = _text(raw.get("leg_id"), "leg_id")
        if leg_id in ids:
            raise ValueError("Duplicate leg_id")
        ids.add(leg_id)
        baseline = _number(raw.get("baseline_probability"),
                           "baseline_probability", probability=True)
        candidate = _number(raw.get("candidate_probability"),
                            "candidate_probability", probability=True)
        leg = {"leg_id": leg_id, "baseline_probability": baseline,
               "candidate_probability": candidate,
               "probability_lift_percentage_points": (
                   100.0 * (candidate - baseline)
                   if baseline is not None and candidate is not None else None)}
        if baseline is None:
            gaps.add("BASELINE_MARGINAL_UNKNOWN")
        if candidate is None:
            gaps.add("CANDIDATE_MARGINAL_UNKNOWN")
        if "contract_sha256" in raw:
            contract = _text(raw["contract_sha256"], "contract_sha256")
            if not _HASH.fullmatch(contract):
                raise ValueError("contract_sha256 must contain 64 hexadecimal characters")
            contract = contract.lower()
            if contract in contracts:
                raise ValueError("Duplicate contract_sha256 represents the same leg")
            contracts.add(contract)
            leg["contract_sha256"] = contract
        if "event_id" in raw:
            event = _text(raw["event_id"], "event_id")
            leg["event_id"] = event
            events[event].append(leg_id)
        legs.append(leg)
    shared_events = [{"event_id": event, "leg_ids": leg_ids}
                     for event, leg_ids in sorted(events.items()) if len(leg_ids) > 1]
    if shared_events:
        gaps.add("SHARED_EVENT_DEPENDENCE_NOT_VALIDATED")
    bounds = {side: _frechet([leg[side + "_probability"] for leg in legs])
              for side in ("baseline", "candidate")}
    points = {"baseline": None, "candidate": None}
    if dependence != "JOINT_SCENARIO" and "joint_probability" in payload:
        raise ValueError("joint_probability is allowed only in JOINT_SCENARIO")
    if dependence == "UNKNOWN":
        assumptions.append("Dependence unknown; no joint point estimate is asserted.")
        gaps.add("DEPENDENCE_UNKNOWN")
    elif dependence == "INDEPENDENCE_SCENARIO":
        assumptions.append("Independence is a caller-selected scenario, not verified evidence.")
        gaps.add("INDEPENDENCE_ASSUMPTION_NOT_VALIDATED")
        for side in points:
            values = [leg[side + "_probability"] for leg in legs]
            if all(value is not None for value in values):
                points[side] = math.prod(values)
                if points[side] == 0.0 and all(value > 0.0 for value in values):
                    # A floating-point underflow is not evidence of impossible
                    # joint success.  Retain uncertainty instead of a false 0.
                    points[side] = None
                    gaps.add(side.upper() + "_JOINT_PROBABILITY_UNDERFLOW")
    else:
        joint = payload.get("joint_probability")
        if (not isinstance(joint, dict) or set(joint) != {"baseline", "candidate"}):
            raise ValueError("joint_probability must contain baseline and candidate only")
        assumptions.append("Joint probabilities are caller-selected scenarios, not verified estimates.")
        gaps.add("JOINT_PROBABILITY_SCENARIO_NOT_VALIDATED")
        for side in points:
            point = _number(joint[side], side + " joint_probability", probability=True)
            if point is None:
                gaps.add(side.upper() + "_JOINT_PROBABILITY_UNKNOWN")
            elif (point < bounds[side]["lower"] - _BOUND_TOLERANCE
                  or point > bounds[side]["upper"] + _BOUND_TOLERANCE):
                raise ValueError(side + " joint_probability violates marginal Frechet bounds")
            elif point < bounds[side]["lower"] or point > bounds[side]["upper"]:
                # Accepted boundary roundoff must not put the output point
                # outside the interval printed alongside it.
                point = min(bounds[side]["upper"], max(bounds[side]["lower"], point))
                gaps.add(side.upper() + "_JOINT_BOUNDARY_ROUNDOFF_CLAMPED")
            points[side] = point
    baseline = _side(points["baseline"], bounds["baseline"], stake, odds,
                     "BASELINE", gaps)
    candidate = _side(points["candidate"], bounds["candidate"], stake, odds,
                      "CANDIDATE", gaps)
    difference = None
    relative = None
    if points["baseline"] is not None and points["candidate"] is not None:
        difference = points["candidate"] - points["baseline"]
        if points["baseline"] > 0.0:
            relative_value = 100.0 * (difference / points["baseline"])
            if math.isfinite(relative_value):
                relative = relative_value
            else:
                gaps.add("RELATIVE_PROBABILITY_LIFT_EXCEEDS_FLOAT_RANGE")
    ev_lift = None
    profit_lift = None
    if baseline["ev_per_unit_stake"] is not None and candidate["ev_per_unit_stake"] is not None:
        ev_lift = _finite(candidate["ev_per_unit_stake"] - baseline["ev_per_unit_stake"],
                          "EV lift")
    if baseline["expected_profit"] is not None and candidate["expected_profit"] is not None:
        profit_lift = _finite(candidate["expected_profit"] - baseline["expected_profit"],
                              "Profit lift")
    return {"schema": SCHEMA, "scenario_id": scenario_id,
            "status": "SCENARIO_ONLY", "outcome_scope": scope,
            "settlement_model": "BINARY_WIN_LOSS_NO_PUSH_VOID",
            "stake": stake, "decimal_odds": odds,
            "break_even_probability": 1.0 / odds if odds is not None else None,
            "leg_count": len(legs), "dependence": dependence,
            "assumptions": assumptions, "legs": legs,
            "baseline": baseline, "candidate": candidate,
            "comparison": {
                "probability_lift_percentage_points": (
                    100.0 * difference if difference is not None else None),
                "relative_probability_lift_percent": relative,
                "ev_lift_per_unit": ev_lift,
                "expected_profit_lift": profit_lift},
            "shared_event_groups": shared_events, "gaps": sorted(gaps),
            "release": "HOLD", "automatic_clearance": False,
            "scenario_only": True, "probability_validation": "NOT_ESTABLISHED",
            "limitations": [
                "Quoted total decimal odds are used directly; individual leg prices are not multiplied.",
                "Frechet intervals show all dependence compatible with supplied marginal probabilities.",
                "Joint boundary roundoff within 1e-12 is clamped to the displayed Frechet interval.",
                "Probability sources and supplied contract identifiers are not authenticated by this arithmetic.",
                "Binary win/loss model excludes pushes, voids, refunds, cash-outs and adjusted settlements.",
                "A probability uplift is distinct from observed payout performance or a validated betting edge."]}
