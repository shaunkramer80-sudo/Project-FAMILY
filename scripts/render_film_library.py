"""Render the source-bound film inventory as a portable, mobile report."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import html
import json

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'research/video_library'
NCAA = DATA / 'ncaa_20261114'
e = lambda value: html.escape(str(value), quote=True)


def link(url, label):
    return f'<a href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(label)} ↗</a>'


def render():
    catalog = json.loads((DATA / 'CATALOG.json').read_text())
    receipt = json.loads((NCAA / 'BATCH_RECEIPT.json').read_text())
    slate = json.loads((NCAA / 'SLATE.json').read_text())
    scope = json.loads((NCAA / 'SCOPE.json').read_text())
    players = json.loads((NCAA / 'PLAYER_CARDS.json').read_text())
    teams = {t['id']: t['name'] for t in scope['teams']}
    clips = catalog['clips']
    reviewed = [c for c in clips if c['status'] == 'FRAME_SAMPLED']
    roster_counts = {r['team_id']: r['count'] for r in json.loads((NCAA / 'ROSTER_IDENTITIES.json').read_text())}
    takeaways = {
        '2390': 'Fletcher: two goal-line carries show interior traffic and short-yardage usage. Next: compare stopped carries and study Mensah’s protection.',
        '150': 'Sheppard: an outside cut and a goal-line carry while leading 31–3. Next: compare edge containment and personnel across other large leads.',
        '238': 'Curtis: fourth-down sideline throw. Alexander: interior goal-line carry. Next: pressure looks and failed short-yardage snaps.',
        '333': 'Russell: end-zone throws to Edwards and Morgan. Next: how receivers release against contact and how protection holds on unsuccessful snaps.',
        '245': 'Reed: goal-line keeper outside the interior traffic. Craver: close-contact reception. Next: edge containment and contested incompletions.',
        '2633': 'Bishop still carries at the goal line with 1:13 left and a 27–6 lead. One situation only; next: compare late-game substitutions across complete drives.',
        '61': 'Stockton throws deep with 0:19 left and a 35–7 lead. Next: chart comparable score/clock states before describing a coaching tendency.',
        '142': 'Montgomery advances after a short sideline pass; Greco’s interception has an inconsistent broadcast down label. Next: failed YAC opportunities and the original play log.',
        '2483': 'Hill gets outside initial traffic; Moore contests a corner throw. Next: unsuccessful edge runs, catch-point control and receiver release.',
        '130': 'Carr takes off from the pocket in a tied fourth quarter. A Marshall goal-line highlight differs from the recent carry leader shown below; old clips do not establish tomorrow’s role.',
        '99': 'Leavitt carries near the goal line; Jones works through interior traffic. Next: separation of designed keepers, scrambles and actual handoffs.',
        '251': 'Manning’s late-game sideline throw and Watson’s fumble return show different phases. Next: protection failures and who actually forces the loose ball.',
    }
    page = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PROJECT FAMILY · NCAA 14NOV Film Brief</title><style>
:root{color-scheme:dark;--bg:#111711;--panel:#1d281e;--line:#4b5b45;--text:#f2f2e8;--muted:#bfccb7;--gold:#e9cb7c;--green:#b8dda0;--red:#ffb6a9}*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:70px}body{margin:0;background:var(--bg);color:var(--text);font:17px/1.55 system-ui,sans-serif}main{max-width:1100px;margin:auto;padding:20px 18px 60px}header{border-top:5px solid var(--gold);padding:22px 0}h1{font-size:clamp(30px,6vw,48px);line-height:1.1;margin:8px 0 18px}h2{font-size:27px;line-height:1.2;margin-top:28px}h3{font-size:21px;margin:8px 0}h4{font-size:18px;margin:3px 0}.eyebrow,.label{font-size:12px;letter-spacing:.09em;text-transform:uppercase;color:var(--gold)}.muted,small{color:var(--muted)}p{margin:10px 0}.notice{border-left:4px solid var(--gold);background:#302f1f;padding:14px}.good{color:var(--green)}.flag{color:var(--red)}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:9px}.stat{padding:14px;background:var(--panel);border:1px solid var(--line);border-radius:7px}.stat b{display:block;font-size:31px;line-height:1.2}.stat span{font-size:13px}.nav{position:sticky;top:0;z-index:10;display:flex;gap:6px;background:#111711f5;backdrop-filter:blur(8px);padding:10px 0}.nav a{flex:1;text-align:center;padding:9px 5px;border:1px solid var(--line);border-radius:5px;font-size:14px;text-decoration:none}a{color:#d3eabb}button,input,select,textarea{font:inherit;color:var(--text);background:#172017;border:1px solid #849374;border-radius:6px;padding:10px;min-height:46px}input,select,textarea{width:100%}button{cursor:pointer;background:#d8be7b;color:#151a12;font-weight:700;min-width:160px}.columns{display:grid;grid-template-columns:1fr 1fr;gap:14px}.panel,.clip,.source{padding:17px;border:1px solid var(--line);background:var(--panel);border-radius:8px;margin:14px 0}.team{margin:12px 0;border:1px solid var(--line);border-radius:7px;padding:14px}.team summary{font-size:21px}.player{padding:15px 0;border-bottom:1px solid var(--line)}.player:last-child{border:0}.player p{font-size:15px}.tags{display:flex;gap:6px;flex-wrap:wrap}.tag,.tags span{display:inline-block;font-size:11px;letter-spacing:.05em;background:#38482f;border:1px solid #667b56;border-radius:4px;padding:3px 7px}.actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:16px}.actions a{display:inline-block;padding:10px 14px;border:1px solid #829270;border-radius:6px;text-decoration:none;min-height:46px}.controls{display:grid;grid-template-columns:1fr 1fr;gap:10px}label{display:grid;gap:4px;font-size:13px}summary{cursor:pointer;min-height:44px;color:#dfebd7}details{margin:12px 0}code{font-size:12px;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;font-size:15px}th,td{text-align:left;vertical-align:top;padding:10px 7px;border-bottom:1px solid var(--line)}th:first-child,td:first-child{width:92px}th:last-child,td:last-child{width:100px}.nowrap{white-space:nowrap}.clip p{overflow-wrap:anywhere}footer{font-size:13px;color:var(--muted);margin-top:25px}[hidden]{display:none!important}:focus-visible{outline:3px solid var(--gold);outline-offset:3px}@media(max-width:650px){main{padding:14px 12px 40px}.columns{grid-template-columns:1fr}.stat{padding:11px 9px}.stat b{font-size:28px}.stat span{font-size:12px}.panel,.clip,.team{padding:14px}.controls{grid-template-columns:1fr 1fr}table{font-size:13px}th,td{padding:9px 4px}th:first-child,td:first-child{width:72px}th:last-child,td:last-child{width:62px}.nav a{font-size:13px;padding:9px 2px}.source{margin:0}}@media print{.nav{position:static}.controls,button{display:none}.panel,.clip{break-inside:avoid}}
</style></head><body><main><header><div class="eyebrow">PROJECT FAMILY / NCAA FOOTBALL / BATCH 02</div><h1>Know the players.<br>Read the game.</h1><p><strong>Saturday 14 November 2026</strong><br>All kickoff times: Las Vegas / Pacific</p><p class="notice">Tomorrow’s slate, recent player records and actual film observations in one place. This batch covers six matchups; the full schedule is below.</p></header><nav class="nav" aria-label="Report sections"><a href="#tomorrow">Tomorrow</a><a href="#players">Players</a><a href="#film">Film</a><a href="#next">Next build</a></nav>'''
    page += f'<div class="stats"><div class="stat"><b>{receipt["slate_games"]}</b><span>FBS games listed</span></div><div class="stat"><b>{receipt["player_cards"]}</b><span>Player cards / 12 teams</span></div><div class="stat"><b>{receipt["frame_sampled_clips"]}</b><span>New clips frame-sampled</span></div></div><p class="muted">{receipt["roster_entries"]:,} roster entries captured · 21 recent game summaries · 93 new clip entries · 0 full games watched</p>'
    page += '<div class="panel"><h3>What this batch taught us</h3><p><strong>Late-game usage needs exact context.</strong> Bishop’s late goal-line carry and Stockton’s late deep throw are recorded examples. They do not establish either coach’s rule.</p><p><strong>Film role and current role can differ.</strong> Michigan’s Marshall appears in a goal-line highlight; Kuzdzal leads the recent carry sample used for the card. Keep those facts separate.</p><p><strong>Source data need checks.</strong> One receiving stat line is internally inconsistent and is flagged below. No value was silently repaired.</p></div>'
    page += '<section id="tomorrow"><div class="eyebrow">Schedule checked / research scope</div><h2>Tomorrow’s six study matchups</h2><table><thead><tr><th>Kickoff PT</th><th>Matchup</th><th>TV</th></tr></thead><tbody>'
    for game in scope['games']:
        page += f'<tr><td>{e(game["time_pt"])}</td><td><a href="#team-{e(game["teams"][0]["id"])}">{e(game["name"])}</a></td><td>{e(" / ".join(game["networks"]))}</td></tr>'
    page += '</tbody></table><p class="muted">These games define this batch’s coverage, not a recommendation ranking. Schedule is not synced to a calendar.</p>'
    page += '<details><summary>Open all 56 FBS games</summary><label>Find a team<input id="scheduleSearch" type="search" placeholder="Team or network"></label><table><thead><tr><th>Kickoff PT</th><th>Matchup</th><th>TV</th></tr></thead><tbody id="allSchedule">'
    for game in slate['games']:
        page += f'<tr><td>{e(game["time_pt"])}</td><td>{e(game["name"])}</td><td>{e(" / ".join(game["networks"]))}</td></tr>'
    page += '</tbody></table><p class="notice">Ole Miss–Oklahoma: 1:15 PM PT on Saturday 14NOV. The ESPN feed had the wrong date; both schools’ announcements support this correction.</p>'
    page += '<div class="actions">' + link('https://www.ncaa.com/news/football/article/college-football-tv-schedule-game-times-preview', 'NCAA schedule') + link('https://soonersports.com/news/2026/11/11/football-game-primer-ou-vs-ole-miss', 'Oklahoma announcement') + link('https://olemisssports.com/news/2026/11/9/football-kick-time-at-network-set-for-game-at-oklahoma', 'Ole Miss announcement') + '</div></details></section>'
    page += '<section id="players"><div class="eyebrow">Current 2026 roster identity / recent participation</div><h2>Get to know the players</h2><p>Four cards per team: a quarterback, running back and two receivers, selected from the latest recorded participation. These are <strong>not confirmed starters or availability clearances</strong>.</p><label>Find a player or team<input id="playerSearch" type="search" placeholder="Name, team or position"></label>'
    for team in scope['teams']:
        tid = team['id']
        page += f'<details class="team" id="team-{e(tid)}"><summary>{e(team["name"])}</summary><p>{e(takeaways[tid])}</p><p class="muted">{roster_counts[tid]} roster entries captured. Game-day availability: pending verification.</p>'
        for player in (p for p in players if p['team_id'] == tid):
            page += f'<article class="player" data-search="{e(team["name"] + " " + player["name"] + " " + player["position"])}"><div class="tags"><span>{e(player["position"])}</span><span>#{e(player["jersey"])}</span><span>{e(player["class"])}</span></div><h4>{e(player["name"])}</h4>'
            apps = [a for a in player['appearances'] if a['category'] in {'passing','rushing','receiving'}]
            for app in apps:
                day = datetime.fromisoformat(app['date'].replace('Z','+00:00')).astimezone(ZoneInfo('America/Los_Angeles')).strftime('%d %b')
                keys = {'passing':['C/ATT','YDS','TD','INT'], 'rushing':['CAR','YDS','TD'], 'receiving':['REC','YDS','TD']}[app['category']]
                line = ' · '.join(f'{app["stats"][k]} {k}' for k in keys if k in app['stats'])
                page += f'<p><span class="label">{e(day)} / {e(app["category"])}</span><br>{e(line)}</p>'
                if app['integrity_flags']:
                    page += f'<p class="flag"><strong>Verify source:</strong> {e("; ".join(app["integrity_flags"]))}. Reported REC {e(app["stats"].get("REC"))}, YDS {e(app["stats"].get("YDS"))}, LONG {e(app["stats"].get("LONG"))}.</p>'
            page += '<details><summary>Player sources</summary><p>' + link(player['source'], 'Roster data') + '</p>'
            for event_id in dict.fromkeys(a['event_id'] for a in player['appearances']):
                page += '<p>' + link(f'https://www.espn.com/college-football/boxscore/_/gameId/{event_id}', 'Recorded game box score') + '</p>'
            page += '<p class="muted">Source-reported stats; not independently verified. No medical inference or workload guarantee.</p></details></article>'
        page += '</details>'
    page += '</section><section id="film"><div class="eyebrow">Original observations / source links / limits</div><h2>Film room</h2><p>24 new NCAA clips were visually inspected using frame samples. Across all batches: ' + str(len(reviewed)) + ' sampled clips, ' + str(len(clips)) + ' catalog entries. The unreviewed queue is labeled separately.</p><div class="controls"><label>Sport<select id="sport"><option value="NCAA">NCAA football</option><option value="all">All sports</option><option>NBA</option><option>NFL</option></select></label><label>Review status<select id="state"><option value="sampled">Frame-sampled</option><option value="queue">Awaiting review</option><option value="all">All entries</option></select></label></div><label>Find footage<input id="filmSearch" type="search" placeholder="Player, team or lesson"></label><p id="filmCount" aria-live="polite"></p>'
    for c in sorted(clips, key=lambda c: c.get('batch_id') != 'NCAA_20261114_B02'):
        sampled = c['status'] == 'FRAME_SAMPLED'
        names = ' · '.join(p['name'] for p in c.get('named_players', []))
        team_names = ' · '.join(teams.get(t, t) for t in c.get('team_ids', []))
        search = ' '.join([c['title'], names, team_names, c.get('observation',''), c.get('interpretation','')])
        page += f'<article class="clip" data-sport="{e(c["sport"])}" data-state="{"sampled" if sampled else "queue"}" data-search="{e(search)}"><div class="tags"><span>{e(c["sport"])}</span><span>{"FRAME SAMPLED" if sampled else "NOT YET REVIEWED"}</span></div><h3>{e(c["title"])}</h3><p class="muted">{e(names)}{(" / " + e(team_names)) if team_names else ""}</p>'
        if sampled:
            clock = c.get('clock')
            clock_label = f'{c.get("period", "")} {clock[0]} → {clock[1]}' if clock else 'Unavailable in this sample'
            page += f'<p class="label">Observed</p><p>{e(c["observation"])}</p><p class="label">Question to test next</p><p>{e(c["interpretation"])}</p><details><summary>Evidence & limitations</summary><p>{e(c["limitations"])}</p><p>{e(c["method"])}</p><p>Game clock: {e(clock_label)}</p><p>Sample offsets: {e(", ".join(str(t)+"s" for t in c["sample_times_seconds"]))}. {e(c.get("sample_time_basis", "Requested sample offsets"))}</p><p>Hash scope: {e(c.get("hash_scope", "Acquired source file bytes"))}</p><code>{e(c["sha256"])}</code><p>Second review: pending. Recurring pattern: not established.</p></details>'
        else:
            page += '<p class="muted">Metadata located. No visual observation or lesson is claimed.</p>'
        page += '<div class="actions">' + link(c['url'], 'Source') + (link(c['media_url'], 'Watch clip') if c.get('media_url') else '') + '</div></article>'
    page += '</section><details><summary>Large archives and source access</summary><div class="columns">'
    for collection in catalog['collections']:
        page += f'<article class="source"><div class="eyebrow">{e(collection["sport"])}</div><h3>{e(collection["title"])}</h3><p>{e(collection["size"])}</p><p class="muted">{e(collection["access"])}</p>' + link(collection['url'], 'Open collection') + '</article>'
    page += '</div></details><section id="next" class="panel"><div class="eyebrow">Ready for the next pass</div><h2>Next build</h2><p>Priority: failed plays, full drives, current availability, the flagged stat line, and a second independent review.</p><button id="copyBuild" type="button">Copy next build</button><p id="copyStatus" role="status">Copies the request below. Paste it into chat to start; this button does not run background work.</p><label>Next request<textarea id="nextCommand" rows="5" readonly>' + e(receipt['next_command']) + '</textarea></label></section>'
    page += '<footer>Research snapshot: ' + e(receipt['cutoff']) + '. 15 completed-game review cases; only the first reviewer’s submission is sealed. Edited highlights are a biased sample. No causal, medical, prediction-accuracy or profit claim follows from these observations. No calendar sync, message, purchase or commitment was executed.</footer></main><script>'
    page += '''const $=id=>document.getElementById(id);function filmFilter(){let count=0;document.querySelectorAll('.clip').forEach(c=>{c.hidden=!( $('sport').value==='all'||$('sport').value===c.dataset.sport)||!($('state').value==='all'||$('state').value===c.dataset.state)||!c.dataset.search.toLowerCase().includes($('filmSearch').value.toLowerCase());if(!c.hidden)count++;});$('filmCount').textContent=count+' clip entries shown';}['sport','state','filmSearch'].forEach(id=>$(id).addEventListener('input',filmFilter));filmFilter();$('scheduleSearch').addEventListener('input',()=>document.querySelectorAll('#allSchedule tr').forEach(r=>r.hidden=!r.textContent.toLowerCase().includes($('scheduleSearch').value.toLowerCase())));$('playerSearch').addEventListener('input',()=>{const term=$('playerSearch').value.toLowerCase();document.querySelectorAll('.team').forEach(t=>{let found=false;t.querySelectorAll('.player').forEach(p=>{p.hidden=!p.dataset.search.toLowerCase().includes(term);if(!p.hidden)found=true;});t.hidden=!found;if(term&&found)t.open=true;});});$('copyBuild').addEventListener('click',async()=>{const box=$('nextCommand');try{if(navigator.clipboard&&window.isSecureContext){await navigator.clipboard.writeText(box.value);}else{box.focus();box.select();if(!document.execCommand('copy'))throw Error('copy');}$('copyStatus').textContent='Copied. Paste into chat when ready.';}catch(e){box.focus();box.select();$('copyStatus').textContent='Request selected. Use your device’s Copy action, then paste into chat.';}});</script></body></html>'''
    return page


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render(), encoding='utf-8')
    print(args.output)
