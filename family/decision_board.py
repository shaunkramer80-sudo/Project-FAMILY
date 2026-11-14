"""Selection-only daily board from an immutable board record."""
from html import escape
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import json
from .execution_footer import render_footer


def board_execution_footer(board):
    path=board.get('execution_receipt_path')
    if path:
        from .full_run import verify_receipt
        receipt=verify_receipt(path)
        if receipt['run_id']!=board['run_id']:
            raise ValueError('Execution receipt belongs to a different run')
    else:
        receipt={'run_id':board['run_id'],'scope':'NO MATCHING EXECUTION RECEIPT',
                 'stages':[],'coverage':{},'receipt_path':'Not supplied'}
    registry=json.loads((Path(__file__).resolve().parents[1]/'family_edge/organization_registry.json').read_text())
    return render_footer(receipt,registry)

def render_board(board):
    esc=lambda value:escape(str(value),quote=True)
    cards=[]
    for r in board['rows']:
        local=datetime.fromisoformat(r['starts_at'].replace('Z','+00:00')).astimezone(ZoneInfo('America/Los_Angeles'))
        odds=f"{r['american_odds']:+d}"
        status='Won' if r['won'] is True else 'Lost' if r['won'] is False else 'Not settled'
        p=r.get('model_probability')
        model='No probability estimate' if p is None else f"Model estimate {p:.1%} • unvalidated"
        cards.append(f"""<article>
          <header><h2>{esc(r['team_name'])}</h2><strong>ML {esc(odds)}</strong></header>
          <p class="match">vs {esc(r['opponent'])} • {esc(local.strftime('%d %b • %I:%M %p'))} Pacific</p>
          <div class="columns"><section><h3>Why selected</h3><p>{esc(r['reason'])}</p></section>
          <section class="risk"><h3>What can beat it</h3><p>{esc(r['risk'])}</p></section></div>
          <footer>{esc(status)} • {esc(model)}</footer>
          <details><summary>Source and model trace</summary><p>Quote: {esc(r['quote_source'])} at {esc(r['quoted_at'])}</p>
          <p>Event {esc(r['event_id'])} • model agreement: {esc(r['agrees_with_model'])}</p></details>
        </article>""")
    content=''.join(cards)
    execution_text=board_execution_footer(board)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
    <title>FAMILY decision board</title><style>
    *{{box-sizing:border-box}}body{{margin:0;padding:12px;background:#10291f;color:#f1eddf;font:17px/1.4 system-ui,sans-serif;max-width:760px;margin-inline:auto}}
    h1{{font-size:30px;margin:8px 0;color:#dbb769}}.intro{{margin:4px 0 16px}}
    article{{background:#f1eddf;color:#152a21;border-radius:8px;margin:12px 0;overflow:hidden}}
    article header{{display:flex;justify-content:space-between;gap:12px;background:#254435;color:white;padding:12px}}
    h2{{font-size:23px;margin:0}}header strong{{font-size:23px;white-space:nowrap}}.match{{margin:10px 12px;font-weight:650}}
    .columns{{display:grid;grid-template-columns:1fr 1fr;gap:18px;padding:0 12px 12px}}section{{min-width:0;overflow-wrap:anywhere}}
    h3{{font-size:14px;text-transform:uppercase;margin:4px 0;color:#146140}}section p{{margin:5px 0}}.risk h3,.risk p{{color:#a42f29}}
    footer,details{{padding:9px 12px;border-top:1px solid #c6cbbb;font-size:13px}}details p{{overflow-wrap:anywhere}}
    </style></head><body><h1>COMMAND DECISION BOARD</h1>
    <p class="intro">{esc(board['board_id'])} • {len(board['rows'])} analyst selections<br>Frozen {esc(board['frozen_at'])}</p>
    {content}<p>Run: {esc(board['run_id'])} • model {esc(board['model']['model_id'])}<br>
    Model forecasts and analyst selections are separate. No automatic wagering or validated-edge claim.</p>
    <pre style="white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.5 system-ui;border-top:1px solid #77907b;padding-top:14px">{esc(execution_text)}</pre></body></html>"""



def render_runs(reports):
    esc=lambda value:escape(str(value),quote=True)
    body=[]
    for r in reports:
        rows=''.join("<tr><td>"+esc(f['away_name'])+" at "+esc(f['home_name'])+"</td><td>"
                     +esc(f['home_name'] if f['winner']==f['home'] else f['away_name'])
                     +"</td><td>"+esc(f['result_status'])+"</td></tr>" for f in r['forecasts'])
        body.append("<section><h2>"+esc(r['run_id'])+"</h2><p>"
                    +f"{r['wins']}/{r['graded_games']} decided; {r['pending_games']} pending"
                    +"</p><table><tr><th>Game</th><th>Model pick</th><th>Result</th></tr>"+rows+"</table></section>")
    return """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FAMILY model tracker</title>
    <style>body{font:17px system-ui;max-width:800px;margin:20px auto;padding:12px;color:#172b20;background:#f1eddf}td,th{text-align:left;padding:10px;border-bottom:1px solid #aaa}table{width:100%;border-collapse:collapse}section{margin-bottom:25px}</style></head><body><h1>MODEL TRACKER</h1><p>Experimental forecasts, not a betting command sheet. Each run is scored separately. Results refresh only when the collector is run.</p>"""+''.join(body)+"</body></html>"
