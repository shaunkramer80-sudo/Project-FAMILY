"""CB4 THE FORGE: transactional research jobs, immutable evidence and evolution ledger.
Execution is local software; role labels are not independent people or approvals.
"""
from pathlib import Path
from datetime import datetime,timezone
import sqlite3,json,hashlib,time,uuid
from .availability_guard import digest,moment,_bytes
from .breakthrough.intelligence import identity,json_native
from .exact_market_replay import write_once,read_seal

ACTIONS={'LEARNING_LAB_PREDICT','LEARNING_LAB_EXPERIMENT','CANONICAL_CYCLE_REGISTER','CANONICAL_CYCLE_APPEND','CANONICAL_CYCLE_STATUS','CANONICAL_FORECAST_ENVELOPE','EVIDENCE_BRIDGE_FINAL','EVIDENCE_BRIDGE_STAT','EVIDENCE_BRIDGE_CONTEXT','BRIDGE_JOINT_REVIEW','PROVING_GROUND_DAY','GUARDIAN_RUN','GUARDIAN_ROUTE','GUARDIAN_DELIVER','DISCOVER','SCORE_EXPERIMENT','ORIGINAL_GENERATE','MARKET_COLLIDE','ORIGINAL_GRADE','JOINT_EXPORT','BANKROLL_SIMULATE','BANKROLL_COMPARE','DIAGNOSE','CONTRADICTIONS','COUNTERFACTUAL','FAILURE_REVIEW','VALIDATION_REPORT','BATTLE_REGISTER','BATTLE_PUBLISH','BATTLE_PACKET','BATTLE_SEAL','BATTLE_REVEAL','BATTLE_ADJUDICATE','BATTLE_PRISM_HANDOFF'}

ACTIONS.update({'PILOT_RUN','PILOT_INTAKE','PILOT_REPORT','PILOT_RESEARCH','REVENUE_APPEND','REVENUE_DASHBOARD','REVENUE_IMPACT','FAMILY_SESSION_START','FAMILY_HANDOFF_CREATE','FAMILY_HANDOFF_LOAD',
                'DEPENDENCY_REGISTER','DEPENDENCY_REVISE','DEPENDENCY_AVAILABILITY_REVISE','EVENT_AVAILABILITY_INTAKE','INSIDE_OUT_REGISTER','INSIDE_OUT_BRANCH','INSIDE_OUT_VIEW','INSIDE_OUT_CONVERGE','INSIDE_OUT_RETURN','INSIDE_OUT_VOTE','INSIDE_OUT_TALLY'})

def now():return datetime.now(timezone.utc).isoformat()

class Forge:
 def __init__(self,root):
  self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);(self.root/'artifacts').mkdir(exist_ok=True)
  from .operator_bootstrap import load_profile
  self.operator_profile=load_profile();self.operator_profile_hash=digest(self.operator_profile)
  with self.db() as c:
   c.executescript('''CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,action TEXT NOT NULL,payload TEXT NOT NULL,payload_hash TEXT NOT NULL,status TEXT NOT NULL,attempt INTEGER NOT NULL DEFAULT0,created TEXT NOT NULL,claim TEXT,output TEXT,error TEXT);CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,job_id TEXT,kind TEXT,at TEXT,body TEXT);CREATE TABLE IF NOT EXISTS claims(job_id TEXT,attempt INTEGER,token TEXT UNIQUE,started TEXT,finished TEXT,PRIMARY KEY(job_id,attempt));'''.replace('DEFAULT0','DEFAULT 0'))
   c.execute('CREATE TABLE IF NOT EXISTS operator_profiles(sha256 TEXT PRIMARY KEY,body TEXT NOT NULL,loaded_at TEXT NOT NULL)')
   c.execute('INSERT OR IGNORE INTO operator_profiles VALUES(?,?,?)',(self.operator_profile_hash,json.dumps(self.operator_profile,sort_keys=True,allow_nan=False),now()))
 def db(self):
  c=sqlite3.connect(self.root/'forge.sqlite3',timeout=30);c.row_factory=sqlite3.Row;return c
 def event(self,c,job,kind,body):c.execute('INSERT INTO events(job_id,kind,at,body) VALUES(?,?,?,?)',(job,kind,now(),json.dumps(body,sort_keys=True,allow_nan=False)))
 def enqueue(self,job_id,action,payload):
  identity(job_id)
  if action not in ACTIONS or not json_native(payload) or not isinstance(payload,dict):raise ValueError('Typed finite research action/payload required')
  if action=='SCORE_EXPERIMENT' and any(r.get('protected') is not False for r in payload.get('rows',[])):raise ValueError('Protected or undeclared historical row')
  h=digest({'action':action,'payload':payload})
  with self.db() as c:
   old=c.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
   if old:
    if old['payload_hash']!=h:raise ValueError('Immutable job identity cannot be reused with different inputs')
    return dict(old)
   c.execute('INSERT INTO jobs(id,action,payload,payload_hash,status,created) VALUES(?,?,?,?,?,?)',(job_id,action,json.dumps(payload,sort_keys=True,allow_nan=False),h,'QUEUED',now()));self.event(c,job_id,'ENQUEUED',{'action':action,'payload_hash':h,'operational_release':False})
   self.event(c,job_id,'OPERATOR_PROFILE_BOUND',{'sha256':self.operator_profile_hash,'version':self.operator_profile['version'],'scope':'LOCAL_JOB_CONTEXT_NOT_REMOTE_CHAT_DELIVERY'})
  return self.get(job_id)
 def get(self,job_id):
  identity(job_id)
  with self.db() as c:r=c.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
  if r is None:raise ValueError('Unknown research job')
  return dict(r)
 def claim(self):
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE');r=c.execute("SELECT * FROM jobs WHERE status='QUEUED' ORDER BY created,id LIMIT1".replace('LIMIT1','LIMIT 1')).fetchone()
   if r is None:return None
   token=uuid.uuid4().hex;attempt=r['attempt']+1;c.execute("UPDATE jobs SET status='RUNNING',attempt=?,claim=? WHERE id=?",(attempt,token,r['id']));c.execute('INSERT INTO claims(job_id,attempt,token,started) VALUES(?,?,?,?)',(r['id'],attempt,token,now()));self.event(c,r['id'],'CLAIMED',{'attempt':attempt,'token':token})
  return self.get(r['id'])
 def recover(self,job_id,*,reason,abandoned_claim):
  """Explicit recovery only. No automatic timeout duplicates a live worker."""
  if not isinstance(reason,str) or not reason.strip():raise ValueError('Recovery reason required')
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
   if r is None or r['status'] not in {'FAILED','RUNNING'} or r['claim']!=abandoned_claim:raise ValueError('Exact failed/abandoned claim required')
   c.execute("UPDATE jobs SET status='QUEUED',claim=NULL WHERE id=?",(job_id,));self.event(c,job_id,'EXPLICIT_RECOVERY',{'prior_attempt':r['attempt'],'reason':reason,'duplicate_execution_risk':'Caller must establish worker stopped'})
  return self.get(job_id)
 def execute(self,action,p):
  if action=='PILOT_RUN':
   from .pilot_runner import run_pilot
   return run_pilot(**p)
  if action=='PILOT_INTAKE':
   from .pilot_intake import run_intake
   return run_intake(**p)
  if action=='PILOT_REPORT':
   from .pilot_intake import render_report
   return render_report(**p)
  if action=='PILOT_RESEARCH':
   from .pilot_research import build_research
   return build_research(p['evidence_root'],**p['data'])
  if action.startswith('REVENUE_'):
   from .revenue import RevenueEngine
   engine=RevenueEngine(self.root/'revenue',p['evidence_root'])
   return {'REVENUE_APPEND':engine.append,'REVENUE_DASHBOARD':engine.dashboard,'REVENUE_IMPACT':engine.impact}[action](**p['data'])
  if action in {'FAMILY_SESSION_START','FAMILY_HANDOFF_CREATE','FAMILY_HANDOFF_LOAD'}:
   from .operator_bootstrap import OperatorSessions
   session=OperatorSessions(self.root/'operator_sessions')
   return {'FAMILY_SESSION_START':session.start,'FAMILY_HANDOFF_CREATE':session.handoff,'FAMILY_HANDOFF_LOAD':session.receive}[action](**p)
  if action in {'DEPENDENCY_REGISTER','DEPENDENCY_REVISE'}:
   from .dependency_scenarios import DependencyScenarios
   scenarios=DependencyScenarios(self.root/'dependency_scenarios',p['evidence_root'])
   return (scenarios.register if action=='DEPENDENCY_REGISTER' else scenarios.revise)(**p['data'])
  if action.startswith('INSIDE_OUT_'):
   from .inside_out import InsideOut
   cycle=InsideOut(self.root/'inside_out',p['evidence_root'])
   method={'INSIDE_OUT_REGISTER':cycle.register,'INSIDE_OUT_BRANCH':cycle.seal_branch,'INSIDE_OUT_VIEW':cycle.view,'INSIDE_OUT_CONVERGE':cycle.converge,'INSIDE_OUT_RETURN':cycle.return_to_knowledge,'INSIDE_OUT_VOTE':cycle.vote,'INSIDE_OUT_TALLY':cycle.tally}[action]
   return method(**p['data'])
  if action=='EVENT_AVAILABILITY_INTAKE':
   from .dependency_scenarios import DependencyScenarios
   from .event_availability import ingest_summary_review
   return ingest_summary_review(DependencyScenarios(self.root/'dependency_scenarios',p['evidence_root']),**p['data'])
  if action=='DEPENDENCY_AVAILABILITY_REVISE':
   from .dependency_scenarios import DependencyScenarios
   from .availability_scenarios import revise_availability
   return revise_availability(DependencyScenarios(self.root/'dependency_scenarios',p['evidence_root']),**p['data'])
  if action=='LEARNING_LAB_PREDICT':
   from .learning_lab import predict
   return predict(**p)
  if action=='LEARNING_LAB_EXPERIMENT':
   from .learning_lab import experiment
   return experiment(**p,seal_path=self.root/'learning_lab_seals'/(digest(p)+'.json'))
  if action.startswith('CANONICAL_'):
   from .canonical_bridge import CanonicalAdapters
   from .evidence_bridge import CycleJournal
   adapters=CanonicalAdapters(p['workspace_root'],p['layers'])
   journal=CycleJournal(adapters.resolve(p['journal_root']),p['layers'],adapters=adapters)
   if action=='CANONICAL_FORECAST_ENVELOPE':return adapters.forecast_envelope(**p['data'])
   if action=='CANONICAL_CYCLE_REGISTER':return journal.register(**p['data'])
   if action=='CANONICAL_CYCLE_APPEND':return journal.append(**p['data'])
   if action=='CANONICAL_CYCLE_STATUS':return journal.status(**p['data'])
  if action in {"EVIDENCE_BRIDGE_FINAL","EVIDENCE_BRIDGE_STAT","EVIDENCE_BRIDGE_CONTEXT"}:
   from .evidence_bridge import EvidenceBridge
   bridge=EvidenceBridge(p["bridge_root"])
   return {"EVIDENCE_BRIDGE_FINAL":bridge.final_score,"EVIDENCE_BRIDGE_STAT":bridge.player_stat,"EVIDENCE_BRIDGE_CONTEXT":bridge.context}[action](**p["data"])
  if action=="BRIDGE_JOINT_REVIEW":
   from .bridge_joint import joint_review
   return joint_review(**p)
  if action=="PROVING_GROUND_DAY":
   from .proving_ground import ProvingGround
   return ProvingGround(self.root/"proving_ground",p["evidence_root"]).run(p["run_id"],p["request"])
  if action in {"GUARDIAN_RUN","GUARDIAN_ROUTE","GUARDIAN_DELIVER"}:
   from .guardian_airwing import AirWing
   wing=AirWing(self.root/"guardian_airwing",p["evidence_root"])
   result={"GUARDIAN_RUN":wing.run,"GUARDIAN_ROUTE":wing.route,"GUARDIAN_DELIVER":wing.deliver}[action](**p["data"])
   if action=="GUARDIAN_RUN" and p.get("route_handoffs") is True:
    from .guardian_airwing import ROUTES
    from datetime import timedelta
    cutoff=p["data"]["as_of"];expires=(moment(cutoff)+timedelta(minutes=15)).isoformat()
    result={**result,"handoffs":[wing.route(p["data"]["run_id"],recipient,cutoff,expires) for recipient in sorted(ROUTES[result["service"]])]}
   return result
  if action.startswith('BATTLE_'):
   from .forge_battle import BlindBattle
   b=BlindBattle(p['root'],p['evidence_root']);fn={'BATTLE_REGISTER':b.register,'BATTLE_PUBLISH':b.publish,'BATTLE_PACKET':b.packet,'BATTLE_SEAL':b.seal,'BATTLE_REVEAL':b.reveal,'BATTLE_ADJUDICATE':b.adjudicate,'BATTLE_PRISM_HANDOFF':b.prism_handoff}[action];return fn(**p['data'])
  if action=='DISCOVER':
   from .breakthrough.discovery import generate,Registry
   records=generate(p.get('available_fields',[]))+p.get('original_hypotheses',[]);reg=Registry(self.root/'hypotheses');return {'records':records,'receipts':[reg.append(x) for x in records],'generated_questions_not_validated_patterns':True}
  if action=='SCORE_EXPERIMENT':
   from .forge_experiments import score_experiment
   return score_experiment(**p,seal_path=self.root/'research_seals'/(digest(p)+'.json'))
  if action in {'ORIGINAL_GENERATE','MARKET_COLLIDE','ORIGINAL_GRADE','JOINT_EXPORT'}:
   from .original_lines import OriginalLineEngine
   e=OriginalLineEngine(p['root'],p['evidence_root']);data=p['data'];fn={'ORIGINAL_GENERATE':e.generate,'MARKET_COLLIDE':e.collide,'ORIGINAL_GRADE':e.grade,'JOINT_EXPORT':e.export_joint}[action]
   handoff=None
   if action=='MARKET_COLLIDE':
    if not p.get('battle_handoff_path'):raise ValueError('PRISM requires adjudicated battle handoff')
    handoff=read_seal(p['battle_handoff_path']);hb=handoff['body'];ad=read_seal(hb['adjudication_path'])
    if ad['sha256']!=hb['adjudication_hash'] or hb['destination']!='PRISM' or not hb['ready_for_market_research'] or hb['forecast_bindings']!=ad['body']['forecast_bindings']:raise ValueError('Invalid adjudicated battle handoff')
    from .forge_battle import BlindBattle
    BlindBattle(hb['battle_root'],p['evidence_root']).reveal(hb['case_id'])
    actual_bindings=[read_seal(Path(hb['battle_root'])/hb['case_id']/(side+'.seal.json'))['body'] for side in ['VERNON','JONNY']]
    if hb['forecast_bindings']!=actual_bindings or ad['body']['case_id']!=hb['case_id']:raise ValueError('Handoff differs from actual sealed battle participants')
    if moment(hb['sealed_at'])<moment(ad['body']['adjudicated_at']) or moment(ad['body']['adjudicated_at'])<max(moment(x['sealed_at']) for x in actual_bindings):raise ValueError('Battle adjudication chronology invalid')
    if not any(x['prediction_id']==data['prediction_id'] and Path(x['original_root']).resolve()==Path(p['root']).resolve() for x in hb['forecast_bindings']):raise ValueError('Raw side forecast is outside battle result')
    if any(moment(q['source']['retrieved_at'])<moment(hb['sealed_at']) for q in data['quotes']):raise ValueError('PRISM quote retrieval must follow adjudicated battle result')
   target=None
   if action=='ORIGINAL_GENERATE':target=Path(p['root'])/(data['request']['id']+'.original.json')
   if action=='ORIGINAL_GRADE':target=Path(p['root'])/(data['prediction_id']+'.grade.json')
   if action=='MARKET_COLLIDE':target=Path(p['root'])/(data['prediction_id']+'.collision.'+digest(data['quotes'])[:16]+'.json')
   if target is not None and target.exists():result=fn(**data,_reuse_existing=True)
   else:result=fn(**data)
   return {'battle_handoff_hash':handoff['sha256'],'comparison':result} if handoff else result
  if action in {'BANKROLL_SIMULATE','BANKROLL_COMPARE'}:
   from .shay_bankroll import simulate,compare_policies
   return (simulate if action=='BANKROLL_SIMULATE' else compare_policies)(**p)
  if action=='DIAGNOSE':
   from .breakthrough.adversarial import evaluate
   return evaluate(**p)
  if action=='CONTRADICTIONS':
   from .breakthrough.intelligence import IntelligenceExchange
   return IntelligenceExchange(p['root'],p.get('evidence_root')).reconcile(p['event_id'],p['as_of'])
  if action=='COUNTERFACTUAL':
   from .original_lines import score_draws
   model=p['model'];base=p['features'];scenarios=p['scenarios'];out={}
   if not isinstance(scenarios,dict) or not scenarios or 'BASELINE' in scenarios:raise ValueError('Named alternative assumptions required')
   for name,changes in {'BASELINE':{},**scenarios}.items():
    identity(name)
    if set(changes)-set(base):raise ValueError('Counterfactual cannot inject undeclared features')
    h,a=score_draws(model,{**base,**changes},draws=p.get('draws',2000),seed=p.get('seed',4401));out[name]={'home_mean':sum(h)/len(h),'away_mean':sum(a)/len(a),'home_win_probability':sum(x>y for x,y in zip(h,a))/len(h)}
   return {'scenarios':out,'causal_effect_established':False,'changes_are_assumptions':True,'operational_release':False}
  if action=='FAILURE_REVIEW':return self.failure_review(**p)
  if action=='VALIDATION_REPORT':return self.validation_report(**p)
  raise ValueError('No executable action')
 def step(self):
  job=self.claim()
  if job is None:return {'status':'IDLE'}
  try:
   payload=json.loads(job['payload'])
   if digest({'action':job['action'],'payload':payload})!=job['payload_hash']:raise ValueError('Stored job input changed')
   with self.db() as c:
    binding=c.execute("SELECT body FROM events WHERE job_id=? AND kind='OPERATOR_PROFILE_BOUND' ORDER BY seq LIMIT 1",(job['id'],)).fetchone()
    operator_context=None
    if binding:
     profile_hash=json.loads(binding['body'])['sha256'];saved=c.execute('SELECT body FROM operator_profiles WHERE sha256=?',(profile_hash,)).fetchone()
     if saved is None or digest(json.loads(saved['body']))!=profile_hash:raise ValueError('Bound operator profile missing or changed')
     operator_context={'sha256':profile_hash,'version':json.loads(saved['body'])['version'],'scope':'LOCAL_SOFTWARE_CONTEXT_ONLY'}
   result=self.execute(job['action'],payload)
   # An attempt gets a unique immutable artifact; originals survive retries.
   path=self.root/'artifacts'/f"{job['id']}.attempt{job['attempt']}.json";packet=write_once(path,{'job_id':job['id'],'action':job['action'],'payload_hash':job['payload_hash'],'execution_at':now(),'result':result,'operator_context':operator_context,'operational_release':False})
   with self.db() as c:
    changed=c.execute("UPDATE jobs SET status='COMPLETED',output=?,error=NULL WHERE id=? AND claim=? AND status='RUNNING'",(str(path),job['id'],job['claim'])).rowcount
    if not changed:raise ValueError('Worker claim revoked; artifact retained but not committed')
    c.execute('UPDATE claims SET finished=? WHERE token=?',(now(),job['claim']));self.event(c,job['id'],'COMPLETED',{'artifact':str(path),'artifact_hash':packet['sha256']})
   return {'status':'COMPLETED','job_id':job['id'],'artifact':str(path)}
  except Exception as exc:
   with self.db() as c:
    c.execute("UPDATE jobs SET status='FAILED',error=? WHERE id=? AND claim=? AND status='RUNNING'",(str(exc),job['id'],job['claim']));self.event(c,job['id'],'FAILED_RETAINED',{'attempt':job['attempt'],'error':str(exc)})
   return {'status':'FAILED','job_id':job['id'],'error':str(exc)}
 def work(self,*,max_jobs=100,watch=False,max_cycles=100,interval_seconds=1.):
  if type(max_jobs) is not int or not 1<=max_jobs<=10000 or type(max_cycles) is not int or not 1<=max_cycles<=100000 or type(watch) is not bool or type(interval_seconds) not in (int,float) or not 0<=interval_seconds<=60:raise ValueError('Explicit bounded worker budget required')
  results=[]
  for _ in range(max_cycles):
   if (self.root/'STOP').exists() or len(results)>=max_jobs:break
   r=self.step()
   if r['status']=='IDLE':
    if not watch:break
    time.sleep(interval_seconds)
   else:results.append(r)
  return {'steps':results,'status':self.status(),'watch_mode':watch,'budget_exhausted_or_idle':True,'unattended_service_installed':False}
 def status(self):
  with self.db() as c:counts={r['status']:r['n'] for r in c.execute('SELECT status,COUNT(*) n FROM jobs GROUP BY status')};n=c.execute('SELECT COUNT(*) FROM events').fetchone()[0]
  return {'jobs':counts,'events':n,'automatic_wagering':False,'promotion_automatic':False,'actor_execution':'LOCAL_SOFTWARE_NOT_AUTHENTICATED_HUMANS'}
 def failure_review(self,prediction_id,original_root,grade_path,evidence_root):
  original=read_seal(Path(original_root)/(prediction_id+'.original.json'));grade=read_seal(grade_path)
  if grade['body']['original_seal_hash']!=original['sha256']:raise ValueError('Grade does not bind original forecast')
  source=grade['body']['source'];raw=json.loads(_bytes(evidence_root,source['raw_path'],source['raw_sha256']))
  if raw!={'event_id':original['body']['event_id'],'event_status':'FINAL','observations':grade['body']['observations']}:raise ValueError('Learning requires source-bound final observations')
  rows=verify_learning_artifacts(original,grade,evidence_root);bad=[r for r in rows if r.get('brier',0) is not None and r.get('brier',0)>.25];missing=[r for r in rows if r['status']=='MISSING']
  questions=[]
  if bad:questions.append({'id':'INVESTIGATE_CALIBRATION_'+prediction_id,'hypothesis':'Original distribution may understate uncertainty or miss context','status':'PROPOSED_NOT_VALIDATED','evidence':'Bound grade errors, not causal proof'})
  if missing:questions.append({'id':'INVESTIGATE_COVERAGE_'+prediction_id,'hypothesis':'Missing source coverage may bias recorded success','status':'NEEDS_DATA','evidence':'Missing variables retained, not assumed DNP/loss/void'})
  from .breakthrough.discovery import Registry
  reg=Registry(self.root/'hypotheses');question_receipts=[]
  for q in questions:
   record={'id':q['id'],'hypothesis':q['hypothesis'],'mechanism':'Investigate observed forecast failure without causal attribution','required_data':['dated_context','independent_later_outcomes'],'data_availability':{'available':['bound_original_forecast','verified_grade_artifact'],'missing':['independent_later_outcomes']},'supporting_evidence':[grade['sha256']],'contradicting_evidence':[],'historical_sample_size':len(rows),'failure_conditions':['No later replication','Missing observations explain apparent pattern'],'out_of_sample_results':None,'uncertainty':['Outcome-aware retrospective question, not a forecast input'],'status':'NEEDS_DATA','outcome_aware':True,'no_forecaster_routing':True}
   question_receipts.append(reg.append(record))
  return {'question_registry_receipts':question_receipts,'original_hash':original['sha256'],'grade_hash':grade['sha256'],'source_validation':'FINAL_ARTIFACT_BYTES_RECHECKED_NOT_PUBLISHER_AUTHENTICATION','high_error_threshold_rows':bad,'missing_rows':missing,'next_questions':questions,'successful_observed_threshold_rows':[r for r in rows if r.get('brier') is not None and r.get('brier')<=.25],'outcome_aware':True,'forecast_rewritten':False,'automatic_refit':False}
 def validation_report(self,experiment_job_id,review_receipts):
  job=self.get(experiment_job_id)
  if job['status']!='COMPLETED' or job['action']!='SCORE_EXPERIMENT':raise ValueError('Completed frozen SCORE_EXPERIMENT required')
  packet=read_seal(job['output']);result=packet['body']['result'];reasons=[]
  if not result.get('genuinely_untouched',False):reasons.append('NO_UNTOUCHED_CONFIRMATION')
  if not result.get('calibration_validated',False):reasons.append('CALIBRATION_NOT_VALIDATED')
  if not isinstance(review_receipts,list):raise ValueError('Review receipt list required')
  # Receipts remain attestations without an authenticated approval integration.
  reasons.append('AUTHENTICATED_INDEPENDENT_REVIEW_AND_RELEASE_NOT_CONNECTED')
  return {'experiment_artifact_hash':packet['sha256'],'status':'HOLD_OPERATIONAL_PROMOTION','reasons':reasons,'review_receipts_as_supplied':review_receipts,'research_continues':True,'creative_hypotheses_blocked':False,'claim_independent_validation':False,'required_authorities':['BILL_VALIDATION','NOAH_INDEPENDENT_AUDIT','HEARTH_ETHICS_RULE_PENDING','CLINT_SECURITY','FORTRESS_RELEASE'],'self_review_not_independent':True}


def verify_learning_artifacts(original,grade,evidence_root):
 """Recompute learned threshold metrics, never trust supplied Brier rows."""
 import numpy as np
 from .original_lines import weighted_quantile,probability
 b=original['body'];g=grade['body']
 required={'id','event_id','mode','generated_at','training_end_at','latest_input_event_at','starts_at','execution_at','model_source','input_sources','distribution_source','distributions','weights','normalized_weights','features','summary'}
 if not required<=set(b) or g.get('original_seal_hash')!=original['sha256']:raise ValueError('Complete original forecast and bound grade required')
 if not moment(b['training_end_at'])<moment(b['generated_at'])<moment(b['starts_at']) or not moment(b['latest_input_event_at'])<moment(b['generated_at'])<=moment(b['execution_at']):raise ValueError('Original forecast chronology invalid')
 for ref in [b['model_source'],b['distribution_source'],*b['input_sources']]:
  _bytes(evidence_root,ref['raw_path'],ref['raw_sha256'])
  limit=b['execution_at'] if b['mode']=='HISTORICAL_RECONSTRUCTION' else b['generated_at']
  if not moment(ref['published_at'])<=moment(ref['retrieved_at'])<=moment(limit):raise ValueError('Original source clocks invalid')
 raw=json.loads(_bytes(evidence_root,b['distribution_source']['raw_path'],b['distribution_source']['raw_sha256']))
 if raw!={'distributions':b['distributions'],'weights':b['weights'],'model_hash':b['model_source']['raw_sha256'],'features_hash':digest(b['features'])}:raise ValueError('Original distribution binding invalid')
 w=np.asarray(b['weights'],float)
 if w.ndim!=1 or not len(w) or not np.isfinite(w).all() or (w<0).any() or w.sum()<=0:raise ValueError('Original weights invalid')
 w=w/w.sum()
 if not np.allclose(w,np.asarray(b['normalized_weights']),rtol=0,atol=1e-12):raise ValueError('Original normalized weights changed')
 source=g['source'];observations=g['observations'];raw=json.loads(_bytes(evidence_root,source['raw_path'],source['raw_sha256']))
 if raw!={'event_id':b['event_id'],'event_status':'FINAL','observations':observations}:raise ValueError('Learning requires source-bound final observations')
 if not moment(b['starts_at'])<=moment(source['published_at'])<=moment(source['retrieved_at'])<=moment(g['as_of'])<=moment(g['graded_at']):raise ValueError('Grade source/result clocks invalid')
 if moment(g['graded_at'])<moment(b['execution_at']):raise ValueError('Grade predates original execution')
 if not isinstance(observations,dict) or set(observations)-set(b['distributions']):raise ValueError('Outcome variables mismatch')
 expected=[]
 for variable,values in b['distributions'].items():
  v=np.asarray(values,float)
  if v.shape!=w.shape or not np.isfinite(v).all():raise ValueError('Original draw array invalid')
  if variable not in observations:expected.append({'variable':variable,'status':'MISSING'});continue
  actual=observations[variable]
  if type(actual) not in (int,float) or not np.isfinite(actual):raise ValueError('Observed value invalid')
  import math
  for line in sorted(set(math.floor(weighted_quantile(v,w,q))+.5 for q in [.25,.5,.75])):
   if actual==line:expected.append({'variable':variable,'line':line,'status':'PUSH','brier':None});continue
   p=probability(v,w,line,'over')['win'];y=int(actual>line);expected.append({'variable':variable,'line':line,'status':'OBSERVED','actual_over':bool(y),'probability_over':p,'brier':(p-y)**2})
 if digest(expected)!=digest(g['rows']):raise ValueError('Grade calculations do not reproduce original distribution')
 return expected
