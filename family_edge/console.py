"""Minimal local operator interface. No cosmetic redesign, external accounts or hosting."""
from __future__ import annotations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import json
import secrets
import threading
from .configuration import load
from .domain import FamilyError, now
from .intake import Intake
from .replay import Replay
from .reporting import status, run_report
from .postmortem import CaseInvestigator
from .film import FilmDesk
from .oracle_football import OracleFootball
from .oracle_pattern_coa import inventory as pattern_inventory

PAGE = '''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FAMILY EDGE Workbench</title></head>
<body><h1>FAMILY — EDGE Workbench</h1><p>CODE-WRITTEN / UNTESTED. Research only. FORTRESS HOLD; no VAULT promotion.</p>
<p>Original facts → baseline → sealed forecast → outcome reveal → similar cases → candidate patterns → later-game comparison.</p>
<nav><button data-read="status">People &amp; systems</button><button data-read="cases">Revealed cases</button><button data-read="patterns">Candidate patterns</button><button data-read="film">Film queue</button></nav>
<h2>Execute a research operation</h2><p>This runs the selected program operation, not a test. Input file paths refer to this computer.</p>
<select id="action"><option>oracle-encounter-context</option><option>oracle-nhl-encounters</option><option>oracle-bind-current</option><option>oracle-tracked-handoff</option><option>oracle-career-batch</option><option>oracle-archive-career</option><option>oracle-performance-batch</option><option>oracle-consensus-compare</option><option>oracle-pregame-batch</option><option>oracle-nba-forecast</option><option>oracle-pattern-coa</option><option>oracle-football-batch</option><option>oracle-football-forecast</option><option>register</option><option>run</option><option>source</option><option>import</option><option>forecast</option><option>reveal</option><option>film-note</option></select>
<p><textarea id="body" rows="14" cols="85" aria-label="Operation JSON">{}</textarea></p><button id="execute">Execute operation</button>
<h2>Result</h2><pre id="result" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre>
<script nonce="TOKEN">
const out=document.querySelector('#result');
async function read(path){const r=await fetch('/api/'+path);out.textContent=JSON.stringify(await r.json(),null,2)}
document.querySelectorAll('[data-read]').forEach(b=>b.onclick=()=>read(b.dataset.read));
document.querySelector('#execute').onclick=async()=>{try{const data=JSON.parse(document.querySelector('#body').value);out.textContent='Operation running';const r=await fetch('/api/'+document.querySelector('#action').value,{method:'POST',headers:{'Content-Type':'application/json','X-Family-Token':'TOKEN'},body:JSON.stringify(data)});out.textContent=JSON.stringify(await r.json(),null,2)}catch(e){out.textContent=String(e)}};
read('status');
</script></body></html>'''

def serve(root: str, config: str | None, port: int) -> None:
    if not 1024<=port<=65535: raise FamilyError('Choose a local non-privileged TCP port.')
    repo,policy,specs=load(root,config)
    repo.initialize()
    token=secrets.token_urlsafe(32); lock=threading.Lock()
    engine=Replay(repo,policy,specs)
    class Handler(BaseHTTPRequestHandler):
        def allowed_host(self):
            return self.headers.get('Host') in (f'127.0.0.1:{port}',f'localhost:{port}')
        def answer(self, code, payload, html=False):
            raw=payload.encode() if html else json.dumps(payload,allow_nan=False).encode()
            self.send_response(code)
            self.send_header('Content-Type','text/html; charset=utf-8' if html else 'application/json')
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',f"default-src 'self'; script-src 'nonce-{token}'; object-src 'none'; frame-ancestors 'none'")
            self.end_headers();self.wfile.write(raw)
        def do_GET(self):
            if not self.allowed_host(): self.answer(403,{'error':'Local host only'});return
            parsed=urlparse(self.path); query=parse_qs(parsed.query)
            try:
                if parsed.path=='/': self.answer(200,PAGE.replace('TOKEN',token),True);return
                if parsed.path=='/api/status': result=status(repo)
                elif parsed.path=='/api/oracle-football-status': result=OracleFootball(repo,policy).status()
                elif parsed.path=='/api/oracle-pattern-status': result=pattern_inventory()
                elif parsed.path=='/api/cases': result=repo.rows('cases','case')
                elif parsed.path=='/api/patterns': result=repo.rows('patterns','candidate')
                elif parsed.path=='/api/film': result=repo.rows('film','queue')
                elif parsed.path=='/api/dossier': result=CaseInvestigator(repo,policy,specs).dossier(query['id'][0])
                elif parsed.path=='/api/report': result=run_report(repo,query['id'][0])
                else: self.answer(404,{'error':'Unknown route'});return
                self.answer(200,result)
            except (FamilyError,ValueError,KeyError,OSError) as e: self.answer(400,{'error':str(e)})
        def do_POST(self):
            if not self.allowed_host() or not secrets.compare_digest(self.headers.get('X-Family-Token',''),token):
                self.answer(403,{'error':'Local authenticated operation token required'});return
            if self.headers.get('Content-Type')!='application/json': self.answer(415,{'error':'JSON required'});return
            if not lock.acquire(blocking=False): self.answer(409,{'error':'Another operation is running'});return
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=2_000_000: raise FamilyError('Request size outside limit.')
                data=json.loads(self.rfile.read(size))
                if self.path=='/api/register': result=engine.register(data)
                elif self.path=='/api/oracle-football-forecast': result=engine.football_forecast(data)
                elif self.path=='/api/oracle-pattern-coa': result=engine.pattern_coa(data)
                elif self.path=='/api/oracle-pregame-batch': result=engine.pregame_batch(data['requests'])
                elif self.path=='/api/oracle-nba-forecast': result=engine.nba_forecast(data)
                elif self.path=='/api/oracle-encounter-context': result=engine.encounter_context(data)
                elif self.path=='/api/oracle-nhl-encounters': result=engine.nhl_encounter_source(data)
                elif self.path=='/api/oracle-bind-current': result=engine.matchup_bindings(data['requests'])
                elif self.path=='/api/oracle-tracked-handoff': result=engine.tracked_handoff(data)
                elif self.path=='/api/oracle-career-batch': result=engine.career_batch(data['requests'])
                elif self.path=='/api/oracle-archive-career': result=engine.archive_career(data)
                elif self.path=='/api/oracle-performance-batch': result=engine.performance_batch(data['requests'])
                elif self.path=='/api/oracle-consensus-compare': result=engine.consensus_compare(data)
                elif self.path=='/api/oracle-football-batch': result=engine.football_batch(data['requests'])
                elif self.path=='/api/run': result=engine.run(data['run_id'],data.get('max_games',500))
                elif self.path=='/api/source': result=Intake(repo,policy).source(data['metadata'],data['file'])
                elif self.path=='/api/import': result=Intake(repo,policy).import_jsonl(data['kind'],data['file'])
                elif self.path=='/api/forecast': result=engine.forecast(data['run_id'],data['event_id'])
                elif self.path=='/api/reveal':
                    plan=engine._plan(data['run_id']);result=engine.release_known(data['run_id'],now(),set(plan['event_ids']))
                elif self.path=='/api/film-note': result=FilmDesk(repo).annotate(data)
                else: self.answer(404,{'error':'Unknown operation'});return
                self.answer(200,result)
            except (FamilyError,ValueError,KeyError,TypeError,OSError) as e: self.answer(400,{'error':str(e),'fortress':'HOLD'})
            finally: lock.release()
        def log_message(self,format,*args): pass
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    print(f'Local research console: http://127.0.0.1:{port} — not exposed to the Internet')
    try: server.serve_forever()
    finally: server.server_close()
