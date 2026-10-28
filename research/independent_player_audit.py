import collections,datetime as dt,hashlib,json,math,sqlite3
from pathlib import Path
import numpy as np
from scipy.special import expit
from scipy.stats import poisson

ROOT=Path(__file__).resolve().parent
DB=ROOT.parent/'injury/FAMILY_INJURY_REPLACEMENT_REPOSITORY_01/injury_replacements.sqlite'
C=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True);C.row_factory=sqlite3.Row
source={(r['league'],r['player_id'],r['event_id']):dict(r) for r in C.execute('select * from game_observations')}
nba_events={r[0] for r in C.execute('select distinct event_id from boxscore_observations')}
eligible={}; rejected=[]
for key,r in source.items():
 s=json.loads(r['stats_json']); date=r['event_date'][:10]
 if r['league']=='NBA':
  if r['event_id'] not in nba_events: rejected.append(key);continue
  stat=float(s['PTS']);minutes=float(s['MIN'])
 else:
  if r['event_id'][4:6]!='02' or 'shots' not in s: rejected.append(key);continue
  stat=float(s['shots']);m,sec=s['toi'].split(':');minutes=float(m)+float(sec)/60
 if not r['historical_team'] or minutes<=0 or not math.isfinite(minutes) or not math.isfinite(stat) or stat<0 or not stat.is_integer():rejected.append(key);continue
 eligible[key]=dict(r,stat=stat,minutes=minutes,date=date)
cases=[json.loads(l) for l in (ROOT/'PLAYER_CASES.jsonl').open()]
results=json.loads((ROOT/'PLAYER_PIPELINE_RESULTS.json').read_text())
checks=collections.Counter();errors=[];h=collections.defaultdict(list);expected={}
for key,r in sorted(eligible.items(),key=lambda kv:(kv[1]['date'],kv[0])):
 group=(r['league'],r['player_id'],r['historical_team']); cutoff=dt.date.fromisoformat(r['date'])-dt.timedelta(days=2)
 prior=[p for p in h[group] if dt.date.fromisoformat(p['date'])<=cutoff][-20:]
 if len(prior)>=10:expected[key]=prior
 h[group].append(r)
assert set(expected)=={(r['league'],r['player_id'],r['event_id']) for r in cases}
for r in cases:
 key=r['league'],r['player_id'],r['event_id']; original=eligible[key]; prior=expected[key]
 threshold=20 if r['league']=='NBA' else 3
 assert r['stat']==original['stat'] and r['minutes']==original['minutes'] and r['outcome']==int(original['stat']>=threshold)
 assert [(p['event_id'],p['date'],p['source_capture']) for p in r['prior_refs']]==[(p['event_id'],p['date'],p['capture_key']) for p in prior]
 stats=np.array([p['stat'] for p in prior]); mins=np.array([p['minutes'] for p in prior]);rate=stats.sum()/mins.sum()
 f=[stats.mean(),stats.std(),stats[-5:].mean(),mins.mean(),mins[-5:].mean(),rate,min(30,(dt.date.fromisoformat(r['date'])-dt.date.fromisoformat(prior[-1]['date'])).days),len(prior)]
 np.testing.assert_allclose(f,r['features'],rtol=1e-12,atol=1e-12)
 assert abs(r['frequency']-(sum(p['stat']>=threshold for p in prior)+1)/(len(prior)+2))<1e-14
 assert abs(r['opportunity_poisson']-poisson.sf(threshold-1,mins[-5:].mean()*rate))<1e-14
 checks['case_source_and_prior_feature_replays']+=1;checks['prior_source_links']+=len(prior)

def metric(y,p):
 y=np.array(y);p=np.array(p);q=np.clip(p,1e-15,1-1e-15);bins=[]
 for i in range(10):
  idx=(p>=i/10)&(p<(i+1)/10) if i<9 else (p>=.9)&(p<=1)
  if idx.any():bins.append(dict(lower=i/10,upper=(i+1)/10,n=int(idx.sum()),mean_probability=float(p[idx].mean()),observed_rate=float(y[idx].mean())))
 conf=np.maximum(p,1-p)>=.9
 return dict(n=len(y),brier=float(((p-y)**2).mean()),logloss=float((-y*np.log(q)-(1-y)*np.log(1-q)).mean()),accuracy=float(((p>=.5)==y).mean()),observed_positive_rate=float(y.mean()),calibration_bins=bins,ece=sum(b['n']*abs(b['mean_probability']-b['observed_rate']) for b in bins)/len(y),confidence90_n=int(conf.sum()),confidence90_coverage=float(conf.mean()),confidence90_accuracy=float(((p[conf]>=.5)==y[conf]).mean()) if conf.any() else None)

def assert_close(a,b):
 if isinstance(a,dict):
  assert set(a)==set(b)
  for k in a:assert_close(a[k],b[k])
 elif isinstance(a,list):
  assert len(a)==len(b)
  for x,y in zip(a,b):assert_close(x,y)
 elif isinstance(a,(float,int)) and not isinstance(a,bool):assert abs(a-b)<1e-12,(a,b)
 else:assert a==b,(a,b)

audited={}
for sport in ('NBA','NHL'):
 rows=[r for r in cases if r['league']==sport]; dates=sorted({r['date'] for r in eligible.values() if r['league']==sport}); a=int(.6*len(dates));b=int(.8*len(dates));parts={d:'train' if i<a else 'validation' if i<b else 'test' for i,d in enumerate(dates)}
 freeze=json.loads((ROOT/(sport+'_MODEL_FREEZE.json')).read_text());coef=np.array(freeze['logistic_coefficients'])[0];intercept=freeze['logistic_intercept'][0];mean=np.array(freeze['scaler_mean']);scale=np.array(freeze['scaler_scale']);imp=np.array(freeze['imputer_statistics'])
 for r in rows:
  assert r['split']==parts[r['date']]
  f=np.array(r['features']);f=np.where(np.isnan(f),imp,f);pred=expit(np.dot((f-mean)/scale,coef)+intercept)
  assert abs(pred-r['logistic'])<1e-12
  checks['independent_logistic_replays']+=1
 validation={};test_metrics={}
 for part in ('train','validation','test'):
  p=[r for r in rows if r['split']==part];denom=sum(parts[r['date']]==part for r in eligible.values() if r['league']==sport)
  assert denom==results['sports'][sport]['splits'][part]['source_eligible_appearances'];assert abs(len(p)/denom-results['sports'][sport]['splits'][part]['coverage'])<1e-14
  for model in ('frequency','opportunity_poisson','logistic'):
   m=metric([r['outcome'] for r in p],[r[model] for r in p]);assert_close(m,results['sports'][sport]['splits'][part]['models'][model]);checks['metric_panels']+=1
   if part=='validation':validation[model]=m['brier']
   if part=='test':test_metrics[model]=m
 winner=min(('frequency','opportunity_poisson','logistic'),key=lambda m:validation[m]);assert winner==freeze['selected_model']==results['sports'][sport]['selected_model']
 test=[r for r in rows if r['split']=='test'];clusters=collections.defaultdict(list)
 for r in test:clusters[r['date']].append(r)
 sums=[]
 for day,rs in sorted(clusters.items()):
  y=np.array([r['outcome'] for r in rs]);p=np.array([r[winner] for r in rs]);base=np.array([r['frequency'] for r in rs]);sums.append([len(rs),float(((p>=.5)==y).sum()),float(((base-y)**2-(p-y)**2).sum())])
 sums=np.array(sums);rng=np.random.default_rng(720028);draws=[]
 for i in range(1000):
  counts=rng.integers(0,len(sums),size=len(sums));v=sums[counts].sum(axis=0);draws.append([v[1]/v[0],v[2]/v[0]])
 qs=np.quantile(draws,[.025,.975],axis=0)
 audited[sport]={'selected_model':winner,'validation_brier':validation,'test_metrics':test_metrics,'date_cluster_bootstrap':{'seed':720028,'draws':1000,'test_dates':len(sums),'accuracy_95_percentile_interval':qs[:,0].tolist(),'frequency_minus_selected_brier_95_percentile_interval':qs[:,1].tolist(),'interpretation':'Empirical paired date-block bootstrap; dependent within dates preserved. Not calibrated future certainty, not an ORACLE scenario simulation. Player serial dependence across dates remains a limitation.'}}
assert results['source_sha256']==hashlib.sha256(DB.read_bytes()).hexdigest()
report={'status':'PASS_WITH_SCOPE_LIMITATIONS','independent_execution':'Separate software audit agent; no human governance approval','audited_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'checks':dict(checks),'cohort_counts':{'source':len(source),'eligible':len(eligible),'modeled':len(cases),'source_excluded':len(rejected),'history_abstentions':len(eligible)-len(cases)},'sports':audited,'limitations':['Retrospectively captured data: no authenticated historical publication clocks.','Eligibility conditions on observed target-game positive minutes and captured played appearances; this is not participation forecasting.','NBA historical_team comes from saved provider log; trade/identity team correctness not independently authenticated.','Prior outcomes roll into later test predictions with frozen parameters: walk-forward rolling feature evaluation, not a single origin fixed-information forecast.','Model freeze artifact precedes test metric calculation, but logistic probabilities were computed for all feature rows beforehand without labels; cannot claim cryptographic blind test sealing.','Performance cannot establish wager value without prices or full prospective coverage.','Date bootstrap does not preserve serial within-player dependence across dates.'],'release':'FORTRESS HOLD / NO HUMAN SIGNOFF'}
(ROOT/'INDEPENDENT_RESULT_AUDIT.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
print(json.dumps({'status':report['status'],'checks':report['checks'],'cohort_counts':report['cohort_counts'],'uncertainty':{k:v['date_cluster_bootstrap'] for k,v in audited.items()}},indent=2))
