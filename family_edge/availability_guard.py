"""Mandatory event availability review for every recommendation market.

This is evidence validation, not an injury model. PASS_AVAILABILITY_ONLY does
not establish probability calibration, price value, permission or profitability.
No roster-list omission, empty feed or successful HTTP response means healthy.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

POLICY_VERSION = "FAMILY_INJURY_CHECK_20261017_V1"
CONTRACT_FIELDS = ("event_id", "league", "family", "participant", "stat",
                   "period", "settlement", "side", "line")
KEY_ROLES = {
    "CFB": {"QB1", "RB1", "WR1"}, "NFL": {"QB1", "RB1", "WR1"},
    "NHL": {"STARTING_GOALIE", "KEY_SKATER"},
    "NBA": {"STARTER1", "STARTER2", "STARTER3", "STARTER4", "STARTER5"},
    "WNBA": {"STARTER1", "STARTER2", "STARTER3", "STARTER4", "STARTER5"},
    "MLB": {"STARTING_PITCHER", "KEY_BATTER"},
}
RESOLVED = {"AVAILABLE", "OUT", "INACTIVE", "LIMITED"}
UNAVAILABLE = {"OUT", "INACTIVE"}
TRUSTED_DOMAINS = {"secsports.com", "espn.com", "nba.com", "wnba.com",
                   "nhl.com", "nfl.com", "mlb.com", "hailstate.com",
                   "lsusports.net", "ncaa.com", "pac-12.com"}


class PublicationBlocked(ValueError):
    pass


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    allow_nan=False).encode()).hexdigest()


def moment(value):
    if not isinstance(value, str):
        raise ValueError("Timestamp string required")
    value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Timezone required")
    return value


def _bytes(root, relative, sha):
    if root is None or not isinstance(relative, str):
        raise ValueError("Evidence root and relative path required")
    base = Path(root).resolve()
    p = base / relative
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError("Evidence path outside root")
    if any(x.is_symlink() for x in [p, *p.parents] if x != base.parent):
        raise ValueError("Symlink evidence not accepted")
    if not p.resolve().is_relative_to(base) or not p.is_file():
        raise ValueError("Evidence file missing")
    raw = p.read_bytes()
    if not raw or hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("Evidence bytes missing or changed")
    return raw


def assess_availability(row, as_of, evidence_root=None):
    """Fail closed; review both teams and bind the forecast to exact inputs.

    Source text is retained and hashed. Structured review is a source-linked
    extraction, not independent proof of the publisher's underlying claim.
    Review freshness: 60 minutes, tightened to 15 within 90 minutes of start.
    Status reports older than 24 hours cannot clear a recommendation. These
    are operating limits, not empirically proven predictive thresholds.
    """
    reasons = []
    def bad(code):
        if code not in reasons:
            reasons.append(code)
    result = {"policy_version": POLICY_VERSION, "status": "HOLD",
              "reasons": reasons, "availability_hash": None, "valid_until": None}
    try:
        now = moment(as_of)
        start = moment(row["starts_at"])
        if now >= start:
            bad("EVENT_STARTED")
        league = row.get("league")
        roles = KEY_ROLES.get(league)
        if roles is None:
            bad("UNSUPPORTED_LEAGUE_AVAILABILITY_POLICY")
        teams = row.get("team_ids")
        if not isinstance(teams, list) or len(teams) != 2 or len(set(teams)) != 2 or not all(isinstance(t, str) and t for t in teams):
            bad("BOTH_TEAM_IDENTITIES_REQUIRED")
            teams = []
        review = row.get("availability_review")
        if not isinstance(review, dict) or not review:
            bad("INJURY_REVIEW_MISSING")
            return result
        rh = digest(review)
        result["availability_hash"] = rh
        if review.get("schema_version") != 1:
            bad("INJURY_SCHEMA_UNSUPPORTED")
        if (review.get("event_id") != row.get("event_id") or review.get("league") != league
                or review.get("starts_at") != row.get("starts_at")
                or sorted(review.get("team_ids", [])) != sorted(teams)):
            bad("INJURY_EVENT_OR_TEAM_MISMATCH")
        checked = moment(review["checked_at"])
        ttl = timedelta(minutes=15 if start - now <= timedelta(minutes=90) else 60)
        valid_until = min(start, checked + ttl)
        result["valid_until"] = valid_until.isoformat()
        if checked > now or now >= valid_until:
            bad("INJURY_REVIEW_STALE_OR_FUTURE")
        if review.get("unresolved_reports") != [] or review.get("conflicts") != []:
            bad("INJURY_REPORT_UNRESOLVED_OR_CONFLICTING")
        sources = review.get("sources", {})
        if not isinstance(sources, dict) or not sources:
            bad("INJURY_SOURCES_MISSING")
            sources = {}
        for sid, source in sources.items():
            host = urlparse(source.get("url", "")).hostname or ""
            if not any(host == d or host.endswith("." + d) for d in TRUSTED_DOMAINS):
                bad("SOURCE_PUBLISHER_NOT_SUPPORTED")
            if source.get("capture_status") != "CAPTURED":
                bad("SOURCE_FETCH_FAILED")
            if (review.get("event_id") not in source.get("event_ids", [])
                    or not set(source.get("team_ids", [])) <= set(teams)):
                bad("SOURCE_EVENT_BINDING_INVALID")
            issued = moment(source["issued_at"])
            retrieved = moment(source["retrieved_at"])
            if not issued <= retrieved <= checked <= now or now - issued > timedelta(hours=24):
                bad("SOURCE_TIME_STALE_FUTURE_OR_UNKNOWN")
            try:
                _bytes(evidence_root, source.get("raw_path"), source.get("raw_sha256"))
            except (OSError, ValueError):
                bad("SOURCE_BYTES_MISSING_OR_CHANGED")
        checks = review.get("team_checks", {})
        players = review.get("players", [])
        if not isinstance(players, list) or not players:
            bad("KEY_PLAYER_REVIEW_MISSING")
            players = []
        seen = set()
        for p in players:
            key = (p.get("team_id"), p.get("player_id"))
            if key in seen:
                bad("PLAYER_STATUS_DUPLICATED_OR_CONFLICTING")
            seen.add(key)
            if key[0] not in teams or not key[1] or not p.get("name"):
                bad("PLAYER_IDENTITY_INCOMPLETE")
            if p.get("status_scope") != "EVENT" or p.get("status") not in RESOLVED:
                bad("PLAYER_STATUS_UNRESOLVED")
            source = sources.get(p.get("source_id"), {})
            if source.get("kind") not in {"EVENT_AVAILABILITY", "EVENT_LINEUP"}:
                bad("EVENT_SPECIFIC_STATUS_SOURCE_REQUIRED")
            if p.get("team_id") not in source.get("team_ids", []):
                bad("SOURCE_TEAM_BINDING_INVALID")
            status_time = moment(p["status_as_of"])
            if not moment(source["issued_at"]) <= status_time <= checked:
                bad("PLAYER_STATUS_TIME_INVALID")
            if now - status_time > timedelta(hours=24):
                bad("PLAYER_STATUS_STALE")
        for team in teams:
            tc = checks.get(team, {})
            if tc.get("coverage_complete") is not True:
                bad("TEAM_INJURY_REVIEW_INCOMPLETE")
            if sources.get(tc.get("injury_source_id"), {}).get("kind") != "EVENT_AVAILABILITY":
                bad("TEAM_INJURY_SOURCE_REQUIRED")
            if any(team not in sources.get(tc.get(k), {}).get("team_ids", []) for k in ("injury_source_id", "roster_source_id")):
                bad("TEAM_SOURCE_BINDING_INVALID")
            if sources.get(tc.get("roster_source_id"), {}).get("kind") not in {"DEPTH_CHART", "EVENT_LINEUP"}:
                bad("TEAM_KEY_ROLE_SOURCE_REQUIRED")
            pp = [p for p in players if p.get("team_id") == team]
            covered_roles = {r for p in pp for r in p.get("roles", [])}
            if roles and not roles <= covered_roles:
                bad("MANDATORY_KEY_ROLE_MISSING")
            # The team report's complete affected-player inventory must be
            # retained, including non-stars. An omitted injured player blocks.
            ids = tc.get("reported_injury_player_ids")
            if not isinstance(ids, list) or not set(ids) <= {p.get("player_id") for p in pp}:
                bad("REPORTED_INJURIES_NOT_FULLY_REVIEWED")
        subject = row.get("player_id")
        if row.get("family") == "player_prop":
            matches = [p for p in players if p.get("player_id") == subject]
            if not subject or len(matches) != 1:
                bad("PROP_PLAYER_STATUS_MISSING")
            elif matches[0].get("status") in UNAVAILABLE:
                bad("PROP_PLAYER_UNAVAILABLE")
        f = row.get("forecast") or row.get("validated_forecast") or {}
        if f.get("availability_hash") != rh:
            bad("FORECAST_AVAILABILITY_INPUT_CHANGED_OR_MISSING")
        if any(k not in row or k not in f or row[k] != f[k] for k in CONTRACT_FIELDS):
            bad("AVAILABILITY_FORECAST_EXACT_MARKET_UNBOUND")
        if not checked <= moment(f["issued_at"]) <= now:
            bad("FORECAST_PREDATES_AVAILABILITY_REVIEW")
        impacted = [p for p in players if p.get("status") in {"OUT", "INACTIVE", "LIMITED"}]
        if impacted:
            try:
                ref = f["injury_reforecast"]
                report = json.loads(_bytes(evidence_root, ref["path"], ref["sha256"]))
                if (report.get("kind") != "availability_reforecast" or report.get("availability_hash") != rh
                        or report.get("event_id") != row.get("event_id")
                        or not f.get("model_hash", f.get("model_sha256"))
                        or report.get("model_hash") != f.get("model_hash", f.get("model_sha256"))
                        or not report.get("model_run_id")
                        or not checked <= moment(report["issued_at"]) <= moment(f["issued_at"])):
                    bad("INJURY_REFORECAST_BINDING_INVALID")
                adjustments = report.get("adjustments", [])
                for p in impacted:
                    rows = [a for a in adjustments if (a.get("team_id"), a.get("player_id")) == (p["team_id"], p["player_id"])]
                    if len(rows) != 1 or rows[0].get("status") != p["status"]:
                        bad("INJURY_IMPACT_NOT_MODELED")
                        continue
                    a = rows[0]
                    if p["status"] in UNAVAILABLE:
                        replacement = [x for x in players if x.get("team_id") == p["team_id"] and x.get("player_id") == a.get("replacement_player_id") and x.get("status") == "AVAILABLE"]
                        if len(replacement) != 1 or replacement[0]["player_id"] == p["player_id"]:
                            bad("REPLACEMENT_NOT_VERIFIED")
                        elif (replacement[0].get("replacement_for") != p["player_id"]
                              or sources.get(replacement[0].get("replacement_source_id"), {}).get("kind") not in {"DEPTH_CHART", "EVENT_LINEUP"}):
                            bad("REPLACEMENT_ROLE_NOT_VERIFIED")
                    elif not a.get("workload_assumption"):
                        bad("LIMITED_WORKLOAD_NOT_MODELED")
            except (KeyError, TypeError, ValueError, OSError):
                bad("INJURY_REFORECAST_REQUIRED")
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        bad("AVAILABILITY_EVIDENCE_MALFORMED")
    if not reasons:
        result["status"] = "PASS_AVAILABILITY_ONLY"
    return result


RECOMMENDATION_SECTIONS = ("gold_watch", "gold", "locks", "gems", "gem_monitor",
                           "rubies", "diamond_watch", "diamond", "props", "player_props",
                           "recommendations", "selections")


def publication_check(sheet, as_of, evidence_root=None):
    """Recompute checks; cached PASS booleans and monitor labels grant no bypass."""
    assessments = []
    for section in RECOMMENDATION_SECTIONS:
        value = sheet.get(section)
        rows = value if isinstance(value, list) else [value] if value else []
        for index, row in enumerate(rows):
            variants = row.get("availability_contracts") if isinstance(row, dict) else None
            if variants is not None:
                valid = (section == "props" and isinstance(variants, list) and len(variants) == 3
                         and sorted(v.get("line", -1) for v in variants) == [1.5, 2.5, 3.5]
                         and all(v.get("player_id") == row.get("id") and v.get("family") == "player_prop" for v in variants))
                if not valid:
                    assessments.append({"section": section, "index": index, "status": "HOLD", "reasons": ["PROP_LADDER_BINDING_INVALID"]})
                    continue
            else:
                variants = [row]
            for variant in variants:
                r = assess_availability(variant if isinstance(variant, dict) else {}, as_of, evidence_root)
                assessments.append({"section": section, "index": index,
                                    "selection": row.get("selection", row.get("name")) if isinstance(row, dict) else None,
                                    **r})
    for section in ("tickets", "ticket_recommendations", "parlays"):
        for index, ticket in enumerate(sheet.get(section, [])):
            legs = ticket.get("legs") if isinstance(ticket, dict) else None
            if not isinstance(legs, list) or not legs:
                assessments.append({"section": section, "index": index, "status": "HOLD", "reasons": ["TICKET_LEGS_MISSING"]})
            else:
                sub = publication_check({"selections": legs}, as_of, evidence_root)
                assessments.extend({**r, "section": section, "ticket_index": index} for r in sub["assessments"])
    if not assessments:
        assessments.append({"section": None, "status": "HOLD", "reasons": ["NO_EXACT_SELECTIONS_TO_CHECK"]})
    blocked = [r for r in assessments if r["status"] != "PASS_AVAILABILITY_ONLY"]
    return {"policy_version": POLICY_VERSION, "as_of": as_of,
            "status": "HOLD" if blocked else "PASS_AVAILABILITY_ONLY",
            "blocked_count": len(blocked), "checked_count": len(assessments),
            "assessments": assessments}


def assert_sheet_publishable(sheet, as_of=None, evidence_root=None):
    as_of = as_of or datetime.now(timezone.utc).isoformat()
    result = publication_check(sheet, as_of, evidence_root)
    if result["status"] == "HOLD":
        raise PublicationBlocked(json.dumps(result, sort_keys=True))
    return result


def require_review_file(path):
    """Daily builder preflight. No review file means stop before old lists load."""
    path = Path(path)
    if not path.is_file():
        raise PublicationBlocked("HOLD: availability_reviews.json missing; no sheet may be published")
    data = json.loads(path.read_text())
    if data.get("schema_version") != 1 or not isinstance(data.get("events"), dict) or not data["events"]:
        raise PublicationBlocked("HOLD: availability review file is empty or malformed")
    return data


def bind_sheet_reviews(sheet, review_file):
    """Bind the existing COA display rows to explicit event/contract records.

    This does not fabricate reviews or forecasts. Missing mappings remain
    missing and publication fails. Each displayed NHL ladder has three exact
    contracts, so a forecast at 1.5 cannot clear a different threshold.
    """
    import re
    events = sheet.get("events", [])
    records = review_file.get("events", {})
    for section in ("gold_watch", "gem_monitor", "diamond_watch", "props"):
        value = sheet.get(section)
        rows = value if isinstance(value, list) else [value] if value else []
        for row in rows:
            exact = [e for e in events if e.get("id") == row.get("event_id")]
            if not exact:
                exact = [e for e in events if e.get("league") == row.get("league", "NHL" if section == "props" else "CFB") and e.get("match") == row.get("match")]
            if len(exact) != 1:
                continue
            event = exact[0]
            packet = records.get(event["id"], {})
            family = "player_prop" if section == "props" else "game_total" if row.get("kind") == "TOTAL" else "moneyline"
            base = dict(event_id=event["id"], league=event["league"], starts_at=event["date"],
                        team_ids=sorted(event["teams"].values()), family=family,
                        participant=row.get("id") if family == "player_prop" else "GAME" if family == "game_total" else row.get("team"),
                        stat="shots_on_goal" if family == "player_prop" else "total_score" if family == "game_total" else "winner",
                        period="full_game", settlement="including_overtime",
                        side="over" if family == "player_prop" else row.get("side"), line=None,
                        availability_review=packet.get("review"))
            if family == "game_total":
                match = re.search(r" ([OU])(\d+(?:\.\d+)?)$", row.get("selection", ""))
                if match:
                    base.update(side="over" if match[1] == "O" else "under", line=float(match[2]))
            variants = []
            for line in ([1.5, 2.5, 3.5] if family == "player_prop" else [base["line"]]):
                contract = {**base, "line": line}
                if family == "player_prop":
                    contract["player_id"] = row.get("id")
                key = digest({k: contract.get(k) for k in CONTRACT_FIELDS})
                contract["forecast"] = packet.get("forecasts", {}).get(key, {})
                variants.append(contract)
            if family == "player_prop":
                row["availability_contracts"] = variants
            else:
                row.update(variants[0])
    return sheet
