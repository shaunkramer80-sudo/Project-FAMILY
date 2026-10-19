"""CB3: market-blind distributions first, immutable original lines, PRISM second.
Independence is traceable input separation, not proof of predictive skill or truth.
"""
from pathlib import Path
from datetime import datetime,timezone
import json,math
import numpy as np
from .availability_guard import digest,moment,_bytes
from .exact_market_replay import write_once,read_seal
from .breakthrough.intelligence import identity,json_native,outcome_keys

OWNERS={'DAN','NED','VERNON','JONNY'}
ORIGINAL_FIELDS={'id','owner','mode','generated_at','training_end_at','latest_input_event_at','starts_at','event_id','league','matchup','scope','model_source','input_sources','features','distribution_source','distributions','weights','assumptions'}
FORBIDDEN={'book_p','odds','american_odds','decimal_odds','spread','market_line','market_probability','implied_probability','closing_line','payout','outcome','actual','winner','final_score'}

def market_keys(x):
 if isinstance(x,dict):return any((str(k).lower() in FORBIDDEN or bool(set(str(k).lower().replace('-','_').split('_')) & {'book','odds','market','spread','handicap','vig','implied','price','consensus'})) or market_keys(v) for k,v in x.items())
 if isinstance(x,list):return any(market_keys(v) for v in x)
 return False


def weighted_quantile(values,weights,q):
 ix=np.argsort(values,kind='stable');v=np.asarray(values)[ix];w=np.asarray(weights)[ix];return float(v[min(np.searchsorted(np.cumsum(w),q,side='left'),len(v)-1)])


def probability(values,weights,line,side):
 v=np.asarray(values);w=np.asarray(weights);push=float(w[v==line].sum());win=float(w[v>line].sum()) if side=='over' else float(w[v<line].sum());loss=max(0.,1-win-push)
 return {'win':win,'loss':loss,'push':push,'fair_decimal_odds':(1-push)/win if win>0 else None,'fair_odds_unavailable_reason':'ZERO_MODELED_WIN_MASS' if win==0 else None}


def fit_score_model(features,targets,*,owner,ridge=10.):
 """Original multioutput ridge baseline; receives only explicit numeric features.
Targets are training outcomes only. Paired residual resampling is an assumption.
"""
 if owner not in OWNERS or not features or len(features)!=len(targets):raise ValueError('Independent owner and aligned training data required')
 keys=sorted(features[0]);x=np.array([[f[k] for k in keys] for f in features],float);y=np.asarray(targets,float)
 if any(set(f)!=set(keys) or market_keys(f) or outcome_keys(f) for f in features):raise ValueError('Market/outcome features prohibited')
 if y.shape!=(len(x),2) or not np.isfinite(x).all() or not np.isfinite(y).all() or (y<0).any() or type(ridge) not in (int,float) or not math.isfinite(ridge) or ridge<=0:raise ValueError('Finite score-training arrays and positive ridge required')
 mean=x.mean(axis=0);sd=x.std(axis=0);sd=np.where(sd>1e-10,sd,1);z=np.column_stack([np.ones(len(x)),(x-mean)/sd]);pen=np.eye(z.shape[1])*ridge;pen[0,0]=0;coef=np.linalg.solve(z.T@z+pen,z.T@y);res=y-z@coef
 return {'owner':owner,'features':keys,'mean':mean.tolist(),'scale':sd.tolist(),'coefficients':coef.tolist(),'paired_training_residuals':res.tolist(),'training_rows':len(x),'ridge':float(ridge),'market_features_used':False,'calibrated':False}


def score_draws(model,features,*,draws=4000,seed=3301):
 if set(features)!=set(model['features']) or market_keys(features) or outcome_keys(features):raise ValueError('Exact market-blind feature schema required')
 if type(draws) is not int or not 100<=draws<=100000:raise ValueError('Bounded simulation sample count required')
 x=np.asarray([features[k] for k in model['features']],float)
 if not np.isfinite(x).all():raise ValueError('Finite pregame inputs required')
 z=np.r_[1.,(x-np.asarray(model['mean']))/np.asarray(model['scale'])];mu=z@np.asarray(model['coefficients']);res=np.asarray(model['paired_training_residuals']);rng=np.random.default_rng(seed);samples=np.maximum(0,np.rint(mu+res[rng.integers(0,len(res),draws)]))
 return samples[:,0].tolist(),samples[:,1].tolist()


class OriginalLineEngine:
 def __init__(self,root,evidence_root):self.root=Path(root);self.evidence_root=evidence_root
 def _source(self,s,cutoff):
  if set(s)!={'source_id','published_at','retrieved_at','raw_path','raw_sha256'}:raise ValueError('Exact source provenance required')
  identity(s['source_id']);_bytes(self.evidence_root,s['raw_path'],s['raw_sha256'])
  if not moment(s['published_at'])<=moment(s['retrieved_at'])<=moment(cutoff):raise ValueError('Source exceeds generation cutoff')
 def generate(self,request,*,_reuse_existing=False):
  fields=ORIGINAL_FIELDS
  if set(request)!=fields or not json_native(request):raise ValueError('Exact finite original prediction schema required')
  for k in ['id','event_id']:identity(request[k])
  if request['owner'] not in OWNERS or request['mode'] not in {'PROSPECTIVE','HISTORICAL_RECONSTRUCTION','SYNTHETIC_DEMO'}:raise ValueError('Explicit owner and execution mode required')
  if not isinstance(request['league'],str) or not request['league'] or not isinstance(request['matchup'],str) or not request['matchup'].strip():raise ValueError('Named league and matchup required')
  scope=request['scope']
  if not isinstance(scope,dict) or set(scope)!={'period','overtime','participation_basis','units'} or not isinstance(scope['units'],dict) or any(not isinstance(scope[k],str) or not scope[k] for k in ['period','overtime','participation_basis']):raise ValueError('Explicit forecast period/overtime/participation/units required')
  existing=read_seal(self.root/(request['id']+'.original.json')) if _reuse_existing else None
  at=moment(request['generated_at']);execution=moment(existing['body']['execution_at']) if existing else datetime.now(timezone.utc)
  if execution>datetime.now(timezone.utc):raise ValueError('Original execution cannot be future')
  if at>=moment(request['starts_at']) or at>execution:raise ValueError('Generation cutoff must precede start and execution')
  if request['mode']=='PROSPECTIVE' and moment(request['starts_at'])<=execution:raise ValueError('Past event cannot claim prospective generation')
  if not isinstance(request['features'],dict) or market_keys(request['features']) or outcome_keys(request['features']):raise ValueError('Market/outcome input fields prohibited')
  if not request['input_sources'] or not isinstance(request['input_sources'],list) or not isinstance(request['assumptions'],list):raise ValueError('Explicit input provenance and uncertainty required')
  if moment(request['training_end_at'])>=at or moment(request['latest_input_event_at'])>=at:raise ValueError('Training/history must precede forecast cutoff')
  source_cutoff=execution.isoformat() if request['mode']=='HISTORICAL_RECONSTRUCTION' else request['generated_at']
  self._source(request['model_source'],source_cutoff)
  for ref in request['input_sources']:self._source(ref,source_cutoff)
  ds=request['distributions']
  if not isinstance(ds,dict) or not ds:raise ValueError('Nonempty model distributions required')
  if set(scope['units'])!=set(ds) or any(not isinstance(u,str) or not u for u in scope['units'].values()):raise ValueError('Every forecast variable needs explicit units')
  n=None
  for key,values in ds.items():
   identity(key)
   if not isinstance(values,list) or not values or any(type(v) not in (int,float) or not math.isfinite(v) for v in values):raise ValueError('Finite model draw arrays required')
   n=n or len(values)
   if len(values)!=n:raise ValueError('Aligned joint draw lengths required')
  w=np.asarray(request['weights'],float)
  if w.shape!=(n,) or not np.isfinite(w).all() or (w<0).any() or w.sum()<=0:raise ValueError('Explicit nonnegative draw weights required')
  w=w/w.sum();source=request['distribution_source'];self._source(source,source_cutoff)
  # Raw distribution artifact must bind exactly; a caller cannot substitute draws.
  raw=json.loads(_bytes(self.evidence_root,source['raw_path'],source['raw_sha256']))
  if raw!={'distributions':ds,'weights':request['weights'],'model_hash':request['model_source']['raw_sha256'],'features_hash':digest(request['features'])}:raise ValueError('Distribution/model/input artifact binding failed')
  summary={}
  for key,v in ds.items():
   summary[key]={'mean':float(np.asarray(v)@w),'p10_p50_p90':[weighted_quantile(v,w,q) for q in [.1,.5,.9]],'original_thresholds':[]}
   # Quantile-derived thresholds are FAMILY's proposals, not book offers.
   for line in sorted(set(math.floor(weighted_quantile(v,w,q))+.5 for q in [.25,.5,.75])):
    summary[key]['original_thresholds'].append({'line':line,'over':probability(v,w,line,'over'),'under':probability(v,w,line,'under'),'market_available':False})
  game=None
  if 'home_score' in ds and 'away_score' in ds:
   h=np.asarray(ds['home_score']);a=np.asarray(ds['away_score'])
   if (h<0).any() or (a<0).any():raise ValueError('Negative scores not supported')
   margin=h-a;total=h+a;home=probability(margin,w,0,'over');away=probability(margin,w,0,'under');game={'home_victory':home,'away_victory':away,'tie_treatment':'TIE_VOID_RESEARCH_CONVENTION_MATCH_EXACT_SETTLEMENT_BEFORE_COMPARISON','predicted_winner':'home' if home['win']>away['win'] else 'away' if away['win']>home['win'] else 'UNRESOLVED','projected_home_score':float(h@w),'projected_away_score':float(a@w),'home_fair_handicap':-weighted_quantile(margin,w,.5),'projected_total_mean':float(total@w),'fair_total_median':weighted_quantile(total,w,.5)}
  body={**request,'execution_at':execution.isoformat(),'normalized_weights':w.tolist(),'summary':summary,'game':game,'model_probability_status':'UNCALIBRATED_UNLESS_SEPARATELY_VALIDATED','input_independence':'STRUCTURAL_SCHEMA_SEPARATION; SOURCE_CONTENT_AND_MODEL_TRAINING_REQUIRE_AUDIT','market_requested':False,'historical_source_timing':'RECONSTRUCTED_NOT_WITNESSED' if request['mode']=='HISTORICAL_RECONSTRUCTION' else 'SOURCE_LINKED_CLOCKS_REQUIRE_AUDIT','available_for_wagering':False,'release_authorized':False}
  if existing:
   if digest(body)!=existing['sha256']:raise ValueError('Existing original does not reproduce canonical forecast')
   return existing
  return write_once(self.root/(request['id']+'.original.json'),body)

 def collide(self,prediction_id,quotes,*,as_of,discrepancy_trigger=.1,max_quote_age_seconds=900,_reuse_existing=False):
  identity(prediction_id);seal=read_seal(self.root/(prediction_id+'.original.json'));b=seal['body'];self.generate({k:b[k] for k in ORIGINAL_FIELDS},_reuse_existing=True);w=np.asarray(b['normalized_weights']);ds=b['distributions'];reports=[];seen=set()
  if type(discrepancy_trigger) not in (int,float) or not 0<=discrepancy_trigger<=1:raise ValueError('Explicit investigation trigger required')
  if type(max_quote_age_seconds) not in (int,float) or not math.isfinite(max_quote_age_seconds) or max_quote_age_seconds<=0:raise ValueError('Positive quote freshness policy required')
  if not moment(b['execution_at'])<=moment(as_of)<=datetime.now(timezone.utc):raise ValueError('Comparison must follow original execution and cannot be future')
  for q in quotes:
   fields={'id','event_id','league','book','jurisdiction','variable','side','line','decimal_odds','settlement','source','quote_at','quote_kind','scope','units'}
   if set(q)!=fields or not json_native(q):raise ValueError('Exact quote schema required')
   identity(q['id'])
   if q['quote_kind'] not in {'SOURCE_LINKED_BOOK_DISPLAY','SYNTHETIC_ASSUMPTION'}:raise ValueError('Explicit real versus synthetic quote provenance required')
   if q['id'] in seen:raise ValueError('Duplicate quote')
   seen.add(q['id']);self._source(q['source'],as_of)
   if moment(q['source']['retrieved_at'])<moment(b['execution_at']):raise ValueError('PRISM comparison requires quote retrieval after original seal')
   if not moment(q['quote_at'])<=moment(q['source']['retrieved_at']):raise ValueError('Quote clock exceeds capture')
   if not 0<q['decimal_odds']-1 or not 0<=(moment(as_of)-moment(q['quote_at'])).total_seconds()<=max_quote_age_seconds:raise ValueError('Invalid payout or stale/future quote')
   if q['event_id']!=b['event_id'] or q['league']!=b['league'] or q['settlement']!='TIE_VOID_FULL_GAME':raise ValueError('Exact event/league/settlement mismatch')
   if not all(isinstance(q[k],str) and q[k].strip() for k in ['book','jurisdiction']):raise ValueError('Named book and jurisdiction required')
   if q['side'] not in {'over','under'} or type(q['line']) not in (int,float) or not math.isfinite(q['line']):raise ValueError('Explicit exact line and direction required')
   if q['scope']!={k:b['scope'][k] for k in ['period','overtime','participation_basis']}:raise ValueError('Quote period/overtime/participation mismatch')
   variable=q['variable'];vals=ds.get(variable)
   unit=b['scope']['units'].get(variable)
   if variable in {'home_margin','game_total'} and b['scope']['units'].get('home_score')==b['scope']['units'].get('away_score'):unit=b['scope']['units'].get('home_score')
   if unit is not None and q['units']!=unit:raise ValueError('Quoted statistic units mismatch')
   if variable=='home_margin' and 'home_score' in ds and 'away_score' in ds:vals=np.asarray(ds['home_score'])-np.asarray(ds['away_score'])
   if variable=='game_total' and 'home_score' in ds and 'away_score' in ds:vals=np.asarray(ds['home_score'])+np.asarray(ds['away_score'])
   if vals is None:reports.append({'quote_id':q['id'],'status':'NO_EQUIVALENT_FAMILY_DISTRIBUTION'});continue
   p=probability(vals,w,q['line'],q['side']);implied=1/q['decimal_odds'];conditional=p['win']/(1-p['push']) if p['push']<1 else None;ev=p['win']*(q['decimal_odds']-1)-p['loss'];gap=conditional-implied if conditional is not None else None
   reports.append({'quote_id':q['id'],'quote_kind':q['quote_kind'],'variable':variable,'model':p,'book_implied_with_margin':implied,'model_win_conditional_on_no_push':conditional,'probability_gap':gap,'net_ev_per_unit_before_costs':ev,'investigation_priority':'ESCALATE' if gap is not None and gap>=discrepancy_trigger else 'NORMAL_RESEARCH','verified_edge':False,'allocation_authorized':False})
  offered={q['variable'] for q in quotes};unmatched=[k for k in ds if k not in offered]
  path=self.root/(prediction_id+'.collision.'+digest(quotes)[:16]+'.json')
  result={'comparison_policy':{'discrepancy_trigger':discrepancy_trigger,'max_quote_age_seconds':max_quote_age_seconds},'original_seal_hash':seal['sha256'],'as_of':as_of,'quotes':quotes,'comparisons':reports,'predictions_without_exact_variable_offer':unmatched,'unoffered_predictions_retained':True,'escalation_order':['DAN_SIGNAL','NED_PATTERNS_AND_COUNTEREVIDENCE','VERNON_UNCERTAINTY','JONNY_CHALLENGE','BILL_VALIDATION','SHAY_ALLOCATION_REVIEW'],'automatic_wagering':False,'structural_separation_does_not_prove_training_independence':True}
  if _reuse_existing:
   old=read_seal(path)
   if digest(result)!=old['sha256']:raise ValueError('Existing market comparison does not reproduce')
   return old
  return write_once(path,result)

 def grade(self,prediction_id,observations,source,*,as_of,_reuse_existing=False):
  identity(prediction_id);s=read_seal(self.root/(prediction_id+'.original.json'));b=s['body'];self.generate({k:b[k] for k in ORIGINAL_FIELDS},_reuse_existing=True);self._source(source,as_of)
  if moment(source['published_at'])<moment(b['starts_at']) or not moment(b['execution_at'])<=moment(as_of)<=datetime.now(timezone.utc):raise ValueError('Results cannot predate event/original execution')
  if not isinstance(observations,dict) or any(k not in b['distributions'] or type(v) not in (int,float) or not math.isfinite(v) for k,v in observations.items()):raise ValueError('Exact observed variables required')
  raw=json.loads(_bytes(self.evidence_root,source['raw_path'],source['raw_sha256']))
  if raw!={'event_id':b['event_id'],'event_status':'FINAL','observations':observations}:raise ValueError('Outcome artifact binding failed')
  rows=[];w=np.asarray(b['normalized_weights'])
  for variable,summary in b['summary'].items():
   if variable not in observations:rows.append({'variable':variable,'status':'MISSING'});continue
   actual=observations[variable]
   for t in summary['original_thresholds']:
    if actual==t['line']:rows.append({'variable':variable,'line':t['line'],'status':'PUSH','brier':None});continue
    probability_over=t['over']['win'];y=int(actual>t['line']);rows.append({'variable':variable,'line':t['line'],'status':'OBSERVED','actual_over':bool(y),'probability_over':probability_over,'brier':(probability_over-y)**2})
  game_grade=None
  if all(k in observations for k in ['home_score','away_score']) and b['game']:
   y=int(observations['home_score']>observations['away_score']);p=b['game']['home_victory']['win'];game_grade={'home_win_event':bool(y),'home_win_brier':(p-y)**2,'tie_void':observations['home_score']==observations['away_score'],'home_score_error':b['game']['projected_home_score']-observations['home_score'],'away_score_error':b['game']['projected_away_score']-observations['away_score']}
  path=self.root/(prediction_id+'.grade.json');existing=read_seal(path) if _reuse_existing else None
  graded_at=existing['body']['graded_at'] if existing else datetime.now(timezone.utc).isoformat()
  if not moment(as_of)<=moment(graded_at)<=datetime.now(timezone.utc):raise ValueError('Invalid grade execution clock')
  result={'graded_at':graded_at,'as_of':as_of,'game_grade':game_grade,'original_seal_hash':s['sha256'],'observations':observations,'source':source,'rows':rows,'market_offer_required':False,'original_forecast_rewritten':False,'independent_validation':False}
  if existing:
   if digest(result)!=existing['sha256']:raise ValueError('Existing grade does not reproduce')
   return existing
  return write_once(path,result)

 def export_joint(self,prediction_id,selections):
  """Preserve same-model scenario dependence for downstream parlay/SHAY research.
Does not invent cross-event or seven-day dependence. Push rows stay explicit.
"""
  identity(prediction_id);s=read_seal(self.root/(prediction_id+'.original.json'));b=s['body'];columns=[];pushes=[]
  if not isinstance(selections,list) or not selections:raise ValueError('Explicit selection definitions required')
  seen=set()
  for t in selections:
   if set(t)!={'variable','side','line','scope','units'} or not json_native(t):raise ValueError('Exact scenario selection contract required')
   key=digest(t)
   if key in seen:raise ValueError('Duplicate scenario selection')
   seen.add(key)
   if t['side'] not in {'over','under'} or type(t['line']) not in (float,int):raise ValueError('Explicit numeric line and direction required')
   if t['scope']!={k:b['scope'][k] for k in ['period','overtime','participation_basis']}:raise ValueError('Scenario settlement scope mismatch')
   variable=t['variable'];v=b['distributions'].get(variable);unit=b['scope']['units'].get(variable)
   if variable in {'home_margin','game_total'} and 'home_score' in b['distributions'] and 'away_score' in b['distributions']:
    h=np.asarray(b['distributions']['home_score']);a=np.asarray(b['distributions']['away_score']);v=h-a if variable=='home_margin' else h+a;unit=b['scope']['units']['home_score']
   if v is None or unit!=t['units']:raise ValueError('No exact original distribution/units')
   v=np.asarray(v);columns.append((v>t['line'] if t['side']=='over' else v<t['line']).astype(int));pushes.append(v==t['line'])
  any_push=np.any(np.asarray(pushes),axis=0)
  return {'original_seal_hash':s['sha256'],'selections':selections,'joint_outcomes':np.column_stack(columns).tolist() if not any_push.any() else None,'push_rows':int(any_push.sum()),'status':'READY_FOR_RESEARCH_ADAPTER' if not any_push.any() else 'EXPLICIT_PUSH_REPRICING_REQUIRED','weights':b['normalized_weights'],'scenario_origin':'MODEL_DRAWS_NOT_HISTORICAL_OBSERVATIONS','calibrated':False,'seven_day_dependency_model_provided':False,'allocation_authorized':False}
