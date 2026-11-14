"""Read-only LOCAL dashboard. No auth; intentionally listens on loopback ONLY."""
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape
from pathlib import Path
from urllib.parse import urlparse

from .core import Ledger


def render(state):
    broken = state['integrity'] == 'FAIL'
    gates = "".join('<section class="gate"><div><b>{}</b><small>{}</small></div><span>UNVERIFIED</span></section>'.format(
        escape(g['name']), escape(g['owner'])) for g in state['gates'])
    events = state.get('events')
    integrity = 'FAIL — investigate chain' if broken else 'PASS — local chain only'
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta http-equiv="refresh" content="30"><title>PROJECT FAMILY • COMMAND</title><style>
:root{{color-scheme:dark;font-family:system-ui,-apple-system,sans-serif;background:#091422;color:#e7edf7}}*{{box-sizing:border-box}}body{{margin:0;padding:20px max(18px,env(safe-area-inset-right)) 48px;max-width:800px;margin-inline:auto}}header{{padding:24px 0;border-bottom:1px solid #354355}}small{{display:block;color:#a5b5ca;font-size:12px;margin-top:5px}}h1{{font-size:25px;letter-spacing:1px;margin:0}}h2{{font-size:16px;margin:25px 0 14px}}.kicker{{color:#f6d487;letter-spacing:2px;font-size:11px;font-weight:800}}.status{{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:18px 0}}.tile{{border-radius:12px;padding:17px;border:1px solid #37455c;background:#122136}}.tile strong{{display:block;font-size:22px;color:#ffbf8a;line-height:1.6}}.tile label{{font-size:11px;color:#a2b2cb}}.gate{{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:13px 0;border-bottom:1px solid #27364a}}.gate b{{display:block;font-size:13px}}.gate span{{color:#ffd198;border:1px solid #876637;border-radius:15px;padding:5px 8px;font-size:9px;font-weight:700}}.note{{padding:13px;border-left:3px solid #daa65c;background:#172237;color:#c0d0e3;font-size:13px;line-height:1.5}}.footer{{font-size:12px;color:#7e93af;margin-top:28px}}
</style></head><body><header><div class="kicker">JOINT BASE FAMILY / ENGINEERING</div><h1>PROJECT FAMILY</h1><small>Research prototype • local read-only dashboard • refresh 30 seconds</small></header><div class="status"><div class="tile"><label>FORTRESS</label><strong>HOLD</strong></div><div class="tile"><label>VAULT</label><strong>NO PROMOTION</strong></div><div class="tile"><label>LEDGER ENTRIES</label><strong>{events if events is not None else 'UNKNOWN'}</strong></div><div class="tile"><label>CHAIN CHECK</label><strong style="font-size:13px">{escape(integrity)}</strong></div></div><p class="note">Source records are not automatically verified. Named personnel are organizational assignments, not active software agents or authenticated signers. This page does not place wagers, publish forecasts, or release assets.</p><h2>Release gates — default deny</h2>{gates}<p class="footer">Data stays in the local ledger. Do not expose this unauthenticated dashboard to the public internet.</p></body></html>'''


def create_local_server(ledger: Ledger, port: int = 0, ticket_store=None, forecast_store=None):
    """Create an unauthenticated loopback-only server for local development/testing."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            allowed = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            host = self.headers.get('Host', '').lower()
            origin = self.headers.get('Origin')
            if host not in allowed or origin is not None and origin not in {'http://' + value for value in allowed}:
                self.send_error(403, 'Local host and origin required')
                return
            path = urlparse(self.path).path
            if path in {'/forecasts', '/api/forecasts'} or path.startswith('/board/'):
                from .forecast_store import ForecastStore
                from .decision_board import render_runs, render_board
                try:
                    store = ForecastStore(forecast_store or Path('runtime/forecasts'))
                    if path.startswith('/board/'):
                        body = render_board(store.board(path[len('/board/'):])).encode()
                    else:
                        reports = store.summaries()
                        body = json.dumps(reports).encode() if path=='/api/forecasts' else render_runs(reports).encode()
                except (ValueError, OSError, sqlite3.Error):
                    self.send_error(503, 'Forecast store unavailable or invalid')
                    return
                self.send_response(200)
                self.send_header('Content-Type','application/json; charset=utf-8' if path=='/api/forecasts' else 'text/html; charset=utf-8')
                self.send_header('Content-Length',str(len(body)))
                self.send_header('Cache-Control','no-store')
                self.send_header('X-Content-Type-Options','nosniff')
                self.end_headers()
                self.wfile.write(body)
                return
            if path in {'/tickets', '/api/tickets'}:
                from .tickets import TicketStore
                from .ticket_audit import audit_tickets
                from .ticket_board import render as render_tickets
                try:
                    snapshot = TicketStore(ticket_store or Path('runtime/tickets')).snapshot()
                    audit = audit_tickets(snapshot)
                    body = (json.dumps(dict(snapshot, audit=audit), indent=2).encode()
                            if path == '/api/tickets' else render_tickets(snapshot).encode())
                except ValueError:
                    self.send_error(503, 'Ticket integrity or input failure')
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8' if path == '/api/tickets' else 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                self.wfile.write(body)
                return
            if path not in {'/', '/api/status'}:
                self.send_error(404)
                return
            status = ledger.summary()
            body = (json.dumps(status, indent=2).encode('utf-8') if path == '/api/status'
                    else render(status).encode('utf-8'))
            self.send_response(200 if status['integrity'] != 'FAIL' else 503)
            self.send_header('Content-Type', 'application/json; charset=utf-8' if path == '/api/status' else 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def run(ledger: Ledger, port: int, ticket_store=None, forecast_store=None):
    srv = create_local_server(ledger, port, ticket_store, forecast_store)
    print(f"LOCAL dashboard: http://127.0.0.1:{port} (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
