"""FL08 domain-neutral prediction laboratory: broad discovery, chronological scoring.
No market input required; candidate families are experiment configuration, not
claims of causal effects or automatically authorized business changes.
"""
import itertools
import math
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from .availability_guard import digest,moment
from .exact_market_replay import write_once,read_seal


def metrics(p,y):
 p=np.asarray(p,float);y=np.asarray(y,float)
 if not len(y):return {'n':0,'brier':None,'log_loss':None,'accuracy':None}
 return {'n':len(y),'brier':float(np.mean((p-y)**2)),'log_loss':float(np.mean(np.logaddexp(0,np.log(np.clip(p,1e-12,1)/np.clip(1-p,1e-12,1)))-y*np.log(np.clip(p,1e-12,1)/np.clip(1-p,1e-12,1)))),'accuracy':float(np.mean((p>=.5)==y))}


def experiment(rows,*,domain,fit_end,selection_end,clock_policy='STRICT',source_scope='REUSED_DEVELOPMENT',ridge=.01,neighbors=31,seal_path=None):
 if source_scope not in {'REUSED_DEVELOPMENT','SYNTHETIC_DEMO'}:raise ValueError('Explicit known research scope required')
 if clock_policy not in {'STRICT','RECONSTRUCTED_DATE_ORDER_ONLY'}:raise ValueError('Explicit clock evidence policy required')
 if not isinstance(domain,str) or not domain.strip():raise ValueError('Named research domain required')
 if not moment(fit_end)<moment(selection_end):raise ValueError('Chronological fit/selection cutoffs required')
 if type(ridge) not in (int,float) or not math.isfinite(ridge) or ridge<=0 or type(neighbors) is not int or neighbors<1:raise ValueError('Positive model parameters required')
 required={'id','decision_at','features_available_at','label_available_at','features','label','protected'}
 if not rows or any(set(r)!=required or r['protected'] is not False for r in rows):raise ValueError('Explicit unprotected research records required')
 rows=sorted(rows,key=lambda r:(moment(r['decision_at']),r['id']))
 if len({r['id'] for r in rows})!=len(rows):raise ValueError('Duplicate observation identities')
 names=sorted(rows[0]['features'])
 if not names or len(names)>40:raise ValueError('1–40 explicit numeric features supported by this resource-bounded runner')
 for r in rows:
  if set(r['features'])!=set(names) or any(type(v) not in (int,float) or not math.isfinite(v) for v in r['features'].values()):raise ValueError('Consistent finite scalar feature schema required')
  if type(r['label']) not in (int,bool) or r['label'] not in (0,1):raise ValueError('Binary observed objective required')
  if moment(r['features_available_at'])>=moment(r['decision_at']):raise ValueError('Features unavailable at decision time')
  if clock_policy=='STRICT':
   if r['label_available_at'] is None or moment(r['label_available_at'])<moment(r['decision_at']):raise ValueError('Actual label availability clocks required')
   boundary=fit_end if moment(r['decision_at'])<=moment(fit_end) else selection_end if moment(r['decision_at'])<=moment(selection_end) else None
   if boundary and moment(r['label_available_at'])>moment(boundary):raise ValueError('Label unavailable at fitting/selection boundary')
   if boundary is None:
    from datetime import datetime,timezone
    if moment(r['label_available_at'])>datetime.now(timezone.utc):raise ValueError('Evaluation label is in future')
 groups=np.asarray([0 if moment(r['decision_at'])<=moment(fit_end) else 1 if moment(r['decision_at'])<=moment(selection_end) else 2 for r in rows]);ix={g:np.where(groups==g)[0] for g in range(3)}
 if any(len(ix[g])==0 for g in ix):raise ValueError('Three nonempty chronological periods required')
 x=np.array([[r['features'][k] for k in names] for r in rows]);y=np.array([r['label'] for r in rows]);train=ix[0];sel=ix[1];test=ix[2]
 mean=x[train].mean(0);sd=x[train].std(0);sd=np.where(sd>1e-9,sd,1);z=(x-mean)/sd
 prior=float((y[train].sum()+1)/(len(train)+2));predictions={'BASE_RATE':np.full(len(rows),prior)};models={};failures={}
 pairs=list(itertools.combinations(range(len(names)),2))
 for name in ['LINEAR','INTERACTIONS']:
  a=z if name=='LINEAR' else np.column_stack([z,z*z]+[z[:,i]*z[:,j] for i,j in pairs])
  # Every scaling parameter is learned on fitting rows only.
  am=a[train].mean(0);asc=a[train].std(0);asc=np.where(asc>1e-9,asc,1);design=np.column_stack([np.ones(len(rows)),(a-am)/asc]);xt=design[train];yt=y[train]
  def loss(theta):
   eta=xt@theta;return float(np.mean(np.logaddexp(0,eta)-yt*eta)+ridge*np.sum(theta[1:]**2)),xt.T@(expit(eta)-yt)/len(yt)+np.r_[0,2*ridge*theta[1:]]
  opt=minimize(loss,np.zeros(design.shape[1]),jac=True,method='L-BFGS-B',options={'maxiter':400,'ftol':1e-12})
  if not opt.success:failures[name]=str(opt.message);continue
  predictions[name]=expit(design@opt.x);models[name]={'coefficients':opt.x.tolist(),'expansion_mean':am.tolist(),'expansion_scale':asc.tolist(),'ridge':ridge}
 # Similar pre-decision situations may disagree: retain local label dispersion.
 k=min(neighbors,len(train));nearest=[];local=np.empty(len(rows))
 for i in range(len(rows)):
  ds=np.sum((z[train]-z[i])**2,axis=1);order=np.argsort(ds,kind='stable')[:k];sample=train[order];local[i]=(y[sample].sum()+5*prior)/(k+5);nearest.append(sample)
 models['SIMILAR_CASES']={'standardized_training_features':z[train].tolist(),'training_labels':y[train].tolist(),'training_ids':[rows[i]['id'] for i in train],'neighbors':k,'prior_strength':5}
 predictions['SIMILAR_CASES']=local
 if 'LINEAR' in predictions:predictions['LINEAR_LOCAL_BLEND']=.5*predictions['LINEAR']+.5*local
 selection={n:metrics(p[sel],y[sel]) for n,p in predictions.items()};chosen=min(selection,key=lambda n:(selection[n]['brier'],n))
 packet={'domain':domain,'source_scope':source_scope,'clock_policy':clock_policy,'protocol':{'fit_end':fit_end,'selection_end':selection_end,'ridge':ridge,'neighbors':neighbors,'feature_names':names,'families':list(predictions)},'feature_hash':digest([{'id':r['id'],'at':r['decision_at'],'features':r['features']} for r in rows]),'train_standardizer':{'mean':mean.tolist(),'scale':sd.tolist()},'models':models,'training_base_rate':prior,'chosen_using_selection_only':chosen,'selection_metrics':selection,'predictions':[{'id':r['id'],'partition':int(groups[i]),'probabilities':{n:float(p[i]) for n,p in predictions.items()}} for i,r in enumerate(rows) if groups[i]!=0]}
 seal=digest(packet)
 if seal_path:
  if Path(seal_path).exists():
   if read_seal(seal_path)['sha256']!=seal:raise ValueError('Immutable experiment forecast conflict')
  else:write_once(seal_path,packet)
 diagnostics={n:metrics(p[test],y[test]) for n,p in predictions.items()};baseline=diagnostics.get('LINEAR',diagnostics['BASE_RATE']);candidate=diagnostics[chosen]
 days={r['decision_at'][:10] for i,r in enumerate(rows) if groups[i]==2};by_date={d:{'n':sum(rows[i]['decision_at'][:10]==d for i in test),'brier':float(np.mean([(predictions[chosen][i]-y[i])**2 for i in test if rows[i]['decision_at'][:10]==d]))} for d in sorted(days)}
 bins=[]
 for lo,hi in [(0,.25),(.25,.5),(.5,.75),(.75,1.00001)]:
  subset=[i for i in test if lo<=predictions[chosen][i]<hi];bins.append({'range':[lo,min(hi,1)],'n':len(subset),'mean_p':float(np.mean(predictions[chosen][subset])) if subset else None,'observed_rate':float(y[subset].mean()) if subset else None})
 # Input counterexamples are training cases, not post-event explanations injected into features.
 cases=[{'id':rows[i]['id'],'probability':float(predictions[chosen][i]),'label':int(y[i]),'brier':float((predictions[chosen][i]-y[i])**2),'similar_training_ids':[rows[j]['id'] for j in nearest[i][:5]],'neighbor_positive_fraction':float(y[nearest[i]].mean()),'neighbor_disagreement':bool(0<y[nearest[i]].mean()<1)} for i in test]
 cases.sort(key=lambda r:(-r['brier'],r['id']))
 shift=[{'feature':name,'fit_min':float(x[train,j].min()),'fit_max':float(x[train,j].max()),'evaluation_min':float(x[test,j].min()),'evaluation_max':float(x[test,j].max()),'evaluation_outside_fit_fraction':float(np.mean((x[test,j]<x[train,j].min())|(x[test,j]>x[train,j].max())))} for j,name in enumerate(names)]
 return {'feature_shift':shift,'domain':domain,'forecast_packet':packet,'forecast_seal':seal,'counts':{'fit':len(train),'selection':len(sel),'evaluation':len(test)},'diagnostics':diagnostics,'chosen':chosen,'selected_brier_difference_vs_linear':candidate['brier']-baseline['brier'],'failure_cases':cases,'by_date':by_date,'calibration':bins,'fit_failures_retained':failures,'source_scope':source_scope,'point_in_time_authenticated':False,'independent_validation':False,'automatic_promotion':False,'business_action_authorized':False,'next_hypotheses':['Does role or capacity instability explain disagreement among similar cases?','Do interaction gains survive a later untouched period and other domains?','Which missing contextual signal separates similar cases with opposite outcomes?']}


def predict(packet,features):
 """Use fitted research models on a new numeric record, with no target supplied.
 This is a research forecast, not a release decision or calibrated confidence.
 """
 names=packet['protocol']['feature_names']
 if not isinstance(features,dict) or set(features)!=set(names) or any(type(v) not in (int,float) or not math.isfinite(v) for v in features.values()):raise ValueError('Exact finite trained feature schema required')
 z=(np.array([features[k] for k in names])-np.array(packet['train_standardizer']['mean']))/np.array(packet['train_standardizer']['scale'])
 out={'BASE_RATE':packet['training_base_rate']};models=packet['models']
 for name in ['LINEAR','INTERACTIONS']:
  if name not in models:continue
  a=z if name=='LINEAR' else np.r_[z,z*z,[z[i]*z[j] for i,j in itertools.combinations(range(len(names)),2)]]
  m=models[name];v=np.r_[1,(a-np.array(m['expansion_mean']))/np.array(m['expansion_scale'])];out[name]=float(expit(v@np.array(m['coefficients'])))
 m=models['SIMILAR_CASES'];x=np.array(m['standardized_training_features']);y=np.array(m['training_labels']);neighbors=np.argsort(np.sum((x-z)**2,axis=1),kind='stable')[:m['neighbors']]
 out['SIMILAR_CASES']=float((y[neighbors].sum()+m['prior_strength']*packet['training_base_rate'])/(len(neighbors)+m['prior_strength']))
 if 'LINEAR' in out:out['LINEAR_LOCAL_BLEND']=.5*out['LINEAR']+.5*out['SIMILAR_CASES']
 return {'domain':packet['domain'],'selected_family':packet['chosen_using_selection_only'],'positive_objective_probability':out[packet['chosen_using_selection_only']],'all_family_probabilities':out,'model_status':'RESEARCH_NOT_INDEPENDENTLY_VALIDATED','automatic_action':False}
