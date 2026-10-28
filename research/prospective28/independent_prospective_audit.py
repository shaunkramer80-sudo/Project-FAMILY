from pathlib import Path
import collections,datetime as dt,hashlib,json,math,sqlite3
from zoneinfo import ZoneInfo
import numpy as np
from scipy.special import expit

P=Path(__file__).resolve().parent;ROOT=P.parent
def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def clock(v):return dt.datetime.fromisoformat(v.replace('Z','+00:00'))
C=sqlite3.connect((ROOT/'injury/FAMILY_INJURY_REPLACEMENT_REPOSITORY_01/injury_replacements.sqlite').as_uri()+'?mode=ro',uri=True);C.row_factory=sqlite3.Row
checks=collections.Counter();sports={};hashes={}
def audit_receipts(directory,start):
 for recpath in directory.rglob('*.receipt.json'):
  rec=read(recpath);raw=recpath.with_name(recpath.name.removesuffix('.receipt.json'))
  if not raw.exists():continue
  if 'sha256' in rec:assert sha(raw)==rec['sha256'],str(raw)
  t=rec.get('completed_at') or rec.get('retrieved_at')
  if t:assert clock(t)<clock(start),(recpath,t)
  checks['raw_receipt_hash_and_before_event']+=1

def probability(features,freeze):
 return float(expit(np.dot((np.array(features)-freeze['scaler_mean'])/freeze['scaler_scale'],freeze['logistic_coefficients'][0])+freeze['logistic_intercept'][0]))

def features(prior,target):
 s=np.array([r['stat'] for r in prior]);m=np.array([r['minutes'] for r in prior]);return [float(s.mean()),float(s.std()),float(s[-5:].mean()),float(m.mean()),float(m[-5:].mean()),float(s.sum()/m.sum()),min(30,(dt.date.fromisoformat(target)-dt.date.fromisoformat(prior[-1]['date'])).days),len(prior)]

p=P/'nba';pre=read(p/'PREREGISTRATION.json');freeze=read(p/'FORECAST_FREEZE.json');model=read(ROOT/'build72/NBA_MODEL_FREEZE.json');assert clock(pre['created_at'])<clock(freeze['frozen_at_utc'])<clock(freeze['event_start']);assert freeze['model_freeze_sha256']==sha(ROOT/'build72/NBA_MODEL_FREEZE.json');assert freeze['preregistration_sha256']==sha(p/'PREREGISTRATION.json')
roster=[]
for tid in ['1','14']:
 for a in read(p/'raw'/f'roster_{tid}.json')['athletes']:roster.append({'id':str(a['id']),'name':a['displayName'],'team_id':tid})
assert pre['selected']==sorted(roster,key=lambda r:(r['name'].casefold(),r['id']))[:4]
score=read(p/'scoreboard.json');event=next(e for e in score['events'] if str(e['id'])==pre['event_id']);assert event['date']==pre['event_start'] and event['status']['type']['state']=='pre'
audit_receipts(p,freeze['event_start']);nba=[]
for case,selected in zip(freeze['cases'],pre['selected']):
 assert all(case[k]==v for k,v in selected.items());pid=case['id'];tid=case['team_id'];expected={}
 for row in C.execute("SELECT g.*,b.team_id verified_team,b.did_not_play,b.stats_json box_stats,b.capture_key box_capture FROM game_observations g JOIN boxscore_observations b ON b.player_id=g.player_id AND b.event_id=g.event_id WHERE g.league='NBA' AND g.player_id=? AND b.team_id=?",(pid,tid)):
  s=json.loads(row['stats_json']);bs=json.loads(row['box_stats']);d=row['event_date'][:10]
  try:stat=float(s['PTS']);mins=float(s['MIN'])
  except (KeyError,TypeError,ValueError):continue
  if row['did_not_play'] or d>'2026-10-26' or mins<=0:continue
  if stat!=float(bs.get('PTS',-1)) or mins!=float(bs.get('MIN',-1)):continue
  expected[row['event_id']]=(d,stat,mins,row['capture_key'],row['box_capture'])
 log=read(p/'raw'/f'log_{pid}_2027.json')
 for season in log['seasonTypes']:
  if 'regular season' not in season.get('displayName','').lower():continue
  for cat in season['categories']:
   if cat.get('type')!='event':continue
   for row in cat.get('events',[]):
    eid=str(row['eventId']);e=log['events'][eid];d=e['gameDate'][:10]
    if d>'2026-10-26':continue
    sp=p/'raw'/f'summary_{eid}.json'
    if not sp.exists():continue
    summary=read(sp)
    if summary['header']['season']['type']!=2 or not summary['header']['competitions'][0]['status']['type']['completed']:continue
    found=[]
    for team in summary['boxscore']['players']:
     for sec in team['statistics']:
      for a in sec['athletes']:
       if str(a['athlete'].get('id'))==pid:found.append((str(team['team']['id']),a,sec['labels']))
    if len(found)!=1 or found[0][0]!=tid or found[0][1].get('didNotPlay'):continue
    _,a,labels=found[0];s=dict(zip(log['labels'],row['stats']));bs=dict(zip(labels,a['stats']));stat=float(s['PTS']);mins=float(s['MIN'])
    if stat!=float(bs['PTS']) or mins!=float(bs['MIN']) or mins<=0:continue
    expected[eid]=(d,stat,mins,f'log_{pid}_2027.json',sp.name)
 prior=sorted(expected.items(),key=lambda kv:(kv[1][0],kv[0]))[-20:]
 actual=[(r['event_id'],(r['date'],r['stat'],r['minutes'],r['source_capture'],r['boxscore_capture'])) for r in case['prior']];assert prior==actual
 checks['NBA_prior_exact_source_boxscore_replays']+=len(prior)
 if len(prior)>=10:
  f=features(case['prior'],'2026-10-28');np.testing.assert_allclose(f,case['features'],atol=1e-12,rtol=1e-12);prob=probability(f,model);assert abs(prob-case['probability_20plus'])<1e-12;checks['frozen_probability_replays']+=1
 else:assert case['status']=='ABSTAIN' and case['probability_20plus'] is None;checks['preserved_abstentions']+=1
 nba.append({'name':case['name'],'prior_n':case['prior_n'],'probability_20plus':case['probability_20plus'],'status':case['status']})
sports['NBA']={'status':'PASS_RESEARCH_ONLY','frozen_at_utc':freeze['frozen_at_utc'],'event_start_utc':freeze['event_start'],'cases':nba}
for path in [p/'FORECAST_FREEZE.json',p/'PREREGISTRATION.json',ROOT/'build72/NBA_MODEL_FREEZE.json']:hashes[str(path.relative_to(ROOT))]=sha(path)

p=P/'nhl';pre=read(p/'SELECTION_PREREGISTRATION.json');packet=read(p/'CURRENT_NHL_PACKET_DATE_CORRECTED.json');roster=[]
for group in read(p/'espn_roster_SEA.json')['athletes']:
 for a in group['items']:
  if a.get('position',{}).get('abbreviation')!='G':roster.append((a['displayName'],str(a['id'])))
assert [(a['name'],a['provider_player_id']) for a in pre['players']]==sorted(roster,key=lambda a:(a[0].casefold(),a[1]))[:4]
score=read(p/'espn_scoreboard.json');event=next(e for e in score['events'] if str(e['id'])==pre['event']);assert event['date']==pre['target_start_utc'] and event['status']['type']['state']=='pre';audit_receipts(p,pre['target_start_utc'])
for player in packet['selected_players']:
 pid=player['player']['provider_player_id'];expected={}
 for season in [2026,2027]:
  path=p/f'espn_log_{pid}_{season}.json';log=read(path)
  for s in log['seasonTypes']:
   if 'regular season' not in s['displayName'].lower():continue
   for cat in s['categories']:
    if cat.get('type')!='event':continue
    for r in cat.get('events',[]):
     eid=str(r['eventId']);e=log['events'][eid];start=e['gameDate'];d=clock(start).astimezone(ZoneInfo('America/New_York')).date().isoformat();stats=dict(zip(log['labels'],r['stats']))
     if d>'2026-10-26' or str(e.get('team',{}).get('id'))!='124292' or e.get('gameResult') not in ['W','L','T','O','OTL']:continue
     mm,ss=stats['TOI/G'].split(':');mins=float(mm)+float(ss)/60;shots=int(stats['S'])
     if mins<=0:continue
     expected[eid]=(d,shots,mins,path.name,start)
 expected=sorted(expected.items(),key=lambda kv:(kv[1][0],kv[0]))[-20:];actual=[(r['event_id'],(r['date'],r['stat'],r['minutes'],r['source_capture'],r['start_utc'])) for r in player['prior_rows']];assert expected==actual;checks['NHL_prior_exact_raw_replays_ET_dates']+=len(expected)
forecast_path=p/'FORECAST_FREEZE_DATE_CORRECTED.json';forecast=read(forecast_path);model=read(ROOT/'build72/NHL_MODEL_FREEZE.json')
assert clock(pre['timestamp'])<clock(forecast['frozen_at_utc'])<clock(forecast['event_start'])
assert forecast['input_packet_sha256']==sha(p/'CURRENT_NHL_PACKET_DATE_CORRECTED.json')
assert forecast['model_sha256']==sha(ROOT/'build72/NHL_MODEL_FREEZE.json')
nhl=[]
assert len(forecast['cases'])==len(packet['selected_players'])==4
for case,player in zip(forecast['cases'],packet['selected_players']):
 assert case['player_id']==player['player']['provider_player_id'] and case['name']==player['player']['name'] and case['prior']==player['prior_rows']
 f=features(case['prior'],'2026-10-28');np.testing.assert_allclose(f,case['features'],atol=1e-12,rtol=1e-12);prob=probability(f,model);assert abs(prob-case['probability'])<1e-12
 assert f[6]==4 and case['target']==3
 for tier in case['tiers']:
  hits=sum(r['stat']>=tier['threshold'] for r in case['prior']);assert hits==tier['observed_hits'] and tier['sample']==20 and abs((hits+1)/22-tier['beta1_1_rate'])<1e-14
 checks['frozen_probability_replays']+=1;checks['NHL_prior_frequency_tier_replays']+=len(case['tiers'])
 nhl.append({'name':case['name'],'prior_n':case['prior_n'],'probability_shots3plus':case['probability'],'days_since_prior':f[6]})
sports['NHL']={'status':'PASS_RESEARCH_ONLY','date_semantics':'America/New_York schedule date, consistent with68 archive overlap records','raw_prior_replays':80,'frozen_at_utc':forecast['frozen_at_utc'],'event_start_utc':forecast['event_start'],'cases':nhl}
for path in [p/'CURRENT_NHL_PACKET_DATE_CORRECTED.json',p/'SELECTION_PREREGISTRATION.json',p/'CURRENT_NHL_PACKET.json',p/'DATE_SEMANTICS_INDEPENDENT_CHECK.json']:hashes[str(path.relative_to(ROOT))]=sha(path)
for path in [forecast_path,ROOT/'build72/NHL_MODEL_FREEZE.json',ROOT/'repo/family/prospective_player.py',Path(__file__).resolve()]:hashes[str(path.relative_to(ROOT))]=sha(path)
report={'status':'PASS_WITH_RESEARCH_SCOPE_LIMITATIONS','audited_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'independence':'Separate software audit execution, not named-human or independent governance signature','checks':dict(checks),'sports':sports,'artifact_sha256':hashes,'limitations':['Forecasts condition on positive playing time; participation and current lineup are UNKNOWN.','NBA prospective boxscore team verification is stricter than frozen retrospective provider-team labeling; transport remains unvalidated.','NHL ESPN stats provider differs from training NHL API;68 overlapping SEA shot/time rows match but not a full provider equivalence proof.','No authenticated cross-provider identity merge was performed; ESPN source IDs remain their own namespace.','No outcomes requested or accessed; no sportsbook analysis, model retraining or human gate release.'],'release':'RESEARCH_ONLY / FORTRESS HOLD / NO_WAGER'}
(P/'INDEPENDENT_PROSPECTIVE_AUDIT.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps({'status':report['status'],'checks':report['checks'],'sports':report['sports']},indent=2))
