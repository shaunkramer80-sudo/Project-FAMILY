"""Portable mobile-readable comparison; never fetches or plays external media."""
from html import escape

from .film_review import CATEGORIES


def render_film_report(report):
    e = lambda value: escape(str(value), quote=True)
    case = report['case']
    synthetic = case['lane'] == 'SYNTHETIC_TEST'
    disagreements = sum(any('DISAGREEMENT' in flag for flag in r['flags']) for r in report['items'])
    gaps = sum('VISIBILITY_GAP' in r['flags'] for r in report['items'])
    cards = []
    for row in report['items']:
        item = row['item']
        status = 'disagreement' if any('DISAGREEMENT' in f for f in row['flags']) else 'review'
        if 'VISIBILITY_GAP' in row['flags']:
            status = 'gap'
        reviews = []
        for note in row['reviews']:
            reviews.append(f'''<section class="review"><h3>{e(note['reviewer'])}</h3>
<p class="tags"><b>{e(note['evidence_state'].replace('_',' '))}</b> · {e(note['finding'])}</p>
<p>{e(note['description'])}</p><dl><dt>Decision quality</dt><dd>{e(note['decision_quality'])}</dd>
<dt>Play outcome</dt><dd>{e(note['outcome'])}</dd><dt>Observation confidence</dt><dd>{e(note['confidence'])}</dd>
<dt>Other explanation</dt><dd>{e(note['alternative_explanation'])}</dd>
<dt>Contrary clip IDs</dt><dd>{e(', '.join(note['contrary_evidence_item_ids']) or 'None supplied')}</dd></dl></section>''')
        cards.append(f'''<article class="item" data-status="{status}" data-category="{e(item['category'])}">
<div class="eyebrow">{e(item['item_id'])} / {e(CATEGORIES[item['category']])}</div>
<h2>{e(item['question'])}</h2><p class="locator">Possession {e(item['possession_id'])} · {e(item['period'])}
{e(item['clock_start'])} → {e(item['clock_end'])}<br>Source {e(item['source_id'])} · clip {e(item['start_seconds'])}–{e(item['end_seconds'])} seconds</p>
<p>{e(item['context'])}</p><p class="flag {status}">{e(' · '.join(f.replace('_', ' ').lower() for f in row['flags']))}</p>
<div class="reviews">{''.join(reviews)}</div><footer>Awaiting reconciliation. No fact has been automatically confirmed.</footer></article>''')
    category_options = ''.join(f'<option value="{e(k)}">{e(v)}</option>' for k, v in CATEGORIES.items())
    sources = ''.join(f'<li><b>{e(s["source_id"])}</b> · {e(s["kind"])}<br><code>{e(s["sha256"])}</code></li>' for s in case['sources'])
    coverage = ''.join(f'<li>{e(title)}</li>' for title in CATEGORIES.values())
    label = 'SYNTHETIC DEMO — NO GAME FOOTAGE REVIEWED' if synthetic else 'RETROSPECTIVE REVIEW — HUMAN RECONCILIATION PENDING'
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PROJECT FAMILY · Film room</title><style>
:root{{color-scheme:dark;--bg:#101610;--panel:#1c241b;--line:#3d4c36;--text:#edf0e6;--muted:#bac5ad;--gold:#e2c477;--red:#ffb3a5}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:17px/1.5 system-ui,sans-serif}}
main{{max-width:1050px;margin:auto;padding:22px 18px 60px}}header{{border-top:5px solid var(--gold);padding-top:16px}}
h1{{font-size:clamp(28px,6vw,46px);margin:4px 0}}h2{{font-size:22px;line-height:1.3}}h3{{font-size:18px;margin:0 0 10px}}
.eyebrow{{font-size:13px;letter-spacing:.1em;color:var(--gold);text-transform:uppercase}}.muted,.locator,dt,footer{{color:var(--muted)}}
.banner{{background:#3c3420;border-left:4px solid var(--gold);padding:14px}}.metrics{{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:20px 0}}
.metric{{background:var(--panel);padding:14px;border:1px solid var(--line)}}.metric strong{{display:block;font-size:30px}}.metric span{{font-size:14px}}
.controls{{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}}label{{display:grid;gap:5px;flex:1;min-width:200px;font-size:14px}}
select,button{{font:inherit;padding:12px;background:var(--panel);color:var(--text);border:1px solid #718463;border-radius:6px;min-height:48px;max-width:100%}}
button{{cursor:pointer}}.item{{border:1px solid var(--line);background:var(--panel);padding:20px;margin:20px 0;border-radius:8px}}
.reviews{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}.review{{background:#131b13;padding:16px;border-left:2px solid #657757;min-width:0}}
.flag{{padding:10px;background:#2f3d2b;border-left:3px solid #a6b58f;font-size:14px}}.flag.disagreement{{background:#41271f;border-color:var(--red);color:#ffd3c8}}
.flag.gap{{background:#3b3323;border-color:var(--gold)}}dt{{margin-top:10px;font-size:13px}}dd{{margin:0;overflow-wrap:anywhere}}
footer{{font-size:13px;margin-top:16px}}details{{padding:16px 0;border-bottom:1px solid var(--line)}}summary{{cursor:pointer;min-height:36px}}
code{{font-size:12px;overflow-wrap:anywhere}}li{{margin:8px 0}}[hidden]{{display:none!important}}.tags{{font-size:14px}}:focus-visible{{outline:3px solid var(--gold);outline-offset:3px}}
@media(max-width:640px){{.reviews{{grid-template-columns:1fr}}main{{padding:16px 12px 40px}}.item{{padding:16px}}.metric{{padding:10px}}.metric span{{font-size:12px}}}}
@media print{{.controls,button{{display:none}}.item{{break-inside:avoid}}}}
</style></head><body><main><header><div class="eyebrow">PROJECT FAMILY / SPORTS RESEARCH</div><h1>Film room</h1><p>{e(case['title'])}</p>
<p class="banner">{label}</p><p class="muted">Two sealed reviews. Compare what each person recorded, what remains uncertain, and where the explanations conflict.</p></header>
<div class="metrics"><div class="metric"><strong>{len(report['items'])}</strong><span>Review items</span></div>
<div class="metric"><strong>{disagreements}</strong><span>Items with disagreement</span></div><div class="metric"><strong>{gaps}</strong><span>Visibility gaps</span></div></div>
<div class="controls"><label>Show<select id="status"><option value="all">All items</option><option value="disagreement">Disagreements</option><option value="gap">Visibility gaps</option><option value="review">Other reviews</option></select></label>
<label>Category<select id="category"><option value="all">All categories</option>{category_options}</select></label><button id="reset" type="button">Reset filters</button></div>
<p id="count" aria-live="polite"></p>{''.join(cards)}
<details><summary>Evidence and review limits</summary><p>Reviewer names are labels, not authenticated identities. Separate entry views reduce cross-contamination but are not access control. The same clip is one source even when two reviewers use it. Confidence describes the observation, never a win probability.</p>
<p>Source hashes bind the reviewed local bytes; they do not prove the footage is authentic or complete. Clip duration and game context are operator-supplied. A score change after a timeout does not establish that the timeout caused it. Decision quality and outcome stay separate.</p><ul>{sources}</ul></details>
<details><summary>All ten review categories</summary><ul>{coverage}</ul><p>Categories are available for new cases. This example does not claim to have reviewed every category.</p></details>
<footer>Case {e(case['case_id'])} · {e(case['lane'])} · no automatic prediction or model update · local report, no external connections</footer></main>
<script>const statusFilter=document.getElementById('status'),categoryFilter=document.getElementById('category');
function filter(){{let visible=0;document.querySelectorAll('.item').forEach(item=>{{item.hidden=!(statusFilter.value==='all'||item.dataset.status===statusFilter.value)||!(categoryFilter.value==='all'||item.dataset.category===categoryFilter.value);if(!item.hidden)visible++;}});document.getElementById('count').textContent=visible+' review items shown';}}
statusFilter.addEventListener('change',filter);categoryFilter.addEventListener('change',filter);document.getElementById('reset').addEventListener('click',()=>{{statusFilter.value='all';categoryFilter.value='all';filter();}});filter();</script></body></html>'''
