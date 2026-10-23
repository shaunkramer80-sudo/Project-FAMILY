"""Local, read-only mobile command dashboard. Never expose unauthenticated service publicly."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape
from pathlib import Path
from urllib.parse import urlparse
from .core import Ledger

def artwork_catalog():
    """Read only the checked-in metadata; never assume image bytes are present."""
    path = Path(__file__).with_name("artwork_registry.json")
    try:
        return json.loads(path.read_text(encoding="utf-8"))["records"]
    except (OSError, ValueError, KeyError, TypeError):
        return []

def render(state):
    bad = state.get("integrity") == "FAIL"
    gates = "".join(
        '<li><div><strong>{}</strong><small>{}</small></div><em>{}</em></li>'.format(
            escape(str(g.get("name",""))), escape(str(g.get("owner",""))),
            escape(str(g.get("state","UNVERIFIED"))))
        for g in state.get("gates", []))
    systems = [
        ("Evidence", "GENESIS", "Research records only"),
        ("Knowledge", "TREE OF KNOWLEDGE", "Full archive not yet imported"),
        ("Predictions", "PROJECT DIAMOND", "Research only — no verified edge"),
        ("Daily Brief", "SHAY", "Not connected yet"),
        ("Helping People", "SCOUT", "Not connected yet"),
        ("Security", "SENTINEL", "Authorization not verified"),
    ]
    cards = "".join(
        '<article class="system"><div><b>{}</b><small>{}</small></div><span>{}</span></article>'.format(
            escape(title),escape(note),escape(code)) for title,code,note in systems)
    recent = state.get("recent") or []
    activity = "".join(
        "<li>#{} — {} <small>{}</small></li>".format(
            escape(str(item.get("sequence","?"))),
            escape(str(item.get("kind","UNKNOWN")).replace("_"," ").title()),
            escape(str(item.get("timestamp_utc","")))) for item in reversed(recent)
    ) or "<li>No activity recorded yet.</li>"
    art = artwork_catalog()
    grouped = []
    for status, heading in (("APPROVED_VISUAL","APPROVED DESIGN"),("PENDING_APPROVAL","AWAITING APPROVAL"),("PREVIOUS_VERSION","PREVIOUS VERSION"),("REJECTED","REJECTED")):
        matching = [a for a in art if a.get("status") == status]
        rows = "".join('<li><b>{}</b><small>{}</small><small>Original file: {}</small></li>'.format(
            escape(str(a.get("title", "Untitled"))),
            escape("Original not yet imported" if not a.get("asset_available") else "Image on file"),
            escape(str(a.get("filename") or "Filename not recorded"))) for a in matching)
        grouped.append('<h3>{} ({})</h3><ul class="activity">{}</ul>'.format(
            heading, len(matching), rows or "<li>No items recorded.</li>"))
    art_html = "".join(grouped)
    entries = escape(str(state.get("events") if not bad else "UNKNOWN"))
    health = "PROBLEM — CHECK LEDGER" if bad else "LOCAL CHECK ONLY"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0a1727"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="FAMILY"><link rel="manifest" href="/manifest.webmanifest"><link rel="icon" href="/icon.svg"><meta http-equiv="refresh" content="60">
<title>PROJECT FAMILY — Command Center</title><style>
:root{{font-family:system-ui,-apple-system,sans-serif;background:#081523;color:#eaf1f8;color-scheme:dark}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;padding-bottom:95px}}
header{{padding:calc(18px + env(safe-area-inset-top)) 17px 20px;background:#132439;border-bottom:2px solid #ab905b}}
main{{max-width:850px;margin:auto;padding:0 16px}}
small{{display:block;color:#acc0d5;font-size:12px;line-height:1.5}}
.kicker{{font-weight:800;letter-spacing:2px;font-size:11px;color:#edcb86}}
h1{{font-size:27px;margin:8px 0 5px}}h2{{font-size:17px;margin:26px 0 13px}}
.intro{{background:#1c2b3c;border-left:4px solid #edbb6c;padding:15px;margin:16px 0;border-radius:8px;line-height:1.5}}
.stats{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}
.tile{{padding:16px 13px;border:1px solid #3a4d65;background:#14263c;border-radius:12px;min-width:0}}
.tile strong{{display:block;font-size:20px;margin-top:9px;color:#fac887;overflow-wrap:anywhere}}
.tile strong.fail{{color:#ff8a82}}.tile label{{color:#b8cade;font-size:11px}}
.system,.gates li{{display:flex;align-items:center;justify-content:space-between;gap:12px;border-radius:12px;border:1px solid #34465d;padding:14px;margin:9px 0;background:#112237}}
.system b,.gates strong{{font-size:14px}}.system span{{font-size:10px;color:#edc486;text-align:right;max-width:108px}}
.gates em{{font-style:normal;color:#ffc48d;font-size:10px;white-space:nowrap}}
ul{{padding:0;list-style:none}}.activity li{{padding:12px 3px;border-bottom:1px solid #32445b;font-size:13px}}
footer{{font-size:12px;color:#a9bbcf;line-height:1.6;margin:25px 0}}
nav{{position:fixed;left:0;right:0;bottom:0;display:flex;background:#0b1a2b;border-top:1px solid #465b77;padding:9px 12px calc(9px + env(safe-area-inset-bottom));gap:8px}}
nav a{{display:block;flex:1;text-align:center;padding:12px 3px;border-radius:9px;background:#233954;color:#fff;text-decoration:none;font-size:13px;font-weight:700}}
nav a:focus-visible{{outline:3px solid #edc486}}
</style></head><body><header><div class="kicker">JOINT BASE FAMILY</div>
<h1>Command Center</h1><small>Simple status • read-only prototype • refreshes every minute</small></header>
<main><div class="intro"><b>YOUR NEXT STEP</b><br>Review system readiness below. No live systems are being released, and no bets are placed from this screen.</div>
<section id="home"><h2>At a glance</h2><div class="stats">
<div class="tile"><label>FORTRESS</label><strong>{escape(str(state.get("release","HOLD")))}</strong></div>
<div class="tile"><label>VAULT</label><strong>{escape(str(state.get("vault","NO_PROMOTION")).replace("_"," "))}</strong></div>
<div class="tile"><label>Recorded items</label><strong>{entries}</strong></div>
<div class="tile"><label>Ledger health</label><strong class="{'fail' if bad else ''}" style="font-size:15px">{health}</strong></div>
</div></section>
<section id="systems"><h2>FAMILY Systems</h2>{cards}</section>
<section id="gates"><h2>Safety & approval checks</h2><small>Every check must be independently verified before any release. These are NOT approvals.</small><ul class="gates">{gates}</ul></section>
<section id="artwork"><h2>Artwork Library</h2><div class="intro"><b>DESIGN APPROVAL IS NOT DATA APPROVAL.</b><br>These are inventory records. Original images must be recovered and checksum-verified before they appear here.</div>{art_html}</section>
<section id="activity"><h2>Recent recorded activity</h2><ul class="activity">{activity}</ul></section>
<footer>This is a local, unauthenticated development interface. Do not publish it on the internet. Status comes from this repository's local ledger, not from connected services or active human signers.</footer>
</main><nav aria-label="Jump to section"><a href="#home">Home</a><a href="#systems">Systems</a><a href="#gates">Checks</a><a href="#artwork">Art</a><a href="#activity">Activity</a></nav>
<script>if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("/sw.js").catch(()=>{{}});</script></body></html>"""

def create_local_server(ledger: Ledger, port: int = 0):
    """Loopback-only server; no external/public binding."""
    assets = {"/manifest.webmanifest": ("application/manifest+json", "manifest.webmanifest"), "/icon.svg": ("image/svg+xml", "icon.svg"), "/sw.js": ("text/javascript", "sw.js")}
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlparse(self.path).path
            if path not in {"/", "/api/status", *assets}:
                self.send_error(404)
                return
            if path in assets:
                mime, filename = assets[path]
                body = (Path(__file__).parent / "static" / filename).read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)
                return
            status = ledger.summary()
            body = (json.dumps(status, indent=2).encode("utf-8") if path == "/api/status"
                    else render(status).encode("utf-8"))
            self.send_response(503 if status.get("integrity") == "FAIL" else 200)
            self.send_header("Content-Type", "application/json; charset=utf-8" if path == "/api/status" else "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; manifest-src 'self'; img-src 'self'; connect-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)

def run(ledger: Ledger, port: int):
    srv = create_local_server(ledger, port)
    print(f"LOCAL dashboard: http://127.0.0.1:{srv.server_port} (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
