"""Offline evidence attachment to exact saved ticket legs; never release authority.

This contract checks supplied identity, source and clock declarations. It neither
fetches sources nor authenticates the contents represented by a supplied hash.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import timezone

from .core import canonical
from .tickets import clock

SCHEMA = "FAMILY_TICKET_EVIDENCE_V1"
RESULT_SCHEMA = "FAMILY_TICKET_EVIDENCE_ASSESSMENT_V1"
EVIDENCE_TYPES = {"AVAILABILITY", "ROLE"}
EVIDENCE_CLASSES = {"OFFICIAL_REPORT", "DIRECT_COACH", "TEAM_RELAYED", "OBSERVED_START", "HYPOTHESIS"}
AVAILABILITY_VALUES = {"AVAILABLE", "OUT", "QUESTIONABLE", "DOUBTFUL", "PROBABLE", "INACTIVE", "SUSPENDED", "LIMITED"}
UNKNOWN = {"", "null", "none", "nan", "unknown", "n/a", "na", "unresolved", "missing", "pending", "tbd", "?", "true", "false", "not available", "not applicable"}
MUTABLE_TICKET_FIELDS = {"legs", "status", "latest_observed_at", "cash_returned", "updates"}
MUTABLE_LEG_FIELDS = {"status", "latest_observed_at", "cash_returned", "updates"}


class _Reject(ValueError):
    """A retained row-level rejection with a machine-readable reason."""


def _text(value, field):
    if (not isinstance(value, str) or value != value.strip()
            or value.casefold() in UNKNOWN or len(value) > 2000):
        raise _Reject(field + "_MISSING_OR_INVALID")
    return value


def _time(value, field):
    try:
        return clock(value).astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError) as exc:
        raise _Reject(field + "_MISSING_OR_INVALID") from exc


def _target(row):
    if not isinstance(row, dict):
        raise _Reject("ROW_MUST_BE_OBJECT")
    ticket_id = _text(row.get("ticket_id"), "TICKET_ID")
    leg = row.get("leg")
    if type(leg) is not int or leg < 1:
        raise _Reject("LEG_MUST_BE_POSITIVE_INTEGER")
    return ticket_id, leg


def _safe_target(row):
    try:
        return _target(row)
    except _Reject:
        return None


def contract_fingerprint(ticket, leg_number):
    """Hash immutable saved ticket fields and one exact leg, excluding results.

    Supply the normalized ticket from TicketStore.snapshot(). Result observations
    do not change this hash; changing a threshold, receipt, stake or ID does.
    """
    if not isinstance(ticket, dict):
        raise ValueError("Ticket must be an object")
    _text(ticket.get("id"), "TICKET_ID")
    legs = ticket.get("legs")
    if (type(leg_number) is not int or not isinstance(legs, list)
            or not 1 <= leg_number <= len(legs) or not isinstance(legs[leg_number - 1], dict)):
        raise ValueError("Unknown ticket leg")
    leg = legs[leg_number - 1]
    _text(leg.get("name"), "SELECTION")
    _text(leg.get("market"), "MARKET")
    body = {"schema": "FAMILY_EXACT_LEG_V1", "leg_number": leg_number,
            "ticket": {k: v for k, v in ticket.items() if k not in MUTABLE_TICKET_FIELDS},
            "leg": {k: v for k, v in leg.items() if k not in MUTABLE_LEG_FIELDS}}
    try:
        return hashlib.sha256(canonical(body)).hexdigest()
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("Ticket contract must be finite JSON") from exc


def _event(row):
    if not isinstance(row, dict):
        raise _Reject("EVENT_MUST_BE_OBJECT")
    out = deepcopy(row)
    for field in ("provider", "id", "league", "home_team_id", "away_team_id"):
        out[field] = _text(row.get(field), "EVENT_" + field.upper())
    if out["league"] not in {"NBA", "NHL"}:
        raise _Reject("UNSUPPORTED_LEAGUE")
    if out["home_team_id"] == out["away_team_id"]:
        raise _Reject("EVENT_TEAMS_MUST_DIFFER")
    start = _time(row.get("starts_at"), "EVENT_START")
    out["starts_at"] = start.isoformat()
    return out, start


def _subject(row, event):
    if not isinstance(row, dict):
        raise _Reject("SUBJECT_MUST_BE_OBJECT")
    out = deepcopy(row)
    for field in ("kind", "provider", "id", "team_id"):
        out[field] = _text(row.get(field), "SUBJECT_" + field.upper())
    if out["kind"] not in {"PLAYER", "TEAM"}:
        raise _Reject("UNSUPPORTED_SUBJECT_KIND")
    if out["provider"] != event["provider"]:
        raise _Reject("SUBJECT_PROVIDER_MISMATCH")
    if out["team_id"] not in {event["home_team_id"], event["away_team_id"]}:
        raise _Reject("SUBJECT_TEAM_NOT_IN_EVENT")
    if out["kind"] == "TEAM" and out["id"] != out["team_id"]:
        raise _Reject("TEAM_SUBJECT_ID_MISMATCH")
    return out


def _source(row, decision, max_age_hours):
    if not isinstance(row, dict):
        raise _Reject("SOURCE_MUST_BE_OBJECT")
    _text(row.get("id"), "SOURCE_ID")
    _text(row.get("locator"), "SOURCE_LOCATOR")
    if not isinstance(row.get("sha256"), str) or not re.fullmatch(r"[0-9a-fA-F]{64}", row["sha256"]):
        raise _Reject("SOURCE_HASH_MISSING_OR_INVALID")
    published = _time(row.get("published_at"), "SOURCE_PUBLISHED_AT")
    captured = _time(row.get("captured_at"), "SOURCE_CAPTURED_AT")
    if captured > decision:
        raise _Reject("SOURCE_CAPTURED_AFTER_DECISION")
    if published > captured:
        raise _Reject("SOURCE_PUBLICATION_AFTER_CAPTURE")
    if (decision - published).total_seconds() / 3600 > max_age_hours:
        raise _Reject("STALE_SOURCE_PUBLICATION")
    # These clocks remain separate. In particular, a recent capture or edit can
    # never fill an unknown publication clock or refresh an old report clock.
    for field in ("report_at", "modified_at"):
        if row.get(field) is None:
            continue
        moment = _time(row[field], "SOURCE_" + field.upper())
        if moment > captured:
            raise _Reject("SOURCE_" + field.upper() + "_AFTER_CAPTURE")
        if field == "report_at" and (decision - moment).total_seconds() / 3600 > max_age_hours:
            raise _Reject("STALE_SOURCE_REPORT")
    if row.get("capture_status", "CAPTURED") not in ("CAPTURED", "SUCCESS"):
        raise _Reject("SOURCE_CAPTURE_NOT_SUCCESSFUL")


def _row_contract(row, target, expected_hash, decision, max_age_hours):
    if _target(row) != target:
        raise _Reject("TARGET_MISMATCH")
    if row.get("contract_sha256") != expected_hash:
        raise _Reject("CONTRACT_FINGERPRINT_MISMATCH")
    event, starts_at = _event(row.get("event"))
    if decision >= starts_at:
        raise _Reject("DECISION_NOT_PREGAME")
    subject = _subject(row.get("subject"), event)
    _source(row.get("source"), decision, max_age_hours)
    return event, subject


def _rejection(index, row, reason):
    return {"index": index, "reasons": [reason], "record": deepcopy(row)}


def assess(snapshot, bundle, *, decision_at, max_age_hours=24):
    """Return deterministic attachment/missingness evidence without any writes.

    Header/snapshot failures raise ValueError. Bad individual declarations are
    retained in rejected_* arrays, so one malformed row cannot erase the rest.
    """
    if not isinstance(snapshot, dict) or snapshot.get("integrity") != "PASS_LOCAL_CHAIN_ONLY":
        raise ValueError("A locally chain-checked TicketStore snapshot is required")
    if not isinstance(bundle, dict) or bundle.get("schema") != SCHEMA:
        raise ValueError("Expected " + SCHEMA)
    if not isinstance(bundle.get("bindings"), list) or not isinstance(bundle.get("observations"), list):
        raise ValueError("Bindings and observations must be lists")
    if isinstance(max_age_hours, bool) or not isinstance(max_age_hours, (int, float)):
        raise ValueError("max_age_hours must be finite and positive")
    try:
        valid_age = math.isfinite(max_age_hours) and max_age_hours > 0
    except OverflowError as exc:
        raise ValueError("max_age_hours must be finite and positive") from exc
    if not valid_age:
        raise ValueError("max_age_hours must be finite and positive")
    try:
        canonical(snapshot)
        canonical(bundle)
        decision = _time(decision_at, "DECISION_AT")
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("Inputs must be finite JSON with an offset-aware decision clock") from exc
    tickets = snapshot.get("tickets")
    if not isinstance(tickets, list):
        raise ValueError("Snapshot tickets must be a list")
    ticket_ids, targets, rows = set(), {}, []
    for ticket in tickets:
        if not isinstance(ticket, dict):
            raise ValueError("Snapshot ticket must be an object")
        ticket_id = _text(ticket.get("id"), "TICKET_ID")
        if ticket_id in ticket_ids:
            raise ValueError("Duplicate snapshot ticket ID")
        ticket_ids.add(ticket_id)
        if not isinstance(ticket.get("legs"), list) or not ticket["legs"]:
            raise ValueError("Snapshot ticket legs required")
        for leg_no in range(1, len(ticket["legs"]) + 1):
            key = ticket_id, leg_no
            row = {"ticket_id": ticket_id, "leg": leg_no,
                   "contract_sha256": contract_fingerprint(ticket, leg_no),
                   "binding_status": "MISSING", "binding": None,
                   "status": "HOLD", "reasons": [], "accepted_observations": [],
                   "coverage": {"AVAILABILITY": 0, "ROLE": 0},
                   "missing_evidence": ["AVAILABILITY", "ROLE"]}
            try:
                if _time(ticket.get("source_as_of"), "TICKET_SOURCE_AS_OF") > decision:
                    row["reasons"].append("TICKET_KNOWN_AFTER_DECISION")
            except _Reject as exc:
                row["reasons"].append(str(exc))
            targets[key] = row
            rows.append(row)
    binding_counts = Counter(k for r in bundle["bindings"] if (k := _safe_target(r)) is not None)
    rejected_bindings, rejected_observations, bindings = [], [], {}
    for index, raw in enumerate(bundle["bindings"]):
        key = _safe_target(raw)
        try:
            key = _target(raw)
            if key not in targets:
                raise _Reject("UNKNOWN_TICKET_LEG")
            target = targets[key]
            if binding_counts[key] != 1:
                raise _Reject("DUPLICATE_BINDING_TARGET")
            if target["reasons"]:
                raise _Reject(target["reasons"][0])
            event, subject = _row_contract(raw, key, target["contract_sha256"], decision, max_age_hours)
            bindings[key] = event, subject
            target["binding"] = deepcopy(raw)
            target["binding_status"] = "ACCEPTED"
        except _Reject as exc:
            rejected_bindings.append(_rejection(index, raw, str(exc)))
            if key in targets:
                targets[key]["binding_status"] = "REJECTED"
                targets[key]["reasons"].append(str(exc))
    observation_counts = Counter(r.get("id") for r in bundle["observations"]
                                 if isinstance(r, dict) and isinstance(r.get("id"), str))
    admitted = []
    for index, raw in enumerate(bundle["observations"]):
        key = _safe_target(raw)
        try:
            key = _target(raw)
            ident = _text(raw.get("id"), "OBSERVATION_ID")
            if observation_counts[ident] != 1:
                raise _Reject("DUPLICATE_OBSERVATION_ID")
            if key not in targets:
                raise _Reject("UNKNOWN_TICKET_LEG")
            if key not in bindings:
                raise _Reject("NO_ACCEPTED_BINDING")
            target = targets[key]
            event, subject = _row_contract(raw, key, target["contract_sha256"], decision, max_age_hours)
            if event != bindings[key][0]:
                raise _Reject("EVENT_MISMATCH")
            if subject != bindings[key][1]:
                raise _Reject("SUBJECT_MISMATCH")
            evidence_type = _text(raw.get("evidence_type"), "EVIDENCE_TYPE")
            evidence_class = _text(raw.get("evidence_class"), "EVIDENCE_CLASS")
            if evidence_type not in EVIDENCE_TYPES:
                raise _Reject("UNSUPPORTED_EVIDENCE_TYPE")
            if evidence_class not in EVIDENCE_CLASSES:
                raise _Reject("UNSUPPORTED_EVIDENCE_CLASS")
            if evidence_class == "HYPOTHESIS":
                raise _Reject("HYPOTHESIS_NOT_ADMISSIBLE")
            if evidence_class == "OBSERVED_START":
                raise _Reject("FUTURE_START_CANNOT_BE_OBSERVED_PREGAME")
            value = _text(raw.get("value"), "EVIDENCE_VALUE")
            if evidence_type == "AVAILABILITY" and value.upper() not in AVAILABILITY_VALUES:
                raise _Reject("UNKNOWN_AVAILABILITY_VALUE")
            if not isinstance(raw.get("conflicts"), list):
                raise _Reject("CONFLICTS_MUST_BE_EXPLICIT_LIST")
            if raw["conflicts"]:
                raise _Reject("UNRESOLVED_SOURCE_CONFLICT")
            admitted.append((index, key, raw))
        except _Reject as exc:
            rejected_observations.append(_rejection(index, raw, str(exc)))
            if key in targets:
                targets[key]["reasons"].append(str(exc))
    availability_values = defaultdict(set)
    for _, key, raw in admitted:
        if raw["evidence_type"] == "AVAILABILITY":
            availability_values[key].add(raw["value"].upper())
    for index, key, raw in admitted:
        if raw["evidence_type"] == "AVAILABILITY" and len(availability_values[key]) > 1:
            reason = "CONFLICTING_AVAILABILITY_OBSERVATIONS"
            rejected_observations.append(_rejection(index, raw, reason))
            targets[key]["reasons"].append(reason)
            continue
        targets[key]["accepted_observations"].append(deepcopy(raw))
    for row in rows:
        if row["binding_status"] == "MISSING":
            row["reasons"].append("MISSING_SOURCE_BACKED_BINDING")
        for observation in row["accepted_observations"]:
            row["coverage"][observation["evidence_type"]] += 1
        row["missing_evidence"] = [kind for kind in sorted(EVIDENCE_TYPES) if row["coverage"][kind] == 0]
        row["reasons"].extend("MISSING_" + kind + "_EVIDENCE" for kind in row["missing_evidence"])
        row["reasons"] = sorted(set(row["reasons"]))
        blocked = any(not reason.startswith("MISSING_") for reason in row["reasons"])
        if row["binding_status"] == "ACCEPTED" and row["accepted_observations"] and not blocked:
            row["status"] = "EVIDENCE_ATTACHED_NO_CLEARANCE"
    rejected_observations.sort(key=lambda row: row["index"])
    fully_attached = bool(rows) and all(row["status"] == "EVIDENCE_ATTACHED_NO_CLEARANCE" for row in rows)
    return {"schema": RESULT_SCHEMA, "decision_at": decision.isoformat(),
            "max_age_hours": max_age_hours,
            "freshness_policy": "CONFIGURED_OPERATIONAL_LIMIT_NOT_PREDICTIVE_VALIDATION",
            "input_sha256": hashlib.sha256(canonical(bundle)).hexdigest(),
            "status": "EVIDENCE_ATTACHED_NO_CLEARANCE" if fully_attached and not rejected_bindings and not rejected_observations else "GAPS",
            "release": "HOLD", "vault": "NO_PROMOTION", "automatic_clearance": False,
            "independent_reviews": "NOT_RECEIVED", "source_authenticity": "NOT_VERIFIED",
            "source_bytes_verified": False, "identity_authenticated": False,
            "legs": rows, "rejected_bindings": rejected_bindings,
            "rejected_observations": rejected_observations,
            "coverage": {"total_legs": len(rows),
                         "bound_legs": sum(row["binding_status"] == "ACCEPTED" for row in rows),
                         "legs_with_evidence": sum(bool(row["accepted_observations"]) for row in rows),
                         "accepted_observations": sum(len(row["accepted_observations"]) for row in rows),
                         "availability_legs": sum(bool(row["coverage"]["AVAILABILITY"]) for row in rows),
                         "role_legs": sum(bool(row["coverage"]["ROLE"]) for row in rows)},
            "limitations": ["Supplied IDs and hashes are declarations, not authenticated source verification",
                            "No name-based joins or cross-provider ID inference",
                            "Missing evidence remains unknown; attached evidence never establishes health or readiness",
                            "Role evidence classes are retained; no causal replacement claim is inferred",
                            "No forecasts, settlement changes, wagers, or independent release approvals"]}
