from pathlib import Path
import json,sqlite3,datetime as dt,hashlib,math,statistics,sys
import numpy as np
P=Path(__file__).parent;ROOT=P.parent.parent
pre=json.loads((P/'PREREGISTRATION.json').read_text());freeze=json.loads((ROOT/'build72/NBA_MODEL_FREEZE.json').read_text());cutoff='2026-10-26'
c=sqlite3.connect((ROOT/'injury/FAMILY_INJURY_REPLACEMENT_REPOSITORY_01/injury_replacements.sqlite').resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
inj=json.loads((P/'raw/injuries.json').read_text());issues=[];cases=[]
for a in pre['selected']:
 pid=a['id'];tid=a['team_id'];obs={}
 old=c.execute('''SELECT g.*, b.team_id AS confirmed_team_id,b.stats_json AS box_stats,b.capture_key AS box_capture FROM game_observations g JOIN boxscore_observations b ON g.player_id=b.player_id AND g.event_id=b.event_id WHERE g.league='NBA' AND g.player_id=? AND b.team_id=? AND b.did_not_play=0''',(pid,tid)).fetchall()
 for r in old:
  s=json.loads(r['stats_json']);bs=json.loads(r['box_stats'])
  try: stat=float(s['PTS']);mins=float(s['MIN']);boxstat=float(bs['PTS']);boxmins=float(bs['MIN'])
  except (KeyError,ValueError,TypeError):continue
  if not(0<mins and stat>=0 and math.isfinite(mins) and math.isfinite(stat)):continue
  if stat!=boxstat or mins!=boxmins: issues.append({'player':pid,'event':r['event_id'],'reason':'LOG_BOXSCORE_STAT_MISMATCH','log':[stat,mins],'box':[boxstat,boxmins]});continue
  date=r['event_date'][:10]
  if date>cutoff:continue
  obs[r['event_id']]={'event_id':r['event_id'],'date':date,'stat':stat,'minutes':mins,'team_id':tid,'source':'BULK06v5','source_capture':r['capture_key'],'boxscore_capture':r['box_capture'],'team_verification':'EXACT_PLAYER_EVENT_BOXSCORE_TEAM_ID'}
 log=json.loads((P/'raw'/f'log_{pid}_2027.json').read_text());labels=log['labels']
 for season in log['seasonTypes']:
  if 'regular season' not in season.get('displayName','').lower():continue
  for cat in season['categories']:
   if cat.get('type')!='event':continue
   for row in cat.get('events',[]):
    eid=str(row['eventId']);e=log['events'][eid];date=e['gameDate'][:10]
    if date>cutoff:continue
    sp=P/'raw'/f'summary_{eid}.json'
    if not sp.exists():issues.append({'player':pid,'event':eid,'reason':'CURRENT_SUMMARY_MISSING'});continue
    sj=json.loads(sp.read_text());header=sj['header']
    if header.get('season',{}).get('type')!=2 or not header['competitions'][0]['status']['type']['completed']:issues.append({'player':pid,'event':eid,'reason':'NOT_FINAL_REGULAR'});continue
    found=[]
    for team in sj['boxscore']['players']:
     for sec in team['statistics']:
      for ar in sec.get('athletes',[]):
       if str(ar.get('athlete',{}).get('id'))==pid:found.append((str(team['team']['id']),sec['labels'],ar))
    if len(found)!=1 or found[0][0]!=tid:issues.append({'player':pid,'event':eid,'reason':'BOXSCORE_TEAM_NOT_CURRENT'});continue
    _,bl,ar=found[0]
    if ar.get('didNotPlay'):continue
    bs=dict(zip(bl,ar.get('stats',[])));s=dict(zip(labels,row['stats']))
    try:stat=float(s['PTS']);mins=float(s['MIN']);boxstat=float(bs['PTS']);boxmins=float(bs['MIN'])
    except (KeyError,ValueError,TypeError):continue
    if stat!=boxstat or mins!=boxmins:issues.append({'player':pid,'event':eid,'reason':'CURRENT_LOG_BOXSCORE_MISMATCH'});continue
    if mins<=0 or stat<0:continue
    obs[eid]={'event_id':eid,'date':date,'stat':stat,'minutes':mins,'team_id':tid,'source':'LIVE_ESPN_CAPTURE','source_capture':f'log_{pid}_2027.json','boxscore_capture':sp.name,'team_verification':'EXACT_PLAYER_EVENT_BOXSCORE_TEAM_ID'}
 prior=sorted(obs.values(),key=lambda r:(r['date'],r['event_id']))[-20:]
 irows=[]
 for team in inj['injuries']:
  for ir in team['injuries']:
   athlete=ir.get('athlete',{});ids=[str(athlete.get('id',''))]
   ids +=[x.get('href','').split('/id/')[-1].split('/')[0] for x in athlete.get('links',[]) if '/id/' in x.get('href','')]
   if pid in ids:irows.append({'status':ir.get('status'),'date':ir.get('date'),'short_comment':ir.get('shortComment'),'details':ir.get('details')})
 case={**a,'event_id':pre['event_id'],'event_start':pre['event_start'],'opponent':'MIA' if tid=='1' else 'ATL','team':'ATL' if tid=='1' else 'MIA','prior':prior,'prior_n':len(prior),'injury_records':irows,'availability':'UNKNOWN_NOT_CONFIRMED' if not irows else 'SEE_PROVIDER_REPORT_NOT_FINAL_CLEARANCE','confirmed_role':'UNKNOWN','status':'ABSTAIN','probability_20plus':None,'conditional_on':'Recorded positive playing minutes; does not predict participation, minutes or final clearance'}
 if len(prior)>=10:
  stats=np.array([r['stat'] for r in prior]);mins=np.array([r['minutes'] for r in prior]);rate=float(stats.sum()/mins.sum())
  features=[float(stats.mean()),float(stats.std()),float(stats[-5:].mean()),float(mins.mean()),float(mins[-5:].mean()),rate,min(30,(dt.date(2026,10,28)-dt.date.fromisoformat(prior[-1]['date'])).days),len(prior)]
  z=sum(((x-m)/scale)*coef for x,m,scale,coef in zip(features,freeze['scaler_mean'],freeze['scaler_scale'],freeze['logistic_coefficients'][0]))+freeze['logistic_intercept'][0]
  prob=1/(1+math.exp(-z));case.update(features=features,probability_20plus=prob,status='FROZEN_CONDITIONAL_RESEARCH',baseline_prior20_mean=float(stats.mean()),historical_tier_rates={str(t):{'observed_hits':int((stats>=t).sum()),'n':len(prior),'beta1_1_frequency':float(((stats>=t).sum()+1)/(len(prior)+2))} for t in [10,15,20]})
 else:case['abstention_reason']='FEWER_THAN10_VERIFIED_SAME_TEAM_PRIORS'
 cases.append(case)
now=dt.datetime.now(dt.timezone.utc);start=dt.datetime.fromisoformat(pre['event_start'].replace('Z','+00:00'));assert now<start
out={'schema_version':1,'frozen_at_utc':now.isoformat(),'event_id':pre['event_id'],'event_start':pre['event_start'],'freeze_before_event':True,'model_freeze_sha256':hashlib.sha256((ROOT/'build72/NBA_MODEL_FREEZE.json').read_bytes()).hexdigest(),'preregistration_sha256':hashlib.sha256((P/'PREREGISTRATION.json').read_bytes()).hexdigest(),'case_count':len(cases),'forecast_count':sum(x['probability_20plus'] is not None for x in cases),'cases':cases,'issues':issues,'release':'RESEARCH_ONLY / FORTRESS HOLD / NO_WAGER','limitations':['Independent future-game conditional predictions, not validated future probabilities or participation forecasts','Historical team identity repaired by exact boxscore team; this stricter input differs from historical training team label method','Season break/role changes can invalidate transport; opponent strength and injury effects are not model features','Provider injury absence never means medical clearance; confirmed roles unknown','10+/15+ tiers are separately labeled prior-frequency baselines, NOT frozen logistic probabilities or sportsbook lines','No sportsbooks consulted or funds risked']}
(P/'FORECAST_FREEZE.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n');print(json.dumps({'frozen_at':out['frozen_at_utc'],'cases':[{k:r.get(k) for k in ['name','prior_n','probability_20plus','status','injury_records']} for r in cases],'issues':issues},indent=2))
