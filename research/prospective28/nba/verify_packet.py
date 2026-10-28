from pathlib import Path
import json,hashlib,datetime as dt,sys,math
import numpy as np
P=Path(__file__).parent;ROOT=P.parent.parent;sys.path.insert(0,str(ROOT/'repo'))
from family.player_pipeline import make_features
j=json.loads((P/'FORECAST_FREEZE.json').read_text());f=json.loads((ROOT/'build72/NBA_MODEL_FREEZE.json').read_text());now=dt.datetime.fromisoformat(j['frozen_at_utc']);errors=[];checks=0
for rp in (P/'raw').glob('*.receipt.json'):
 r=json.loads(rp.read_text());local=P/'raw'/r.get('local_file',rp.name.replace('.receipt',''))
 if r['status']==200:
  checks+=1
  if not local.exists() or hashlib.sha256(local.read_bytes()).hexdigest()!=r['sha256']:errors.append('SOURCE_HASH:'+local.name)
  if dt.datetime.fromisoformat(r['completed_at'])>now:errors.append('CAPTURE_AFTER_FREEZE:'+local.name)
for c in j['cases']:
 for r in c['prior']:
  checks+=1
  if r['team_id']!=c['team_id'] or r['date']>'2026-10-26':errors.append('HISTORY:'+c['name'])
 if c['probability_20plus'] is None:continue
 rows=[dict(league='NBA',player_id=c['id'],team=c['team_id'],event_id=r['event_id'],date=r['date'],stat=r['stat'],minutes=r['minutes'],threshold=20,source_capture=r['source_capture']) for r in c['prior']]
 target=dict(league='NBA',player_id=c['id'],team=c['team_id'],event_id='SYNTHETIC_TEST_TARGET_ONLY',date='2026-10-28',stat=0.,minutes=1.,threshold=20,source_capture='NO_REAL_TARGET_OUTCOME')
 out=next(x for x in make_features(rows+[target])[0] if x['event_id']==target['event_id']);checks+=1
 if not np.allclose(out['features'],c['features'],rtol=0,atol=1e-12):errors.append('FEATURE_MATH:'+c['name'])
 x=np.array(c['features']);z=((x-np.array(f['scaler_mean']))/np.array(f['scaler_scale']))@np.array(f['logistic_coefficients'][0])+f['logistic_intercept'][0];p=float(1/(1+np.exp(-z)));checks+=1
 if abs(p-c['probability_20plus'])>1e-12:errors.append('LOGISTIC_MATH:'+c['name'])
checks+=1
if not now<dt.datetime.fromisoformat(j['event_start'].replace('Z','+00:00')):errors.append('NOT_PROSPECTIVE')
q={'scope':'Creator software checks, not independent audit or human release','checks':checks,'errors':errors,'status':'PASS' if not errors else 'FAIL','future_outcomes_read':False,'source_database_modified':False}
(P/'CREATOR_CHECKS.json').write_text(json.dumps(q,indent=2)+'\n');print(json.dumps(q))
files=[p for p in P.rglob('*') if p.is_file() and p.name!='PACKET_MANIFEST.json'];m={str(p.relative_to(P)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files};(P/'PACKET_MANIFEST.json').write_text(json.dumps(m,indent=2)+'\n')
