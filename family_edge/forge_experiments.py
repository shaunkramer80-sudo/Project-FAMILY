"""Fixed chronological original-score/calibration experiment; market-blind.
First period fits means, second fits probability calibration, third selects a
fixed variant. Later evaluation remains separately labeled reused/untouched.
No posterior selection on final outcomes. Original predictions are sealed before grading.
"""
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit,logit
from .availability_guard import digest,moment
from .original_lines import fit_score_model,score_draws,market_keys
from .breakthrough.intelligence import outcome_keys
from .breakthrough.adversarial import evaluate

def score_experiment(rows,fit_end,calibration_end,selection_end,*,draws=1000,seed=4401,source_scope='REUSED_DEVELOPMENT',feature_names=None,seal_path=None,clock_policy='STRICT_LABEL_AVAILABILITY',owner='VERNON'):
 if source_scope not in {'REUSED_DEVELOPMENT','UNTOUCHED_ATTESTED_NOT_AUTHENTICATED'}:raise ValueError('Explicit historical source scope required')
 if clock_policy not in {'STRICT_LABEL_AVAILABILITY','RECONSTRUCTED_DATE_ORDER_ONLY'}:raise ValueError('Explicit label-clock policy required')
 ends=[moment(x) for x in [fit_end,calibration_end,selection_end]]
 if not ends[0]<ends[1]<ends[2]:raise ValueError('Strict chronological fit/calibration/selection boundaries required')
 if type(draws) is not int or not 100<=draws<=20000:raise ValueError('Bounded draws required')
 required={'event_id','sport','starts_at','latest_input_event_at','features','home_score','away_score','protected','outcome_available_at'}
 if not rows or any(set(r)!=required or r['protected'] is not False for r in rows):raise ValueError('Exact unprotected research row schema required')
 if len({r['event_id'] for r in rows})!=len(rows):raise ValueError('Event duplicates cross partitions or observations')
 keys=sorted(feature_names or rows[0]['features'])
 if not keys:raise ValueError('Nonempty declared original features required')
 for r in rows:
  if not isinstance(r['features'],dict) or not set(keys)<=set(r['features']) or market_keys(r['features']) or outcome_keys(r['features']):raise ValueError('Market/outcome feature leakage')
  if moment(r['latest_input_event_at'])>=moment(r['starts_at']):raise ValueError('Current/future event enters features')
  if not all(type(r[k]) in (float,int) and np.isfinite(r[k]) and r[k]>=0 for k in ['home_score','away_score']):raise ValueError('Observed nonnegative training/evaluation scores required')
 stamps=[moment(r['starts_at']) for r in rows];groups=[]
 for t in stamps:groups.append(0 if t<=ends[0] else 1 if t<=ends[1] else 2 if t<=ends[2] else 3)
 if clock_policy=='STRICT_LABEL_AVAILABILITY':
  for r,t,g in zip(rows,stamps,groups):
   if not r['outcome_available_at'] or moment(r['outcome_available_at'])<t:raise ValueError('Outcome availability clock missing or invalid')
   if g<3 and moment(r['outcome_available_at'])>ends[g]:raise ValueError('Stage uses a label unavailable at its cutoff')
   if g==3:
    from datetime import datetime,timezone
    if moment(r['outcome_available_at'])>datetime.now(timezone.utc):raise ValueError('Future evaluation outcome')
 if set(groups)!={0,1,2,3}:raise ValueError('Four nonempty chronological partitions required')
 features=[{k:r['features'][k] for k in keys} for r in rows];fit=[i for i,g in enumerate(groups) if g==0]
 model=fit_score_model([features[i] for i in fit],[[rows[i]['home_score'],rows[i]['away_score']] for i in fit],owner=owner,ridge=10.)
 # Compute every out-of-fit forecast from features only, before labels enter calibration/evaluation.
 original={};scores={}
 for i,r in enumerate(rows):
  if groups[i]==0:continue
  h,a=score_draws(model,features[i],draws=draws,seed=seed+i);h=np.asarray(h);a=np.asarray(a);original[i]=float(np.mean(h>a));scores[i]={'home_mean':float(h.mean()),'away_mean':float(a.mean()),'tie_mass':float(np.mean(h==a))}
 frozen_original_hash=digest({'model':model,'forecasts':original,'score_summaries':scores,'feature_names':keys})
 cal=[i for i,g in enumerate(groups) if g==1];sel=[i for i,g in enumerate(groups) if g==2];test=[i for i,g in enumerate(groups) if g==3]
 # Dimensionless depth/rest context modifies confidence, not the observed target mean.
 def context(i):
  f=features[i];depth=min(f.get('home_history_fraction',1),f.get('away_history_fraction',1));rest=abs(f.get('rest_difference_7',0));return [logit(np.clip(original[i],1e-6,1-1e-6)),depth,rest]
 X=np.asarray([context(i) for i in range(len(rows)) if i in original]);imap={i:j for j,i in enumerate(original)};y=np.asarray([int(r['home_score']>r['away_score']) for r in rows])
 models={'IDENTITY':None};pred={'IDENTITY':dict(original)};fit_failures={}
 for name,cols in [('GLOBAL_CALIBRATION',1),('CONFIDENCE_X_CONTEXT',3)]:
  def design(indices):
   a=np.asarray([context(i) for i in indices]);z=a[:,0]
   return np.column_stack([np.ones(len(a)),z]) if cols==1 else np.column_stack([np.ones(len(a)),z,z*a[:,1],z*a[:,2]])
  z=design(cal);yc=y[cal]
  def loss(theta):
   eta=z@theta;pr=expit(eta);pen=.01*np.sum(theta[1:]**2);return np.mean(np.logaddexp(0,eta)-yc*eta)+pen,z.T@(pr-yc)/len(yc)+np.r_[0,.02*theta[1:]]
  opt=minimize(loss,np.r_[0,1,np.zeros(z.shape[1]-2)],jac=True,method='L-BFGS-B')
  if not opt.success:fit_failures[name]=str(opt.message);continue
  models[name]={'coef':opt.x.tolist(),'calibration_rows':len(cal),'fitted_through':calibration_end,'ridge':.01};pred[name]={i:float(v) for i,v in zip(original,expit(design(list(original))@opt.x))}
 selection={name:float(np.mean([(p[i]-y[i])**2 for i in sel])) for name,p in pred.items()};chosen=min(selection,key=lambda name:(selection[name],name))
 forecast_packet={'base_model':model,'calibration_models':models,'chosen_using_selection_only':chosen,'selection_brier':selection,'out_of_fit_predictions':{name:[{'event_id':rows[i]['event_id'],'p':p[i],'partition':groups[i]} for i in p] for name,p in pred.items()},'original_forecast_hash':frozen_original_hash}
 final_seal=digest(forecast_packet)
 if seal_path is not None:
  from .exact_market_replay import write_once
  from datetime import datetime,timezone
  from pathlib import Path
  if Path(seal_path).exists():
   from .exact_market_replay import read_seal
   if digest(read_seal(seal_path)['body']['forecast_packet'])!=final_seal:raise ValueError('Previously sealed forecasts changed')
  else:write_once(seal_path,{'forecast_packet':forecast_packet,'execution_at':datetime.now(timezone.utc).isoformat(),'test_outcomes_not_in_packet':True})
 diagnostics={}
 for name,p in pred.items():
  diagnostics[name]=evaluate([p[i] for i in test],[original[i] for i in test],y[test],[rows[i]['starts_at'] for i in test],[rows[i]['sport'] for i in test],selection_end=selection_end,seed=seed)
 winner=diagnostics[chosen];failures=[]
 for i in test:
  p=pred[chosen][i];failures.append({'event_id':rows[i]['event_id'],'sport':rows[i]['sport'],'probability':p,'observed_home_win':int(y[i]),'brier':float((p-y[i])**2),'original_probability':original[i],'uncertain_prediction':.4<=p<=.6})
 failures.sort(key=lambda x:(-x['brier'],x['event_id']))
 return {'scope':source_scope,'label_clock_policy':clock_policy,'point_in_time_availability_authenticated':False,'genuinely_untouched':False,'caller_declared_untouched':source_scope=='UNTOUCHED_ATTESTED_NOT_AUTHENTICATED','calibration_validated':False,'partition_counts':{name:groups.count(j) for j,name in enumerate(['fit','calibration','selection','evaluation'])},'protocol':{'fit_end':fit_end,'calibration_end':calibration_end,'selection_end':selection_end,'feature_names':keys,'draws':draws,'seed':seed,'label_clock_policy':clock_policy,'counterfactual_effects_causal':False},'frozen_forecast_packet':forecast_packet,'forecast_seal_before_grading':final_seal,'diagnostics':diagnostics,'selected_variant':chosen,'selected_diagnostic':winner,'fit_failures_retained':fit_failures,'failures_and_successes':failures,'pattern_decay_by_date':winner['by_date'],'next_research_questions':['Test context calibration by held-out sport and season','Find timestamped availability/rotation explanations for highest errors without rewriting forecasts','Compare negative-control and contradiction results before independent confirmation'],'real_market_edge_established':False,'automatic_promotion':False}
