"""Local ticket evidence ledger. Records observations; never executes wagers.

SQLite transactions serialize writers. The hash chain detects local edits, not
source authenticity. Receipt amounts remain distinct from conditional payouts.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from copy import deepcopy
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .core import GENESIS, LedgerIntegrityError, canonical, utc_now

STATES = {"UNKNOWN", "OPEN", "LIVE", "WON", "LOST", "VOID", "CASHED_OUT"}
FINAL = {"WON", "LOST", "VOID", "CASHED_OUT"}


def clock(value):
    if not isinstance(value, str):
        raise ValueError("Source timestamp is required")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Invalid source timestamp") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Source timestamp must include a timezone")
    return dt


def amount(value):
    if isinstance(value, bool):
        raise ValueError("Invalid money amount")
    try:
        d = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid money amount") from exc
    if not d.is_finite() or d < 0 or d > 1000000000 or d != d.quantize(Decimal("0.01")):
        raise ValueError("Money must be finite, nonnegative and at most two decimals")
    return format(d, ".2f")


def label(value, field):
    if not isinstance(value, str) or not value.strip() or len(value) > 2000:
        raise ValueError(f"Missing or invalid {field}")
    return value.strip()


def state(value):
    result = str(value).upper()
    if result not in STATES:
        raise ValueError("Unsupported observation status")
    return result


def normalize(bundle):
    """Accept the existing saved portfolio format without altering its contracts."""
    if not isinstance(bundle, dict):
        raise ValueError("Ticket source must be an object")
    as_of = bundle.get("as_of")
    clock(as_of)
    source = bundle.get("source")
    if not isinstance(source, dict) or not source:
        raise ValueError("Source identity is required")
    rows = bundle.get("tickets")
    if rows is None:
        other = bundle.get("other_tickets", [])
        if not isinstance(other, list):
            raise ValueError("Other tickets must be a list")
        rows = ([bundle["moonshot"]] if "moonshot" in bundle else []) + other
    if not isinstance(rows, list) or not 1 <= len(rows) <= 500:
        raise ValueError("Expected 1–500 tickets")
    result, ids = [], set()
    for raw in rows:
        if not isinstance(raw, dict):
            raise ValueError("Ticket must be an object")
        ident = label(raw.get("id"), "ticket id")
        if ident in ids:
            raise ValueError("Duplicate ticket id in source")
        ids.add(ident)
        legs = raw.get("legs")
        if not isinstance(legs, list) or not 1 <= len(legs) <= 100:
            raise ValueError("Expected 1–100 legs per ticket")
        normalized_legs = []
        for i, leg in enumerate(legs, 1):
            if not isinstance(leg, dict):
                raise ValueError("Leg must be an object")
            item = deepcopy(leg)
            item.update(leg=i, name=label(leg.get("name"), "selection"),
                        market=label(leg.get("market"), "market"),
                        status=state(leg.get("status", "UNKNOWN")))
            normalized_legs.append(item)
        item = deepcopy(raw)
        item.update(id=ident, title=label(raw.get("title"), "ticket title"),
                    stake=amount(raw.get("stake")), potential_return=amount(raw.get("potential_return")),
                    status=state(raw.get("status", "UNKNOWN")), legs=normalized_legs,
                    source=deepcopy(source), source_as_of=as_of, latest_observed_at=as_of,
                    cash_returned=None, updates=[])
        # A source showing a win is not proof of money received.
        result.append(item)
    return result


def replay(events):
    tickets = {}
    for event in events:
        p = event["payload"]
        if event["kind"] == "IMPORT":
            for item in p["tickets"]:
                tickets[item["id"]] = deepcopy(item)
        elif event["kind"] == "OBSERVATION":
            t = tickets[p["ticket_id"]]
            if p["leg"] is None:
                t["status"] = p["status"]
                t["cash_returned"] = p["cash_returned"]
            else:
                t["legs"][p["leg"] - 1]["status"] = p["status"]
            if clock(p["observed_at"]) > clock(t["latest_observed_at"]):
                t["latest_observed_at"] = p["observed_at"]
            t["updates"].append({**p, "sequence": event["sequence"], "recorded_at": event["recorded_at"]})
        else:
            raise LedgerIntegrityError("Unknown ticket event kind")
    return tickets


class TicketStore:
    def __init__(self, directory):
        self.path = Path(directory) / "tickets.sqlite3"

    @staticmethod
    def _read(db):
        events, previous = [], GENESIS
        for seq, body, digest in db.execute("SELECT seq, body, digest FROM events ORDER BY seq"):
            try:
                event = json.loads(body)
                actual = hashlib.sha256(canonical(event)).hexdigest()
                valid = event["sequence"] == seq and event["previous_hash"] == previous and actual == digest
            except (ValueError, TypeError, KeyError) as exc:
                raise LedgerIntegrityError("Invalid ticket event") from exc
            if not valid:
                raise LedgerIntegrityError(f"Ticket chain failed at event {seq}")
            events.append(event)
            previous = digest
        return events

    def events(self):
        if not self.path.exists():
            return []
        with sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True) as db:
            return self._read(db)

    def _append(self, kind, prepare):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path, timeout=10) as db:
            db.execute("CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, body TEXT NOT NULL, digest TEXT NOT NULL)")
            db.execute("CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'append only'); END")
            db.execute("CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'append only'); END")
            db.execute("BEGIN IMMEDIATE")
            events = self._read(db)
            payload = prepare(events)
            if payload is None:
                return {"appended": False, "events": len(events)}
            event = {"schema": 1, "sequence": len(events) + 1, "recorded_at": utc_now(),
                     "previous_hash": hashlib.sha256(canonical(events[-1])).hexdigest() if events else GENESIS,
                     "kind": kind, "payload": payload}
            body = canonical(event)
            digest = hashlib.sha256(body).hexdigest()
            db.execute("INSERT INTO events VALUES (?, ?, ?)", (event["sequence"], body.decode(), digest))
            return {"appended": True, "sequence": event["sequence"], "digest": digest}

    def import_file(self, path):
        raw = Path(path).read_bytes()
        if len(raw) > 10_000_000:
            raise ValueError("Source exceeds 10 MB")
        bundle = json.loads(raw)
        rows = normalize(bundle)  # Validate entire batch before writing.
        digest = hashlib.sha256(raw).hexdigest()

        def prepare(events):
            if any(e["kind"] == "IMPORT" and e["payload"]["source_sha256"] == digest for e in events):
                return None
            current = replay(events)
            added = []
            for row in rows:
                if row["id"] in current:
                    # Preserve the first receipt; changed contracts require a new identity.
                    original = next(t for e in events if e["kind"] == "IMPORT"
                                    for t in e["payload"]["tickets"] if t["id"] == row["id"])
                    fields = ("stake", "potential_return", "legs", "status")
                    if any(original[k] != row[k] for k in fields):
                        raise ValueError("Existing ticket differs; use a source-backed observation, not re-import")
                    continue
                added.append(row)
            return {"source_sha256": digest, "source_as_of": bundle["as_of"],
                    "source": deepcopy(bundle["source"]), "tickets": added}

        return self._append("IMPORT", prepare)

    def observe(self, ticket_id, status, *, observed_at, source, leg=None,
                cash_returned=None, correction_of=None, reason=None):
        observed = clock(observed_at)
        status = state(status)
        source = label(source, "observation source")
        cash = amount(cash_returned) if cash_returned is not None else None
        if leg is not None and (type(leg) is not int or leg < 1):
            raise ValueError("Leg must be a positive integer")
        if leg is not None and (status == "CASHED_OUT" or cash is not None):
            raise ValueError("Cash and cash-outs apply to whole tickets")
        if status not in FINAL and cash is not None:
            raise ValueError("Pending observations cannot book cash")
        if leg is None and status in FINAL and cash is None:
            raise ValueError("A settled ticket requires its actual cash return, including zero")
        if status == "LOST" and cash not in (None, "0.00"):
            raise ValueError("A lost ticket cannot return cash")

        def prepare(events):
            tickets = replay(events)
            if ticket_id not in tickets:
                raise ValueError("Unknown ticket id")
            ticket = tickets[ticket_id]
            if leg is not None and leg > len(ticket["legs"]):
                raise ValueError("Unknown leg")
            latest = next((u for u in reversed(ticket["updates"]) if u["leg"] == leg), None)
            baseline = ticket["source_as_of"]
            payload = dict(ticket_id=ticket_id, status=status, observed_at=observed_at,
                           source=source, leg=leg, cash_returned=cash,
                           correction_of=correction_of, reason=reason)
            if latest and all(latest.get(k) == v for k, v in payload.items()):
                return None
            if correction_of is not None:
                if not latest or type(correction_of) is not int or correction_of != latest["sequence"]:
                    raise ValueError("Correction must reference the latest observation for this target")
                label(reason, "correction reason")
            elif (observed < clock(latest["observed_at"] if latest else baseline)
                  or latest and latest["status"] in FINAL):
                raise ValueError("Older/final observations require an explicit correction")
            return payload

        return self._append("OBSERVATION", prepare)

    def snapshot(self):
        events = self.events()
        tickets = list(replay(events).values())
        cash = sum((Decimal(t["cash_returned"]) for t in tickets if t["cash_returned"] is not None), Decimal(0))
        settled_stakes = sum((Decimal(t["stake"]) for t in tickets if t["cash_returned"] is not None), Decimal(0))
        return {"status": "TICKET_DATA_PRESENT" if tickets else "NO_TICKET_DATA",
                "integrity": "PASS_LOCAL_CHAIN_ONLY", "events": len(events),
                "last_recorded_at": events[-1]["recorded_at"] if events else None,
                "source_as_of": max((t["latest_observed_at"] for t in tickets), key=clock, default=None),
                "tickets": tickets,
                "totals": {"ticket_count": len(tickets), "leg_count": sum(len(t["legs"]) for t in tickets),
                    "staked": amount(sum((Decimal(t["stake"]) for t in tickets), Decimal(0))),
                    "original_all_win_gross": amount(sum((Decimal(t["potential_return"]) for t in tickets), Decimal(0))),
                    "confirmed_cash_returned": amount(cash),
                    "settled_net": format(cash - settled_stakes, ".2f")},
                "live_feed": False}
