"""CLI: python -m family ..."""
import argparse
import json
import math
import sys
import sqlite3
from pathlib import Path
from .core import CLASSIFICATIONS, Ledger, LedgerIntegrityError


def _read_value_json(path):
    """Read one unambiguous, finite JSON value without touching runtime stores."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"Cannot read value input: {exc}") from exc
    if len(raw) > 10_000_000:
        raise ValueError("Value input exceeds 10 MB")

    def reject_constant(value):
        raise ValueError(f"Non-finite JSON constant is not allowed: {value}")

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("JSON number exceeds finite arithmetic limits")
        return number

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    try:
        return json.loads(raw, parse_constant=reject_constant,
                          parse_float=finite_float, object_pairs_hook=unique_object)
    except RecursionError as exc:
        raise ValueError("Value JSON nesting exceeds supported depth") from exc


def main(argv=None):
    p = argparse.ArgumentParser(prog="family", description="PROJECT FAMILY research-only engineering foundation")
    p.add_argument("--data", type=Path, default=Path("data"), help="Local ledger directory (default: data)")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Create ledger if missing; never overwrite")
    sub.add_parser("status", help="Show evidence/release status as JSON")
    sub.add_parser("verify", help="Verify SHA chain (local integrity only)")
    ev = sub.add_parser("evidence", help="Record provenance without claiming verification")
    ev.add_argument("--source", required=True, help="Human-readable original locator / filename / URL")
    ev.add_argument("--description", required=True)
    ev.add_argument("--file", type=Path, help="Existing local source; digest bytes without copying")
    ev.add_argument("--observed-at", help="Observed timestamp with timezone, ISO-8601")
    claim = sub.add_parser("claim", help="Record classified claim; never automatically promote to fact")
    claim.add_argument("--text", required=True)
    claim.add_argument("--class", dest="classification", choices=sorted(CLASSIFICATIONS), required=True)
    claim.add_argument("--evidence", type=int, nargs="*", default=[])
    serve = sub.add_parser("serve", help="Local read-only iPhone-size dashboard (localhost only)")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--store", type=Path, default=Path("runtime/genesis"))
    serve.add_argument("--tickets", type=Path, default=Path("runtime/tickets"))
    ticket_import = sub.add_parser("ticket-import", help="Import a saved receipt portfolio without changing its contracts")
    ticket_import.add_argument("--file", type=Path, required=True)
    ticket_import.add_argument("--store", type=Path, default=Path("runtime/tickets"))
    ticket_status = sub.add_parser("ticket-status", help="Read saved ticket observations and conditional amounts")
    ticket_status.add_argument("--store", type=Path, default=Path("runtime/tickets"))
    ticket_update = sub.add_parser("ticket-observe", help="Append a source-backed observation; never place a wager")
    ticket_update.add_argument("--store", type=Path, default=Path("runtime/tickets"))
    ticket_update.add_argument("--ticket", required=True)
    ticket_update.add_argument("--status", required=True)
    ticket_update.add_argument("--source", required=True)
    ticket_update.add_argument("--observed-at", required=True)
    ticket_update.add_argument("--leg", type=int)
    ticket_update.add_argument("--cash-returned")
    ticket_update.add_argument("--correction-of", type=int)
    ticket_update.add_argument("--reason")
    ticket_evidence = sub.add_parser("ticket-evidence", help="Assess local injury/role evidence against exact saved legs; never grant clearance")
    ticket_evidence.add_argument("--store", type=Path, default=Path("runtime/tickets"))
    ticket_evidence.add_argument("--file", type=Path, required=True)
    ticket_evidence.add_argument("--decision-at", required=True, help="Explicit assessment cutoff with timezone")
    ticket_evidence.add_argument("--max-age-hours", type=float, default=24, help="Evidence age policy; not a probability or validation threshold")
    ticket_bind = sub.add_parser("ticket-bind", help="Verify provider source bytes and link one exact saved player leg; never infer availability")
    ticket_bind.add_argument("--store", type=Path, default=Path("runtime/tickets"))
    ticket_bind.add_argument("--sources", type=Path, required=True, help="Local capture manifest with scoreboard and roster receipts")
    ticket_bind.add_argument("--ticket", required=True)
    ticket_bind.add_argument("--leg", type=int, required=True)
    ticket_bind.add_argument("--event", required=True, help="Exact provider event ID")
    ticket_bind.add_argument("--player", required=True, help="Exact provider player ID")
    ticket_bind.add_argument("--decision-at", required=True, help="Offset-aware cutoff for this monitoring assessment")
    ticket_batch = sub.add_parser("ticket-batch", help="Audit explicit source-backed targets in bulk while retaining every saved leg")
    ticket_batch.add_argument("--store", type=Path, default=Path("runtime/tickets"))
    ticket_batch.add_argument("--targets", type=Path, required=True)
    ticket_batch.add_argument("--decision-at", required=True)
    signal_value = sub.add_parser("signal-value", help="Compare a frozen train-season signal on the same test-season rows; no release")
    signal_value.add_argument("--file", type=Path, required=True, help="JSON array of explicitly scoped binary-outcome records")
    signal_value.add_argument("--train-season", type=int, required=True)
    signal_value.add_argument("--test-season", type=int, required=True)
    signal_value.add_argument("--bootstrap-samples", type=int, default=1000)
    signal_value.add_argument("--seed", type=int, default=20261020)
    signal_value.add_argument("--outcome-scope", default="UNBOUND_BINARY_OUTCOME")
    parlay_value = sub.add_parser("parlay-value", help="Calculate scenario value from explicit probabilities, dependence and a total quote; no wagering")
    parlay_value.add_argument("--file", type=Path, required=True, help="One JSON scenario object; see docs/PARLAY_VALUE.md")
    mine = sub.add_parser("mine", help="Replay pinned historical records offline and mine the original declared groups")
    mine.add_argument("--archive", type=Path, required=True)
    mine.add_argument("--output-root", type=Path, default=Path("runtime/mining"))
    mine.add_argument("--store", type=Path, default=Path("runtime/genesis"))
    mined = sub.add_parser("mining-import", help="Exact readback and duplicate-safe import of a preserved mining report")
    mined.add_argument("--report", type=Path, required=True)
    mined.add_argument("--store", type=Path, default=Path("runtime/genesis"))
    mining_status = sub.add_parser("mining-status", help="Read actual mining-store counts")
    mining_status.add_argument("--store", type=Path, default=Path("runtime/genesis"))
    media = sub.add_parser("media", help="Preserve local video/audio/timed captions/scan provenance")
    media.add_argument("--file", type=Path, required=True)
    media.add_argument("--kind", choices=["video", "audio", "transcript", "scan", "microfilm", "microfiche"], required=True)
    media.add_argument("--source", required=True)
    media.add_argument("--store", type=Path, default=Path("runtime/genesis"))
    media.add_argument("--frames", type=float, nargs="*")
    media.add_argument("--output-root", type=Path, default=Path("runtime/media"))
    identity = sub.add_parser("college-links", help="Exact-ID college/NFL identity links for the existing safe cohort")
    identity.add_argument("--players-csv", type=Path, required=True)
    identity.add_argument("--cohort", type=Path, required=True)
    legacy = sub.add_parser("legacy-check", help="Restore hash-pinned local dependencies and run all preserved FL07 software tests")
    legacy.add_argument("--models-archive", type=Path, required=True)
    legacy.add_argument("--renderer-archive", type=Path, required=True)
    legacy.add_argument("--output-root", type=Path, default=Path("runtime/compatibility"))
    args = p.parse_args(argv)
    ledger = Ledger(args.data)
    try:
        if args.command == "init":
            print("CREATED" if ledger.init() else "EXISTS_UNCHANGED")
        elif args.command == "status":
            print(json.dumps(ledger.summary(), indent=2))
            return 1 if ledger.summary()["integrity"] == "FAIL" else 0
        elif args.command == "verify":
            records = ledger.read()
            print(f"LOCAL_CHAIN_PASS: {len(records)} entries (not external authentication)")
        elif args.command == "evidence":
            r = ledger.record_evidence(args.source, args.description,
                                       local_file=args.file, observed_at=args.observed_at)
            print(f"RESEARCH_ONLY evidence #{r['sequence']} hash={r['hash']}")
        elif args.command == "claim":
            r = ledger.record_claim(args.text, args.classification, args.evidence)
            print(f"RESEARCH_ONLY claim #{r['sequence']} hash={r['hash']}")
        elif args.command == "serve":
            from .webapp import run
            run(ledger, args.port, mining_store=args.store, ticket_store=args.tickets)
        elif args.command == "ticket-import":
            from .tickets import TicketStore
            print(json.dumps(TicketStore(args.store).import_file(args.file), indent=2))
        elif args.command == "ticket-status":
            from .tickets import TicketStore
            print(json.dumps(TicketStore(args.store).snapshot(), indent=2))
        elif args.command == "ticket-observe":
            from .tickets import TicketStore
            print(json.dumps(TicketStore(args.store).observe(args.ticket, args.status,
                observed_at=args.observed_at, source=args.source, leg=args.leg,
                cash_returned=args.cash_returned, correction_of=args.correction_of,
                reason=args.reason), indent=2))
        elif args.command == "ticket-evidence":
            from .tickets import TicketStore
            from .ticket_evidence import assess
            raw = args.file.read_bytes()
            if len(raw) > 10_000_000:
                raise ValueError("Evidence bundle exceeds 10 MB")
            result = assess(TicketStore(args.store).snapshot(), json.loads(raw),
                            decision_at=args.decision_at, max_age_hours=args.max_age_hours)
            print(json.dumps(result, indent=2))
        elif args.command == "ticket-bind":
            from .tickets import TicketStore
            from .ticket_binding import bind_player
            result = bind_player(TicketStore(args.store).snapshot(), args.sources,
                                 ticket_id=args.ticket, leg=args.leg,
                                 event_id=args.event, player_id=args.player,
                                 decision_at=args.decision_at)
            print(json.dumps(result, indent=2))
        elif args.command == "ticket-batch":
            from .tickets import TicketStore
            from .ticket_batch import batch_bind
            raw = args.targets.read_bytes()
            if len(raw) > 10_000_000:
                raise ValueError("Targets exceed 10 MB")
            targets = json.loads(raw)
            if isinstance(targets, list):
                for target in targets:
                    if isinstance(target, dict) and isinstance(target.get("sources"), str):
                        path = Path(target["sources"])
                        if not path.is_absolute():
                            target["sources"] = str(args.targets.parent / path)
            print(json.dumps(batch_bind(TicketStore(args.store).snapshot(), targets,
                                        decision_at=args.decision_at), indent=2))
        elif args.command == "signal-value":
            from .signal_value import evaluate_signal
            from .value_guardians import guardian_report
            records = _read_value_json(args.file)
            if not isinstance(records, list):
                raise ValueError("Signal input must be a JSON records array")
            result = evaluate_signal(records, train_season=args.train_season,
                                     test_season=args.test_season,
                                     bootstrap_samples=args.bootstrap_samples,
                                     seed=args.seed, outcome_scope=args.outcome_scope)
            result["guardians"] = guardian_report(signal_report=result)
            print(json.dumps(result, indent=2, allow_nan=False))
        elif args.command == "parlay-value":
            from .parlay_value import evaluate_parlay
            from .value_guardians import guardian_report
            payload = _read_value_json(args.file)
            if not isinstance(payload, dict):
                raise ValueError("Parlay input must be one JSON scenario object")
            result = evaluate_parlay(payload)
            result["guardians"] = guardian_report(parlay_reports=[result])
            print(json.dumps(result, indent=2, allow_nan=False))
        elif args.command == "mine":
            from .mining import replay
            print(json.dumps(replay(args.archive, args.output_root, args.store), indent=2))
        elif args.command == "mining-import":
            from .mining import import_report
            from family_edge.storage import Repository
            print(json.dumps(import_report(Repository(args.store), json.loads(args.report.read_text())), indent=2))
        elif args.command == "mining-status":
            from .mining import status_report
            print(json.dumps(status_report(args.store), indent=2))
        elif args.command == "media":
            from .media import register
            from family_edge.storage import Repository
            print(json.dumps(register(Repository(args.store), args.file, args.kind, args.source,
                                      frames=args.frames, output_root=args.output_root), indent=2))
        elif args.command == "college-links":
            from .identity import college_links
            print(json.dumps(college_links(args.players_csv, json.loads(args.cohort.read_text())), indent=2))
        elif args.command == "legacy-check":
            from .compatibility import run
            result = run(args.models_archive, args.renderer_archive, args.output_root)
            print(json.dumps(result, indent=2))
            return 0 if result["status"] == "PASS" else 1
    except (ValueError, LedgerIntegrityError, FileNotFoundError, PermissionError, sqlite3.DatabaseError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
