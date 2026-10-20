"""Fixed automated fit/chronological diagnostic. Keeps every failed challenger.
Research on authorized rows only; not a live forecasting or promotion command.
"""
import numpy as np
from scipy.special import expit,logit
from scipy.optimize import minimize
from ..availability_guard import digest
from .adversarial import evaluate

def columns(rows):
 a=np.array([[r.get(k,np.nan) for k in ('p_long','p_recent','p_param','history_n','role_recent_mean','role_recent_sd')] for r in rows],float)
 lo,re,pa,n,mu,sd=a.T;c=np.clip((lo+pa)/2,.01,.99);reg=logit(np.clip(re,.01,.99))-logit(np.clip(lo,.01,.99));vol=np.divide(sd,mu,out=np.full_like(mu,np.nan),where=mu>0);vol=np.where(np.isfinite(vol)&(sd>=0),np.minimum(vol,2),np.nan)
 return np.column_stack([logit(c),reg,np.log1p(np.maximum(n,0)),vol,reg*vol]),c

def run(rows,labels,*,selection_end,protected=False):
 if protected or any(r.get('protected',False) for r in rows):raise ValueError('Protected research data cannot be opened by experiment runner')
 if len(rows)!=len(labels) or not rows:raise ValueError('Matched nonempty data required')
 # Dates here are deliberately exact ISO calendar dates, not arbitrary timestamps.
 from datetime import date
 if len(selection_end)!=10 or date.fromisoformat(selection_end).isoformat()!=selection_end:raise ValueError('Exact ISO selection cutoff required')
 for r in rows:
  for field in ('p_long','p_recent','p_param'):
   value=r.get(field)
   if type(value) not in (int,float) or not np.isfinite(value) or not 0<=value<=1:raise ValueError('Invalid model probability input')
 for r in rows:
  if len(r['date'])!=10 or date.fromisoformat(r['date']).isoformat()!=r['date']:raise ValueError('Exact ISO calendar dates required')
 x,base=columns(rows);y=np.asarray(labels,float);d=np.asarray([r['date'] for r in rows]);sp=np.asarray([r['sport'] for r in rows]);train=d<=selection_end;test=~train
 if set(r['event_id'] for i,r in enumerate(rows) if train[i])&set(r['event_id'] for i,r in enumerate(rows) if test[i]):raise ValueError('Event identity overlaps training/evaluation')
 if not train.any() or not test.any() or not np.all(np.isin(y,[0,1])):raise ValueError('Chronological observed training/evaluation required')
 median=np.nanmedian(x[train],axis=0);median=np.where(np.isfinite(median),median,0);missing=~np.isfinite(x);xx=np.where(missing,median,x);xx=np.column_stack([xx,missing.astype(float)]);mu=xx[train].mean(axis=0);scale=xx[train].std(axis=0);scale=np.where(scale>1e-10,scale,1);z=(xx-mu)/scale
 # Four fixed families; no test-date hyperparameter selection or probability gate.
 families={'CALIBRATED_CONSENSUS':[0],'REGIME_DISPLACEMENT':[0,1,2,6],'ROLE_VOLATILITY':[0,3,8],'REGIME_X_ROLE':[0,1,2,3,4,6,8,9]};results={};all_models={};all_predictions={}
 counts={};
 for i,r in enumerate(rows):
  if train[i]:counts[r['event_id']]=counts.get(r['event_id'],0)+1
 weights=np.array([1/counts[r['event_id']] if train[i] else 1. for i,r in enumerate(rows)]);wt=weights[train];wt/=wt.sum()
 for name,ix in families.items():
  tr=z[train][:,ix]
  def loss(theta):
   eta=theta[0]+tr@theta[1:];p=expit(eta);res=wt*(p-y[train]);return float(np.sum(wt*(np.logaddexp(0,eta)-y[train]*eta))+.005*np.sum(theta[1:]**2)),np.r_[res.sum(),tr.T@res+.01*theta[1:]]
  opt=minimize(loss,np.zeros(1+len(ix)),jac=True,method='L-BFGS-B',options={'maxiter':300})
  if not opt.success:
   results[name]={'status':'FIT_FAILED_RETAINED','message':str(opt.message)};continue
  model={'columns':ix,'coef':opt.x[1:].tolist(),'intercept':float(opt.x[0]),'median':median.tolist(),'mean':mu.tolist(),'scale':scale.tolist(),'fitted_through':selection_end,'training_rows':int(train.sum())};all_models[name]=model
  # Model sealed before constructing later-period predictions.
  model_seal=digest(model);p=expit(opt.x[0]+z[test][:,ix]@opt.x[1:]);all_predictions[name]=p
  review=evaluate(p,base[test],y[test],d[test],sp[test],selection_end=selection_end)
  review.update(model_seal=model_seal,status='EXPLORATORY_RETAINED',market_agreement_required=False);results[name]=review
 return {'models':all_models,'results':results,'prediction_arrays':{k:v.tolist() for k,v in all_predictions.items()},'evaluation_dates':d[test].tolist(),'evaluation_labels':y[test].tolist(),'baseline_predictions':base[test].tolist(),'training_rows':int(train.sum()),'evaluation_rows':int(test.sum()),'research_only':True,'independent_confirmation':False,'automatic_promotion':False,'limits':['Previously inspected source snapshots','Calendar-date ordering does not verify contemporaneous source publication','Cross-sport transfer not established by pooled improvement']}
