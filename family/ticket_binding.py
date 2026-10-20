"""Read-only ESPN byte-backed identity/event linkage, never medical clearance."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from zoneinfo import ZoneInfo

from .ticket_evidence import SCHEMA, assess, contract_fingerprint
from .tickets import clock

ET = ZoneInfo("America/New_York")
ROOT_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/"
UNKNOWN = {"", "null", "none", "unknown", "n/a", "tbd", "unresolved", "missing"}
MAX_SOURCE_BYTES = 10_000_000


@dataclass(frozen=True)
class SourceSet:
    """Manifest locator, not an attestation or a mutable decoded source cache."""

    manifest_path: Path


def _text(value, field):
    if (not isinstance(value, str) or value != value.strip()
            or value.casefold() in UNKNOWN or len(value) > 2000):
        raise ValueError("Missing or invalid " + field)
    return value


def _id(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]*", value):
        raise ValueError("Exact numeric provider ID required: " + field)
    return value


def _object(value, field):
    if not isinstance(value, dict):
        raise ValueError(field + " must be an object")
    return value


def _array(value, field):
    if not isinstance(value, list):
        raise ValueError(field + " must be a list")
    return value


def _time(value, field):
    try:
        return clock(value).astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("Offset-aware timestamp required: " + field) from exc


def _json(raw, field):
    try:
        # Reject NaN/Infinity and duplicate JSON keys; neither can be treated as
        # an unambiguous provider declaration.
        def pairs(items):
            result = {}
            for key, value in items:
                if key in result:
                    raise ValueError("Duplicate JSON field: " + key)
                result[key] = value
            return result

        return json.loads(raw, object_pairs_hook=pairs,
                          parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Invalid JSON in " + field) from exc


def _bytes(path, limit=MAX_SOURCE_BYTES):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Regular nonsymlink file required")
    try:
        with path.open("rb") as handle:
            raw = handle.read(limit + 1)
    except OSError as exc:
        raise ValueError("Cannot read source file") from exc
    if len(raw) > limit:
        raise ValueError("Source exceeds byte limit")
    return raw


def _source_path(root, name):
    name = _text(name, "source name")
    relative = PurePosixPath(name)
    if (relative.is_absolute() or "\\" in name or any(ord(c) < 32 for c in name)
            or any(part in {"", ".", ".."} for part in name.split("/"))):
        raise ValueError("Source path must stay within the manifest directory")
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Symlink source paths are not permitted")
    try:
        current.resolve(strict=True).relative_to(root)
    except (OSError, ValueError) as exc:
        raise ValueError("Source path must stay within the manifest directory") from exc
    return current


def _endpoint(url):
    url = _text(url, "source URL")
    match = re.fullmatch(re.escape(ROOT_URL) + r"scoreboard\?dates=([0-9]{8})", url)
    if match:
        try:
            date = datetime.strptime(match[1], "%Y%m%d").date()
        except ValueError as exc:
            raise ValueError("Invalid scoreboard date") from exc
        return "scoreboard", date.isoformat()
    match = re.fullmatch(re.escape(ROOT_URL) + r"teams/([1-9][0-9]*)/roster", url)
    if match:
        return "roster", match[1]
    raise ValueError("Exact permitted HTTPS ESPN NBA endpoint required")


def _load(path):
    try:
        manifest = Path(path).absolute()
    except (TypeError, ValueError) as exc:
        raise ValueError("Manifest path required") from exc
    if any(p.is_symlink() for p in [manifest, *manifest.parents]):
        raise ValueError("Symlink manifest paths are not permitted")
    root = manifest.parent.resolve()
    raw = _bytes(manifest, 1_000_000)
    receipts = _array(_json(raw, "manifest"), "manifest")
    if len(receipts) != 2:
        raise ValueError("Exactly one scoreboard and one roster source are required")
    sources = {}
    names = set()
    for receipt in receipts:
        _object(receipt, "receipt")
        kind, scope = _endpoint(receipt.get("url"))
        source_name = _text(receipt.get("name"), "source name")
        if kind in sources or source_name in names:
            raise ValueError("Duplicate or ambiguous source receipt")
        if type(receipt.get("http_status")) is not int or receipt["http_status"] != 200:
            raise ValueError("Successful HTTP 200 source capture required")
        content_type = _text(receipt.get("content_type"), "source content type")
        if content_type.split(";", 1)[0].strip().lower() != "application/json":
            raise ValueError("JSON source content type required")
        digest = receipt.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise ValueError("Source SHA-256 required")
        if type(receipt.get("bytes")) is not int or receipt["bytes"] < 1:
            raise ValueError("Source byte count required")
        captured = _time(receipt.get("captured_at"), "captured_at")
        if receipt.get("request_started_at") is not None:
            if _time(receipt["request_started_at"], "request_started_at") > captured:
                raise ValueError("Capture cannot precede request")
        local_path = _source_path(root, source_name)
        source_bytes = _bytes(local_path)
        if len(source_bytes) != receipt["bytes"]:
            raise ValueError("Source byte count mismatch")
        if hashlib.sha256(source_bytes).hexdigest() != digest.lower():
            raise ValueError("Source SHA-256 mismatch")
        payload = _object(_json(source_bytes, receipt["name"]), "source payload")
        sources[kind] = {"scope": scope, "receipt": receipt, "payload": payload,
                         "captured": captured, "local_path": local_path}
        names.add(source_name)
    if set(sources) != {"scoreboard", "roster"}:
        raise ValueError("Exactly one scoreboard and one roster source are required")
    return manifest, hashlib.sha256(raw).hexdigest(), sources


def load_source_set(path):
    """Validate the manifest/files now; bind_player revalidates them on use."""
    manifest, _, _ = _load(path)
    return SourceSet(manifest)


def _unique(rows, key, expected, field):
    matches = []
    seen = set()
    for index, row in enumerate(_array(rows, field)):
        _object(row, field + " row")
        ident = _id(row.get(key), field + " ID")
        if ident in seen:
            raise ValueError("Duplicate " + field + " ID")
        seen.add(ident)
        if ident == expected:
            matches.append((index, row))
    if len(matches) != 1:
        raise ValueError("Exact unique " + field + " ID not found")
    return matches[0]


def _pre_status(row, field):
    status = _object(_object(row.get("status"), field + " status").get("type"), field + " status type")
    if status.get("state") != "pre" or status.get("completed") is not False:
        raise ValueError("Scheduled pregame " + field + " required")


def _support(source, role, pointer):
    receipt = source["receipt"]
    return {"role": role, "json_pointer": pointer, "name": receipt["name"],
            "locator": receipt["url"], "sha256": receipt["sha256"].lower(),
            "bytes": receipt["bytes"], "captured_at": receipt["captured_at"],
            "request_started_at": receipt.get("request_started_at"),
            "published_at": None, "publication_state": "UNKNOWN",
            "server_date": receipt.get("server_date"),
            "last_modified": receipt.get("last_modified"),
            "response_timestamp": source["payload"].get("timestamp"),
            "response_timestamp_semantics": "GENERATED_RESPONSE_TIME_NOT_PUBLICATION",
            "source_bytes_verified": True}


def bind_player(snapshot, source_set, *, ticket_id, leg, event_id, player_id, decision_at):
    """Link caller-supplied exact IDs to byte-checked sources and an exact leg.

    Date-from-receipt context stays an assumption. ESPN response timestamps never
    become publication timestamps. The existing admission gate remains unchanged.
    """
    if not isinstance(snapshot, dict) or snapshot.get("integrity") != "PASS_LOCAL_CHAIN_ONLY":
        raise ValueError("Locally chain-checked ticket snapshot required")
    ticket_id = _text(ticket_id, "ticket ID")
    event_id, player_id = _id(event_id, "event"), _id(player_id, "player")
    if type(leg) is not int or leg < 1:
        raise ValueError("Positive integer leg required")
    decision = _time(decision_at, "decision_at")
    tickets = _array(snapshot.get("tickets"), "snapshot tickets")
    matching = [t for t in tickets if isinstance(t, dict) and t.get("id") == ticket_id]
    if len(matching) != 1:
        raise ValueError("Exact unique ticket ID required")
    ticket = matching[0]
    fingerprint = contract_fingerprint(ticket, leg)
    saved_leg = ticket["legs"][leg - 1]
    receipt_time = _time(ticket.get("source_as_of"), "ticket source_as_of")
    if receipt_time > decision:
        raise ValueError("Ticket was not known by decision clock")
    path = source_set.manifest_path if isinstance(source_set, SourceSet) else source_set
    manifest, manifest_hash, sources = _load(path)
    for source in sources.values():
        if source["captured"] > decision:
            raise ValueError("Source captured after decision")
    scoreboard, roster = sources["scoreboard"], sources["roster"]
    board = scoreboard["payload"]
    leagues = _array(board.get("leagues"), "scoreboard leagues")
    if (len(leagues) != 1 or not isinstance(leagues[0], dict)
            or leagues[0].get("id") != "46" or leagues[0].get("abbreviation") != "NBA"
            or leagues[0].get("slug") != "nba"):
        raise ValueError("Exact NBA scoreboard identity required")
    event_index, event_row = _unique(board.get("events"), "id", event_id, "event")
    competitions = _array(event_row.get("competitions"), "competitions")
    if len(competitions) != 1:
        raise ValueError("One exact event competition required")
    competition = _object(competitions[0], "competition")
    if competition.get("id") != event_id:
        raise ValueError("Competition event ID mismatch")
    start = _time(event_row.get("date"), "event date")
    if _time(competition.get("date"), "competition date") != start:
        raise ValueError("Event/competition time mismatch")
    if start <= decision:
        raise ValueError("Decision must precede event start")
    if scoreboard["scope"] != start.astimezone(ET).date().isoformat():
        raise ValueError("Scoreboard request date differs from event date")
    _pre_status(event_row, "event")
    _pre_status(competition, "competition")
    competitors = _array(competition.get("competitors"), "competitors")
    if len(competitors) != 2:
        raise ValueError("Exactly two event teams required")
    teams = {}
    team_ids = set()
    for competitor in competitors:
        _object(competitor, "competitor")
        side = competitor.get("homeAway")
        if side not in ("home", "away") or side in teams:
            raise ValueError("One home and one away team required")
        team = _object(competitor.get("team"), "team")
        team_id = _id(team.get("id"), "team")
        if competitor.get("id") != team_id or team_id in team_ids:
            raise ValueError("Event competitor team ID mismatch")
        _text(team.get("displayName"), "team display name")
        _text(team.get("location"), "team location")
        teams[side] = team
        team_ids.add(team_id)
    if teams["home"]["displayName"] == teams["away"]["displayName"]:
        raise ValueError("Ambiguous event team labels")
    roster_data = roster["payload"]
    if roster_data.get("status") != "success":
        raise ValueError("Successful roster payload required")
    roster_team = _object(roster_data.get("team"), "roster team")
    team_id = _id(roster_team.get("id"), "roster team")
    if team_id != roster["scope"] or team_id not in team_ids:
        raise ValueError("Roster endpoint/team/event mismatch")
    side = next(side for side, team in teams.items() if team["id"] == team_id)
    team, opponent = teams[side], teams["home" if side == "away" else "away"]
    if roster_team.get("displayName") != team["displayName"] or roster_team.get("location") != team["location"]:
        raise ValueError("Roster/event team label mismatch")
    player_index, player = _unique(roster_data.get("athletes"), "id", player_id, "player")
    display_name = _text(player.get("displayName"), "player display name")
    if player.get("fullName", display_name) != display_name:
        raise ValueError("Provider full/display player names conflict")
    if sum(any(a.get(field) == display_name for field in ("displayName", "fullName"))
           for a in roster_data["athletes"]) != 1:
        raise ValueError("Accepted player name is ambiguous within the exact team roster")
    if saved_leg.get("name") != display_name or saved_leg.get("team") != team["displayName"]:
        raise ValueError("Saved full player/team name differs from exact provider ID")
    prefix = "at " if side == "away" else "vs "
    expected_opponents = (prefix + opponent["location"], prefix + opponent["displayName"])
    if saved_leg.get("event") not in expected_opponents:
        raise ValueError("Saved opponent/home-away label mismatch")
    try:
        displayed_time = datetime.strptime(_text(saved_leg.get("time_et"), "saved ET time"), "%I:%M %p").time()
    except ValueError as exc:
        raise ValueError("Unambiguous saved ET time required") from exc
    local_start = start.astimezone(ET)
    if displayed_time != local_start.time().replace(tzinfo=None):
        raise ValueError("Saved ET time differs from provider event start")
    explicit_dates = [saved_leg[k] for k in ("event_date", "date") if k in saved_leg]
    assumptions = []
    if explicit_dates:
        if any(value != local_start.date().isoformat() for value in explicit_dates):
            raise ValueError("Saved explicit event date mismatch")
    else:
        context_date = receipt_time.astimezone(ET).date().isoformat()
        if context_date != local_start.date().isoformat():
            raise ValueError("Receipt-context date differs from event date")
        assumptions.append({"code": "DATE_FROM_RECEIPT_CONTEXT", "date": context_date,
                            "timezone": "America/New_York",
                            "reason": "Saved leg has no explicit date; its receipt-context date is assumed"})
    generated = roster_data.get("timestamp")
    if generated is not None and _time(generated, "roster response timestamp") > roster["captured"]:
        raise ValueError("Generated roster response time exceeds capture")
    event = {"provider": "ESPN", "id": event_id, "league": "NBA",
             "home_team_id": teams["home"]["id"], "away_team_id": teams["away"]["id"],
             "starts_at": start.isoformat()}
    subject = {"kind": "PLAYER", "provider": "ESPN", "id": player_id, "team_id": team_id}
    supports = [_support(scoreboard, "EVENT", f"/events/{event_index}/competitions/0"),
                _support(roster, "PLAYER_TEAM", f"/athletes/{player_index}")]
    primary = supports[1]
    binding = {"ticket_id": ticket_id, "leg": leg, "contract_sha256": fingerprint,
               "event": event, "subject": subject,
               "source": {"id": "espn-roster:" + team_id + ":" + primary["sha256"],
                          "locator": primary["locator"], "sha256": primary["sha256"],
                          "published_at": None, "captured_at": primary["captured_at"],
                          "response_timestamp": primary["response_timestamp"],
                          "response_timestamp_semantics": "GENERATED_RESPONSE_TIME_NOT_PUBLICATION"},
               "supporting_sources": supports, "assumptions": assumptions,
               "source_bytes_verified": True, "original_placement_evidence": "NOT_ESTABLISHED"}
    bundle = {"schema": SCHEMA, "bindings": [binding], "observations": []}
    assessment = assess(snapshot, bundle, decision_at=decision_at)
    return {"schema": "FAMILY_TICKET_BINDING_RESULT_V1",
            "identity_state": "LINKED_FROM_CAPTURED_PROVIDER_DATA", "scope": "IDENTITY_EVENT_ONLY",
            "ticket_id": ticket_id, "leg": leg, "contract_sha256": fingerprint,
            "event": event, "subject": subject, "source_bytes_verified": True,
            "identity_authenticated": False, "original_placement_evidence": "NOT_ESTABLISHED",
            "evidence_timing": "POST_RECEIPT_MONITORING" if any(s["captured"] > receipt_time for s in sources.values()) else "CAPTURED_BY_RECEIPT_CLOCK",
            "provider_labels": {"player": display_name, "team": team["displayName"],
                                "opponent": opponent["displayName"], "saved_opponent": saved_leg["event"]},
            "manifest_sha256": manifest_hash, "supporting_sources": supports,
            "assumptions": assumptions, "binding": binding, "bundle": bundle,
            "assessment": assessment, "admission": "HOLD", "release": "HOLD",
            "automatic_clearance": False, "medical_availability": "UNKNOWN",
            "blockers": ["SOURCE_PUBLICATION_UNKNOWN", "NO_PLAYER_AVAILABILITY_OBSERVATION"]
                        + (["DATE_FROM_RECEIPT_CONTEXT"] if assumptions else []),
            "limitations": ["File digests match the supplied capture manifest; network provenance is not independently authenticated",
                            "Response generation, capture and HTTP clocks are not publication clocks",
                            "An active roster entry or empty injuries list does not establish medical availability",
                            "This is subsequent monitoring evidence, not evidence used to place the original wager",
                            "No live feed, settlement, forecast or independent approval is created"]}
