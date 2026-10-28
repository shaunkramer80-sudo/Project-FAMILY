from pathlib import Path
import json,datetime,hashlib,re,html
p=Path(__file__).resolve().parent
j=json.loads((p/'roman_2026_gamelog.json').read_text());named=json.loads((p/'PRELIMINARY_NAMED_STATS.json').read_text());rows=[];checks=0
for r in named:
 q=p/f"summary_{r['event_id']}.json";s=json.loads(q.read_text());assert s['header']['competitions'][0]['status']['type']['completed']
 team=next(t for t in s['boxscore']['players'] if str(t['team']['id'])=='2393');out=dict(r);categories={}
 for sec in team['statistics']:
  matches=[a for a in sec.get('athletes',[]) if str(a.get('athlete',{}).get('id'))=='5194626']
  if matches:
   assert len(matches)==1;categories[sec['name']]=dict(zip(sec['labels'],matches[0]['stats']))
 assert int(categories['rushing']['TD'])==int(r['stats']['rushingTouchdowns']);checks+=1
 assert int(categories['passing']['TD'])==int(r['stats']['passingTouchdowns']);checks+=1
 assert categories['passing']['C/ATT'].split('/')[1]==r['stats']['passingAttempts'];checks+=1
 rush_td=int(categories['rushing']['TD']);recv_td=int(categories.get('receiving',{}).get('TD',0));other=sum(int(v.get('TD',0)) for k,v in categories.items() if k not in ['passing','rushing','receiving'])
 personal=[sp for sp in s.get('scoringPlays',[]) if str(sp.get('team',{}).get('id'))=='2393' and sp.get('text','').strip().startswith('Roman Gagliano')]
 assert len(personal)==rush_td+recv_td+other;checks+=1
 out.update({'rush_td':rush_td,'receiving_td':recv_td,'other_personal_td':other,'passing_td_excluded_from_ATD':int(r['stats']['passingTouchdowns']),'personal_ATD_hit':int(rush_td+recv_td+other>0),'played_evidence':'Exact player passing/rushing boxscore rows with attempts; not DNP zero fill','receiving_evidence':'No Roman receiving row in complete boxscore; scoring-play text confirms no personal receiving score' if 'receiving' not in categories else 'Exact player receiving row','personal_scoring_plays':[x['text'] for x in personal],'summary_sha256':hashlib.sha256(q.read_bytes()).hexdigest()})
 rows.append(out)
text=(p/'official_today_preview.html').read_text();text=re.sub(r'<script\b[^>]*>.*?</script>','',text,flags=re.S|re.I);text=html.unescape(re.sub('<[^>]+>',' ',text));text=re.sub(r'\s+',' ',text)
role=[]
for m in re.finditer('Gagliano',text):
 seg=text[max(0,m.start()-150):m.start()+400]
 if any(w in seg.lower() for w in ['consecutive','straight','quarterback','starter']):role.append(seg)
hits=sum(r['personal_ATD_hit'] for r in rows);n=len(rows);now=datetime.datetime.now(datetime.timezone.utc).isoformat()
out={'schema':'FAMILY_ROMAN_PERSONAL_ATD_HISTORY_V1','frozen_at_utc':now,'player':'Roman Gagliano','team':'Middle Tennessee Blue Raiders','player_id':'5194626','team_id':'2393','target_event_id':'401871058','target_opponent':'Kennesaw State Owls','target_start_earliest_utc':'2026-10-28T23:00Z','scope':'Current2026regularseason played games; descriptive personal touchdown-scorer history, not trained/calibrated forecast','market_definition':'Personally score rushing, receiving or eligible return/recovery touchdown; passing touchdowns do not make the passer a touchdown scorer. Exact book settlement rules remain a separate check.','books_consulted_for_this_blind_lane':False,'rows':rows,'summary':{'n_played':n,'ATD_hits':hits,'ATD_misses':n-hits,'observed_rate':hits/n,'Beta1_1_reference':(hits+1)/(n+2),'rushing_TDs':sum(r['rush_td'] for r in rows),'receiving_TDs':sum(r['receiving_td'] for r in rows),'other_personal_TDs':sum(r['other_personal_td'] for r in rows),'passing_TDs_excluded':sum(r['passing_td_excluded_from_ATD'] for r in rows),'rush_attempts':sum(int(r['stats']['rushingAttempts']) for r in rows),'rush_yards':sum(int(r['stats']['rushingYards']) for r in rows)},'role':{'source':'https://goblueraiders.com/news/2026/10/28/football-blue-raiders-face-defending-cusa-champs-at-floyd-tonight','current_QB_role':'Official today preview identifies Roman as offense leader/currentQB; final game-day medical clearance not separately verified','primary_role_context_extracts':role[:3]},'checks':{'exact_boxscore_vs_gamelog_assertions':checks,'raw_summary_count':len(rows),'row_id_unique':len({r['event_id'] for r in rows})==n,'freeze_before_event':now<'2026-10-28T23:00:00+00:00'},'limitations':['Seven appearances are a small sample; empirical/Beta references are not opponent-adjusted or calibrated future probabilities','MurrayState opener was weather-shortened with11:01remainingfourthquarter; retained as played, no hypothetical adjustment','Official roster stats snippet had onlysixgames, so latestFIUgame captured via exactseventhboxscore; not silently treated as rosterseasoncompleteness','No final currentinjury clearance, redzoneplay-design evidence or goal-line carry split established','No bookprice consulted; no trainedFAMILYATDmodel fit or external model import','Historical personalreceiving/otherTD zeros corroborated by complete teamstat/scoringplays, not because playerDNP']}
assert out['checks']['freeze_before_event'];(p/'HISTORY_FREEZE.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({'frozen_at':now,'summary':out['summary'],'checks':out['checks'],'role_extracts':role[:2]},indent=2))
