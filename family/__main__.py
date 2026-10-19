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
            run(ledger, args.port)
    except (ValueError, LedgerIntegrityError, FileNotFoundError, PermissionError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
