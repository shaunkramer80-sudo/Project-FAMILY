"""Discovery admission, immutable records and outcome-blind forecast envelopes."""
import json,hashlib,itertools
from pathlib import Path
from ..availability_guard import digest,moment
REQUIRED=('id','hypothesis','mechanism','required_data','data_availability','supporting_evidence','contradicting_evidence','historical_sample_size','failure_conditions','out_of_sample_results','uncertainty','status')
TRACKS=['Pattern DNA','Human Factors','Doppelganger Games','Coaching Fingerprints','Pattern Failures','Historical Echoes','Invisible Chemistry','Alternate Outcomes','Contradiction Detection','Hidden Pattern Combinations']

def check_record(record):
 missing=[k for k in REQUIRED if k not in record]
 if missing:raise ValueError('Missing hypothesis fields: '+','.join(missing))
 if record['status'] not in ('PROPOSED','NEEDS_DATA','EXPLORATORY','CONTRADICTED','REJECTED_RETAINED','AWAITING_CONFIRMATION','INDEPENDENTLY_VALIDATED'):raise ValueError('Unknown research status')
 if record['historical_sample_size']<0:raise ValueError('Negative sample size')
 # No p threshold or market-agreement admission requirement.
 return record

class Registry:
 def __init__(self,root):self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
 def append(self,record):
  check_record(record);raw=json.dumps(record,sort_keys=True,allow_nan=False).encode();key=hashlib.sha256(raw).hexdigest();path=self.root/(key+'.json')
  if not path.exists():
   with path.open('xb') as f:f.write(raw)
  return {'record_hash':key,'path':str(path),'research_only':True}
 def history(self,hypothesis_id):return [json.loads(p.read_text()) for p in sorted(self.root.glob('*.json')) if json.loads(p.read_text())['id']==hypothesis_id]

def generate(available_fields):
 """Deterministic bounded template discovery, including missing-data questions."""
 specs=[('REGIME_DISPLACEMENT','Recent probabilities track a changed regime',['p_recent','p_long','history_n'],'Recent window may outperform stale long history','Sign disappears after conditioning on baseline probability'),('ROLE_CONFIRMATION','Role change confirms a probability-regime shift',['role_previous_mean','role_recent_mean','role_recent_sd','p_recent','p_long'],'Opportunity and production change together','Role change lacks temporal precedence or repeatability'),('AVAILABILITY_REDISTRIBUTION','New absences redistribute teammate opportunity',['availability_changes','team_id','role_snapshots'],'Vacated workload flows to identifiable replacements','Incomplete roster, no timed announcement or replacement mismatch'),('UPDATE_LAG','Freshness asymmetry explains model contradictions',['model_source_timestamps','p_recent','p_param'],'One model still reflects old information','Timestamp is download time rather than information publication'),('TEAM_SHARE_CHANGE','Team-relative opportunity shifts precede output shifts',['team_id','role_snapshots','complete_roster'],'Relative share may isolate redistribution','Incompatible workload units or incomplete teammates'),('UNCERTAINTY_EXPANSION','Expanding role uncertainty predicts forecast fragility',['role_previous_sd','role_recent_sd','p_param'],'Variance changes before mean changes','Sampling definitions change or nonpersistent noise'),('CROSS_SPORT_ROLE_DNA','Dimensionless role volatility transfers across sports',['sport','role_recent_mean','role_recent_sd'],'A common opportunity-instability mechanism','Leave-one-sport-out effect reverses'),('FRESHNESS_CLIFF','Forecast failure rises near stale information boundaries',['source_published_at','starts_at','forecast_error'],'Late news makes historical estimates stale','No effect after controlling for game/market and latency'),('DISAGREEMENT_X_VOLATILITY','Model disagreement matters differently under unstable roles',['p_long','p_param','role_recent_mean','role_recent_sd'],'Disagreement indicates regime uncertainty only with role instability','Interaction adds no later-date information'),('DEPENDENCY_CASCADE','Shared critical-player dependencies create common ticket failures',['dependency_map','availability_changes','joint_outcomes'],'Several legs fail under one roster shock','Dependency labels add no information beyond same-event exposure')]
 fields=set(available_fields);out=[]
 for hid,hyp,req,mechanism,failure in specs:
  missing=sorted(set(req)-fields)
  out.append(check_record({'id':hid,'hypothesis':hyp,'mechanism':mechanism,'required_data':req,'data_availability':{'available':sorted(set(req)&fields),'missing':missing},'supporting_evidence':[],'contradicting_evidence':[],'historical_sample_size':0,'failure_conditions':[failure],'out_of_sample_results':None,'uncertainty':['Unproven mechanism','No independent confirmation'],'status':'NEEDS_DATA' if missing else 'PROPOSED','owners':{'science':'NED','discovery':'DAN','adversary':'JONNY_BENTON','validator':'BILL'},'market_agreement_required':False,'generated_automatically':True}))
 # Finite pairwise interaction proposals; feature whitelist excludes outcomes.
 usable=sorted(fields&{'p_long','p_recent','p_param','history_n','role_recent_mean','role_recent_sd','q_record'})
 for a,b in itertools.combinations(usable,2):
  out.append(check_record({'id':'INTERACTION_'+a+'__'+b,'hypothesis':f'{a} modifies the effect of {b}','mechanism':'Predeclared interaction may expose hidden conditional behavior','required_data':[a,b],'data_availability':{'available':[a,b],'missing':[]},'supporting_evidence':[],'contradicting_evidence':[],'historical_sample_size':0,'failure_conditions':['No later-date incremental effect','Permutation control equally strong'],'out_of_sample_results':None,'uncertainty':['Automatically proposed; not automatically fitted or accepted'],'status':'PROPOSED','owners':{'science':'NED','discovery':'DAN','adversary':'JONNY_BENTON','validator':'BILL'},'generated_automatically':True,'market_agreement_required':False}))
 return out

def forecaster_packet(candidate,as_of,evidence_root=None):
 from ..availability_guard import _bytes
 import math
 allowed={'event_id','league','season','season_type','starts_at','participant','stat','line','side','period','settlement','pregame_features','feature_schema','source_refs','latest_source_published_at','feature_hash'}
 if set(candidate)-allowed:raise ValueError('Outcome-aware or undeclared fields cannot enter forecaster envelope')
 for key in ('event_id','starts_at','pregame_features','feature_schema','source_refs','latest_source_published_at'):
  if key not in candidate:raise ValueError('Missing forecaster input '+key)
 fields=candidate['pregame_features'];schema=candidate['feature_schema'];sources=candidate['source_refs']
 if not isinstance(fields,dict) or not fields or not isinstance(schema,dict) or set(schema)!=set(fields) or not isinstance(sources,dict):raise ValueError('Explicit scalar feature schema and sources required')
 times=[]
 for key,value in fields.items():
  if any(token in key.lower() for token in ('outcome','label','actual','postgame','final_','winner','target')) or type(value) not in (int,float) or not math.isfinite(value):raise ValueError('Only declared finite scalar pregame features')
  spec=schema[key]
  if not isinstance(spec,dict) or set(spec)!={'kind','source_id'} or spec['kind']!='numeric' or spec['source_id'] not in sources:raise ValueError('Per-feature source binding required')
 for source in sources.values():
  if not isinstance(source,dict) or set(source)!={'published_at','retrieved_at','raw_path','raw_sha256'}:raise ValueError('Exact source metadata required')
  if not moment(source['published_at'])<=moment(source['retrieved_at'])<=moment(as_of):raise ValueError('Future or unwitnessed source access')
  _bytes(evidence_root,source['raw_path'],source['raw_sha256']);times.append(moment(source['published_at']))
 if not times or moment(candidate['latest_source_published_at'])!=max(times) or moment(as_of)>=moment(candidate['starts_at']):raise ValueError('Non-pregame or mismatched source envelope')
 body={'compartment':'ORACLE_FORECAST_ONLY','as_of':as_of,'candidate':candidate};return {**body,'seal':digest(body),'outcome_compartment_read':False,'source_authenticity_limit':'Hash and custody verified; supplied publication metadata is not independent publisher authentication'}
