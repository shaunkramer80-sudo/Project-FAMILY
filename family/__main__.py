"""CLI: python -m family ..."""
import argparse
import json
import math
import sqlite3
import sys
from pathlib import Path
from .core import CLASSIFICATIONS, Ledger, LedgerIntegrityError


def read_json(path):
    def reject(value):
        raise ValueError('Non-finite JSON number: ' + value)
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate JSON key: ' + key)
            result[key] = value
        return result
    def finite(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError('Non-finite JSON number')
        return number
    raw = path.read_bytes()
    if len(raw) > 10_000_000:
        raise ValueError('Input exceeds 10 MB')
    return json.loads(raw, parse_constant=reject, parse_float=finite, object_pairs_hook=pairs)


def game_scope(bundle):
    if not isinstance(bundle, dict) or bundle.get('league') not in {'NBA', 'NFL', 'CFB'}:
        raise ValueError('Declare one league: NBA, NFL or CFB')
    for row in bundle.get('games', []) + bundle.get('events', []):
        if not isinstance(row, dict):
            raise ValueError('Game rows must be objects')
        if row.get('league', bundle['league']) != bundle['league']:
            raise ValueError('Do not mix leagues in one model run')
    return bundle['league']


def main(argv=None):
    p = argparse.ArgumentParser(prog="family", description="PROJECT FAMILY research-only engineering foundation")
    p.add_argument("--data", type=Path, default=Path("data"), help="Local ledger directory (default: data)")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Create ledger if missing; never overwrite")
    sub.add_parser("status", help="Show evidence/release status as JSON")
    sub.add_parser("verify", help="Verify SHA chain (local integrity only)")
    mine = sub.add_parser('mine', help='Execute preserved historical workers, verification and knowledge import')
    mine.add_argument('--archive', type=Path, required=True)
    mine.add_argument('--output-root', type=Path, default=Path('runtime/mining'))
    mine.add_argument('--store', type=Path, default=Path('runtime/genesis'))
    run = sub.add_parser('run', help='Execute original historical research, EDGE, RED TEAM and learning')
    run.add_argument('--archive', type=Path, required=True)
    run.add_argument('--output-root', type=Path, default=Path('runtime/family-runs'))
    run.add_argument('--store', type=Path, default=Path('runtime/genesis'))
    run.add_argument('--verified-mining-run', type=Path, help='Reuse an already executed, integrity-checked mining stage')
    verify_run = sub.add_parser('run-verify', help='Verify required stages and artifact hashes')
    verify_run.add_argument('--receipt', type=Path, required=True)
    footer = sub.add_parser('run-footer', help='Render every registered person/role and system from actual proof')
    footer.add_argument('--receipt', type=Path, required=True)
    film = sub.add_parser('film-review', help='Source-bound retrospective film review and synthetic demo')
    film.add_argument('--store', type=Path, default=Path('runtime/film-review'))
    film_actions = film.add_subparsers(dest='film_action', required=True)
    for action in ['new', 'submit', 'view', 'seal', 'compare', 'demo']:
        command = film_actions.add_parser(action)
        if action in {'new', 'submit'}:
            command.add_argument('--file', type=Path, required=True)
        if action in {'submit', 'view', 'seal', 'compare'}:
            command.add_argument('--case', required=True)
        if action in {'submit', 'view', 'seal'}:
            command.add_argument('--reviewer', required=True)
        if action == 'compare':
            command.add_argument('--output', type=Path, help='Write portable mobile-readable HTML')
        if action == 'demo':
            command.add_argument('--output-root', type=Path, required=True)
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
    serve.add_argument('--tickets', type=Path, default=Path('runtime/tickets'))
    for name, help_text in [
        ('game-backtest', 'Replay the team-margin baseline in chronological order'),
        ('game-forecast', 'Produce traceable future team forecasts; no automatic bet approval'),
        ('parlay-value', 'Evaluate explicit probability and price scenarios'),
    ]:
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument('--file', type=Path, required=True)
        if name == 'game-forecast':
            cmd.add_argument('--as-of', required=True)
    signal = sub.add_parser('signal-value', help='Compare a training-season signal on a later season')
    signal.add_argument('--file', type=Path, required=True)
    signal.add_argument('--train-season', type=int, required=True)
    signal.add_argument('--test-season', type=int, required=True)
    for name in ['ticket-import', 'ticket-audit']:
        cmd = sub.add_parser(name, help='Record saved receipts' if name=='ticket-import' else 'Report whole-ticket results and shared exposure')
        cmd.add_argument('--store', type=Path, default=Path('runtime/tickets'))
        if name == 'ticket-import':
            cmd.add_argument('--file', type=Path, required=True)
    obs = sub.add_parser('ticket-observe', help='Append a result observation to a saved receipt')
    obs.add_argument('--store', type=Path, default=Path('runtime/tickets'))
    obs.add_argument('--ticket', required=True)
    obs.add_argument('--status', required=True)
    obs.add_argument('--source', required=True)
    obs.add_argument('--observed-at', required=True)
    obs.add_argument('--leg', type=int)
    obs.add_argument('--cash-returned')
    obs.add_argument('--correction-of', type=int)
    obs.add_argument('--reason')
    for name in ['forecast-run', 'forecast-status', 'forecast-refresh', 'parlay-search', 'forecast-board', 'parlay-freeze', 'parlay-status']:
        cmd = sub.add_parser(name, help='Frozen forecast, result tracking and ticket comparison')
        cmd.add_argument('--store', type=Path, default=Path('runtime/forecasts'))
        if name != 'parlay-status':
            cmd.add_argument('--run', required=True)
        if name in {'parlay-freeze','parlay-status'}:
            cmd.add_argument('--comparison',required=True)
        if name in {'forecast-run', 'parlay-search', 'forecast-board','parlay-freeze'}:
            cmd.add_argument('--file', type=Path, required=True)
        if name in {'forecast-run', 'forecast-board'}:
            cmd.add_argument('--source', required=True)
        if name == 'forecast-run':
            cmd.add_argument('--as-of')
        if name == 'forecast-board':
            cmd.add_argument('--board', required=True)
            cmd.add_argument('--output', type=Path, required=True)
            cmd.add_argument('--execution-receipt', type=Path)
        if name in {'parlay-search','parlay-freeze'}:
            if name == 'parlay-search':cmd.add_argument('--decision-at', required=True)
            cmd.add_argument('--minimum-return', type=float, default=2.0)
            cmd.add_argument('--max-legs', type=int, default=2)
            cmd.add_argument('--independence-scenario', action='store_true')
    serve.add_argument('--forecasts', type=Path, default=Path('runtime/forecasts'))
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
        elif args.command == 'mine':
            from .mining import replay
            print(json.dumps(replay(args.archive,args.output_root,args.store),indent=2))
        elif args.command == 'run':
            from .full_run import run_family
            print(json.dumps(run_family(args.archive,args.output_root,args.store,
                                       verified_mining_run=args.verified_mining_run),indent=2))
        elif args.command in {'run-verify','run-footer'}:
            from .full_run import verify_receipt
            result=verify_receipt(args.receipt)
            if args.command=='run-footer':
                from .execution_footer import render_footer
                registry=read_json(Path(__file__).resolve().parents[1]/'family_edge/organization_registry.json')
                print(render_footer(result,registry),end='')
            else:print(json.dumps(result,indent=2))
        elif args.command == 'film-review':
            if args.film_action == 'demo':
                from .film_demo import build_demo
                result = build_demo(args.output_root)
            else:
                from .film_review import FilmReview
                workbench = FilmReview(args.store)
                if args.film_action == 'new':
                    result = workbench.create(read_json(args.file), args.file.resolve().parent)
                elif args.film_action == 'submit':
                    result = workbench.submit(args.case, args.reviewer, read_json(args.file))
                elif args.film_action == 'view':
                    result = workbench.view(args.case, args.reviewer)
                elif args.film_action == 'seal':
                    result = workbench.seal(args.case, args.reviewer)
                else:
                    result = workbench.compare(args.case)
                    if args.output:
                        from .film_report import render_film_report
                        args.output.parent.mkdir(parents=True, exist_ok=True)
                        with args.output.open('x', encoding='utf-8') as handle:
                            handle.write(render_film_report(result))
            print(json.dumps(result, indent=2, allow_nan=False))
        elif args.command == "evidence":
            r = ledger.record_evidence(args.source, args.description,
                                       local_file=args.file, observed_at=args.observed_at)
            print(f"RESEARCH_ONLY evidence #{r['sequence']} hash={r['hash']}")
        elif args.command == "claim":
            r = ledger.record_claim(args.text, args.classification, args.evidence)
            print(f"RESEARCH_ONLY claim #{r['sequence']} hash={r['hash']}")
        elif args.command == "serve":
            from .webapp import run
            run(ledger, args.port, args.tickets, args.forecasts)
        elif args.command in {'game-backtest', 'game-forecast'}:
            from .game_model import replay, forecast
            bundle = read_json(args.file)
            league = game_scope(bundle)
            result = replay(bundle['games']) if args.command=='game-backtest' else forecast(bundle['games'], bundle['events'], as_of=args.as_of)
            result['league'] = league
            print(json.dumps(result, indent=2, allow_nan=False))
        elif args.command == 'parlay-value':
            from .parlay_value import evaluate_parlay
            print(json.dumps(evaluate_parlay(read_json(args.file)), indent=2, allow_nan=False))
        elif args.command == 'signal-value':
            from .signal_value import evaluate_signal
            print(json.dumps(evaluate_signal(read_json(args.file), train_season=args.train_season, test_season=args.test_season), indent=2, allow_nan=False))
        elif args.command == 'ticket-import':
            from .tickets import TicketStore
            print(json.dumps(TicketStore(args.store).import_file(args.file), indent=2))
        elif args.command == 'ticket-observe':
            from .tickets import TicketStore
            print(json.dumps(TicketStore(args.store).observe(args.ticket, args.status,
                observed_at=args.observed_at, source=args.source, leg=args.leg,
                cash_returned=args.cash_returned, correction_of=args.correction_of, reason=args.reason), indent=2))
        elif args.command == 'ticket-audit':
            from .tickets import TicketStore
            from .ticket_audit import audit_tickets
            print(json.dumps(audit_tickets(TicketStore(args.store).snapshot()), indent=2, allow_nan=False))
        elif args.command in {'forecast-run', 'forecast-status', 'forecast-refresh', 'parlay-search', 'forecast-board', 'parlay-freeze', 'parlay-status'}:
            from .forecast_store import ForecastStore, refresh_run
            store = ForecastStore(args.store)
            if args.command == 'forecast-run':
                result = store.freeze(args.run, read_json(args.file), source_reference=args.source, as_of=args.as_of)
            elif args.command == 'forecast-status':
                result = store.report(args.run)
            elif args.command == 'forecast-refresh':
                result = refresh_run(store, args.run)
            elif args.command == 'parlay-search':
                from .parlay_search import compare_tickets
                result = compare_tickets(store.report(args.run), read_json(args.file), decision_at=args.decision_at,
                                         minimum_return=args.minimum_return, max_legs=args.max_legs,
                                         independence_scenario=args.independence_scenario)
            elif args.command == 'parlay-freeze':
                result=store.freeze_parlays(args.comparison,args.run,read_json(args.file),
                                            minimum_return=args.minimum_return,max_legs=args.max_legs,
                                            independence_scenario=args.independence_scenario)
            elif args.command == 'parlay-status':
                result=store.parlay_report(args.comparison)
            else:
                from .decision_board import render_board
                store.freeze_board(args.board, args.run, read_json(args.file), source_reference=args.source)
                board = store.board(args.board)
                if args.execution_receipt:
                    board['execution_receipt_path']=str(args.execution_receipt)
                args.output.parent.mkdir(parents=True,exist_ok=True)
                args.output.write_text(render_board(board),encoding='utf-8')
                result = {'board_id':args.board, 'selected':len(board['rows']), 'output':str(args.output)}
            print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, LedgerIntegrityError, FileNotFoundError, FileExistsError, PermissionError, KeyError, TypeError, sqlite3.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
