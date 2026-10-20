"""Bounded bulk identity checks over explicit targets; no target discovery."""
from __future__ import annotations

from collections import Counter, defaultdict
import math
from pathlib import Path

from .core import canonical
from .ticket_binding import SourceSet, bind_player
from .ticket_evidence import contract_fingerprint
from .tickets import clock


def _key(target):
    if not isinstance(target, dict):
        return None
    ticket_id, leg = target.get("ticket_id"), target.get("leg")
    if (not isinstance(ticket_id, str) or not ticket_id.strip()
            or type(leg) is not int or leg < 1):
        return None
    return ticket_id, leg


def _record(value, active=None):
    """Keep malformed input reviewable without non-JSON paths or objects."""
    active = set() if active is None else active
    if isinstance(value, float) and not math.isfinite(value):
        return {"non_finite_number": str(value)}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, SourceSet):
        return {"manifest_path": str(value.manifest_path)}
    if isinstance(value, (list, tuple, dict)):
        if id(value) in active:
            return {"invalid_cycle": True}
        active.add(id(value))
        result = ({str(k): _record(v, active) for k, v in value.items()}
                  if isinstance(value, dict) else [_record(v, active) for v in value])
        active.remove(id(value))
        return result
    return {"unsupported_type": type(value).__name__}


def _category(message):
    text = message.casefold()
    if any(word in text for word in ("time", "date", "clock", "decision", "pregame", "capture cannot precede")):
        return "TIME"
    if any(word in text for word in ("source", "sha-256", "byte", "manifest", "symlink", "path", "endpoint", "json", "http", "content type", "capture")):
        return "SOURCE"
    if any(word in text for word in ("player", "team", "roster", "name", "identity", "id", "opponent", "event", "competition")):
        return "IDENTITY"
    return "INPUT"


def batch_bind(snapshot, targets, *, decision_at):
    """Run each explicit target, retaining errors and every untargeted leg.

    A malformed global snapshot or decision is an error. An individual malformed
    target, duplicate, unavailable source, or failed adapter check is a retained
    REJECTED attempt; independent targets continue. No inputs or files are edited.
    """
    if not isinstance(snapshot, dict) or snapshot.get("integrity") != "PASS_LOCAL_CHAIN_ONLY":
        raise ValueError("Locally chain-checked ticket snapshot required")
    if not isinstance(targets, list):
        raise ValueError("Explicit target list required")
    try:
        decision = clock(decision_at)
        canonical(snapshot)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("Finite JSON snapshot and offset-aware decision required") from exc
    tickets = snapshot.get("tickets")
    if not isinstance(tickets, list):
        raise ValueError("Snapshot tickets must be a list")
    legs, lookup, ticket_ids = [], {}, set()
    for ticket in tickets:
        if not isinstance(ticket, dict) or not isinstance(ticket.get("id"), str):
            raise ValueError("Valid snapshot ticket required")
        ticket_id = ticket["id"]
        if ticket_id in ticket_ids:
            raise ValueError("Duplicate snapshot ticket ID")
        ticket_ids.add(ticket_id)
        if not isinstance(ticket.get("legs"), list) or not ticket["legs"]:
            raise ValueError("Snapshot ticket legs required")
        for number, original in enumerate(ticket["legs"], 1):
            fingerprint = contract_fingerprint(ticket, number)
            row = {"ticket_id": ticket_id, "leg": number,
                   "contract_sha256": fingerprint, "name": original["name"],
                   "market": original["market"], "outcome": "NOT_TARGETED",
                   "reason_code": "NO_EXPLICIT_TARGET", "reason_class": "NOT_TARGETED",
                   "reason": "No source-backed target was supplied for this leg",
                   "target_indices": [], "errors": [], "binding_result": None,
                   "release": "HOLD", "automatic_clearance": False}
            lookup[(ticket_id, number)] = len(legs)
            legs.append(row)
    counts = Counter(key for target in targets if (key := _key(target)) is not None)
    attempts, binder_calls = [], 0
    for index, target in enumerate(targets):
        key = _key(target)
        row = legs[lookup[key]] if key in lookup else None
        if row is not None:
            row["target_indices"].append(index)
        attempt = {"index": index, "target": _record(target), "outcome": "REJECTED",
                   "category": "INPUT", "reason_code": None, "error": None,
                   "result_path": None}
        error = None
        if key is None:
            code, category, error = "MALFORMED_TARGET", "INPUT", "Target requires ticket_id and positive integer leg"
        elif counts[key] > 1:
            code, category, error = "DUPLICATE_TARGET_REFERENCE", "INPUT", "Every duplicate target reference was rejected"
        elif row is None:
            code, category, error = "UNKNOWN_TICKET_LEG", "IDENTITY", "Target does not identify a saved ticket leg"
        elif any(field not in target for field in ("event_id", "player_id", "sources")):
            code, category, error = "MISSING_TARGET_FIELDS", "INPUT", "Target requires event_id, player_id and sources"
        else:
            try:
                binder_calls += 1
                result = bind_player(snapshot, target["sources"], ticket_id=key[0], leg=key[1],
                                     event_id=target["event_id"], player_id=target["player_id"],
                                     decision_at=decision_at)
                if (not isinstance(result, dict)
                        or result.get("identity_state") != "LINKED_FROM_CAPTURED_PROVIDER_DATA"
                        or result.get("admission") != "HOLD"
                        or result.get("source_bytes_verified") is not True):
                    raise RuntimeError("Adapter returned an unexpected identity/release contract")
                row.update(outcome="MATCHED_IDENTITY_HOLD", reason_code="IDENTITY_LINKED_ADMISSION_HOLD",
                           reason_class="HOLD", reason="Identity linked; clinical and release requirements remain unresolved",
                           binding_result=result)
                attempt.update(outcome="MATCHED_IDENTITY_HOLD", category="HOLD",
                               reason_code="IDENTITY_LINKED_ADMISSION_HOLD",
                               result_path=f"/legs/{lookup[key]}/binding_result")
            except Exception as exc:
                error = str(exc) or type(exc).__name__
                category = _category(error) if isinstance(exc, (ValueError, OSError, TypeError, KeyError)) else "INTERNAL"
                code = "ADAPTER_REJECTED" if category != "INTERNAL" else "INTERNAL_ADAPTER_ERROR"
                attempt["error_type"] = type(exc).__name__
        if error is not None:
            attempt.update(category=category, reason_code=code, error=error)
            if row is not None:
                row.update(outcome="REJECTED", reason_code=code, reason_class=category, reason=error)
                row["errors"].append({"target_index": index, "reason_code": code,
                                      "reason_class": category, "message": error})
        attempts.append(attempt)
    gap_counts, identities, sources = Counter(), defaultdict(list), defaultdict(list)
    for row in legs:
        result = row["binding_result"]
        if result is None:
            continue
        for code in set(result.get("blockers", [])):
            gap_counts[code] += 1
        subject, event = result["subject"], result["event"]
        identities[(subject["provider"], subject["id"], subject["team_id"], event["id"])].append({"ticket_id": row["ticket_id"], "leg": row["leg"]})
        for source in result.get("supporting_sources", []):
            sources[(source["role"], source["sha256"])].append({"ticket_id": row["ticket_id"], "leg": row["leg"]})
    outcome_counts = Counter(row["outcome"] for row in legs)
    category_counts = Counter(row["reason_class"] for row in legs)
    attempt_categories = Counter(attempt["category"] for attempt in attempts)
    return {"schema": "FAMILY_TICKET_BATCH_V1", "decision_at": decision.isoformat(),
            "status": "BATCH_COMPLETE_WITH_HOLDS", "release": "HOLD", "admission": "HOLD",
            "automatic_clearance": False, "predictive_accuracy_established": False,
            "legs": legs, "attempts": attempts,
            "summary": {"portfolio_ticket_count": len(tickets), "portfolio_leg_count": len(legs),
                        "target_count": len(targets), "binder_calls": binder_calls,
                        "matched_leg_count": outcome_counts["MATCHED_IDENTITY_HOLD"],
                        "rejected_leg_count": outcome_counts["REJECTED"],
                        "not_targeted_leg_count": outcome_counts["NOT_TARGETED"],
                        "successful_target_count": sum(a["outcome"] == "MATCHED_IDENTITY_HOLD" for a in attempts),
                        "rejected_target_count": sum(a["outcome"] == "REJECTED" for a in attempts),
                        "orphan_target_count": sum(_key(t) not in lookup for t in targets),
                        "duplicate_target_count": sum(_key(t) is not None and counts[_key(t)] > 1 for t in targets),
                        "outcome_counts": dict(sorted(outcome_counts.items())),
                        "category_counts": dict(sorted(category_counts.items())),
                        "attempt_category_counts": dict(sorted(attempt_categories.items()))},
            "patterns": {"evidence_gap_counts": dict(sorted(gap_counts.items())),
                         "identity_groups": [{"provider": key[0], "player_id": key[1], "team_id": key[2],
                                              "event_id": key[3], "leg_count": len(refs), "legs": refs}
                                             for key, refs in sorted(identities.items())],
                         "shared_source_groups": [{"source_role": key[0], "sha256": key[1],
                                                   "leg_count": len(refs), "legs": refs}
                                                  for key, refs in sorted(sources.items())]},
            "limitations": ["Targets were explicitly supplied; no name-only target discovery was performed",
                            "Repeated players and sources are shared exposure/evidence, not independent tests",
                            "Counts describe identity checks and evidence gaps, not wins or forecast accuracy",
                            "Untargeted legs remain visible and unresolved",
                            "No medical clearance, source-publication inference, settlement or release approval"]}
