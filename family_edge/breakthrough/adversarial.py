"""Jonny's adversarial diagnostics, reported to Bill validation; no authority impersonation."""
import numpy as np
from datetime import datetime,date,time,timezone
from scipy.stats import rankdata
from ..availability_guard import digest,moment

def evaluate(predictions,baseline,labels,dates,sports,*,selection_end,protected=False,independently_witnessed=False,seed=1401):
 if protected:raise ValueError('Protected holdout requires separate explicit authorization')
 p=np.asarray(predictions,float);b=np.asarray(baseline,float);y=np.asarray(labels,float);d=np.asarray(dates);sp=np.asarray(sports)
 if not(len(p)==len(b)==len(y)==len(d)==len(sp)) or not len(p):raise ValueError('Matched nonempty predictions/outcomes required')
 if not np.all(np.isfinite(p)) or not np.all(np.isfinite(b)) or np.any((p<0)|(p>1)) or np.any((b<0)|(b>1)):raise ValueError('Valid probabilities required')
 if not np.all(np.isin(y,[0,1])):raise ValueError('Only observed binary labels; unknowns separate')
 def instant(value,end=False):
  value=str(value)
  if len(value)==10:
   return datetime.combine(date.fromisoformat(value),time.max if end else time.min,tzinfo=timezone.utc)
  return moment(value).astimezone(timezone.utc)
 boundary=instant(selection_end,True);stamps=[instant(t) for t in d]
 if any(t<=boundary for t in stamps):raise ValueError('Evaluation must be chronologically after selection')
 d=np.asarray([t.date().isoformat() for t in stamps])
 def metrics(pp,yy):
  positive=int(yy.sum());negative=len(yy)-positive
  auc=float((rankdata(pp,method='average')[yy==1].sum()-positive*(positive+1)/2)/(positive*negative)) if positive and negative else None
  return {'n':len(yy),'auc':auc,'brier':float(np.mean((pp-yy)**2)),'log_loss':float(-np.mean(yy*np.log(np.clip(pp,1e-12,1))+(1-yy)*np.log(np.clip(1-pp,1e-12,1))))}
 rng=np.random.default_rng(seed);permuted=y.copy()
 for day in sorted(set(d)):
  ix=np.where(d==day)[0];permuted[ix]=rng.permutation(y[ix])
 unique,inv=np.unique(d,return_inverse=True);diff=(b-y)**2-(p-y)**2;sums=np.bincount(inv,weights=diff);counts=np.bincount(inv);sample=rng.integers(0,len(unique),(500,len(unique)));boot=sums[sample].sum(axis=1)/counts[sample].sum(axis=1)
 bysport={str(s):{'candidate':metrics(p[sp==s],y[sp==s]),'baseline':metrics(b[sp==s],y[sp==s])} for s in sorted(set(sp))}
 perdate={str(t):{'candidate':metrics(p[d==t],y[d==t]),'baseline':metrics(b[d==t],y[d==t])} for t in unique}
 calibration=[]
 for lo,hi in [(0,.5),(.5,.7),(.7,.9),(.9,1.0001)]:
  mask=(p>=lo)&(p<hi);calibration.append({'range':[lo,min(hi,1)],'n':int(mask.sum()),'mean_probability':float(p[mask].mean()) if mask.any() else None,'observed':float(y[mask].mean()) if mask.any() else None})
 return {'review_owner':'JONNY_RED_TEAM','validation_owner':'BILL','candidate':metrics(p,y),'baseline':metrics(b,y),'brier_improvement':float(diff.mean()),'date_block_interval95':np.quantile(boot,[.025,.975]).tolist() if len(unique)>=2 else None,'date_blocks':len(unique),'interval_interpretation':'DESCRIPTIVE_RESAMPLE_NOT_CERTIFIED_CONFIDENCE','insufficient_date_blocks':len(unique)<2,'calibration':calibration,'by_sport':bysport,'by_date':perdate,'negative_controls':{'permutation_changed_rows':int((permuted!=y).sum()),'permutation_changed_dates':sum(bool(np.any(permuted[d==t]!=y[d==t])) for t in unique),'within_date_shuffled_labels':metrics(p,permuted),'inverted_forecast':metrics(1-p,y)},'independent_confirmation':False,'caller_claimed_witnessed':bool(independently_witnessed),'status':'AWAITING_INDEPENDENT_REVIEW','automatic_promotion':False,'limitations':['Permutation changes dependence; diagnostic only','Repeated subjects and reused source revisions may remain','Chronology check alone is not untouched validation']}

def challenge_record(record):
 issues=[]
 if not record.get('contradicting_evidence'):issues.append('SEEK_COUNTEREXAMPLES')
 if not record.get('out_of_sample_results'):issues.append('NO_OUT_OF_SAMPLE_RESULT')
 if record.get('status')=='INDEPENDENTLY_VALIDATED' and not record.get('independent_receipt'):issues.append('UNVERIFIED_INDEPENDENT_VALIDATION_CLAIM')
 if record.get('data_availability',{}).get('missing'):issues.append('MISSING_REQUIRED_DATA')
 return {'owner':'JONNY_RED_TEAM','hypothesis_id':record['id'],'issues':issues,'research_may_continue':True,'promotion_supported':not issues,'human_approval':False}
