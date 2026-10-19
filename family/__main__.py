"""CLI: python -m family ..."""
import argparse
import json
import sys
from pathlib import Path
from .core import CLASSIFICATIONS, Ledger, LedgerIntegrityError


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
            run(ledger, args.port, mining_store=args.store)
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
    except (ValueError, LedgerIntegrityError, FileNotFoundError, PermissionError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
