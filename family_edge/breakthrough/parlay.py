"""3–10-leg scenario research. Preserves joint rows; no independence shortcut.
Historical matched templates are descriptive; simulation assumptions stay explicit.
"""
import itertools,math
import numpy as np

def analyze(legs,joint_outcomes,*,cluster_ids,scenario_provenance,payout_decimal=None,quote_kind=None,weights=None,seed=1401,draws=500):
 k=len(legs)
 if not 3<=k<=10:raise ValueError('Research tickets require3–10legs')
 if len(set(legs))!=k:raise ValueError('Duplicate exact legs')
 x=np.asarray(joint_outcomes,float);clusters=np.asarray(cluster_ids)
 if x.ndim!=2 or x.shape[1]!=k or len(clusters)!=len(x):raise ValueError('Joint scenario rows/cluster identities must match legs')
 if scenario_provenance not in ('OBSERVED_MATCHED_TEMPLATE','SIMULATION_ASSUMPTION'):raise ValueError('Explicit scenario provenance required')
 if weights is None:w=np.ones(len(x))
 else:w=np.asarray(weights,float)
 if w.shape!=(len(x),) or np.any(~np.isfinite(w)) or np.any(w<0) or not w.sum()>0:raise ValueError('Nonnegative finite scenario weights required')
 if np.any(np.isinf(x)) or np.any(np.isfinite(x)&~np.isin(x,[0,1])):raise ValueError('Binary outcomes or missing only')
 total_weight=w.sum();original_weights=w/total_weight
 known_wins=np.all(x==1,axis=1);could_win=~np.any(x==0,axis=1)
 lower=float(original_weights@known_wins);upper=float(original_weights@could_win)
 good=np.all(np.isfinite(x),axis=1)&(w>0);unknown=int((~good).sum());missing_mass=float(original_weights[~good].sum());x=x[good];w=w[good];clusters=clusters[good]
 if not len(x):return {'status':'NO_COMPLETE_JOINT_SCENARIOS','scenario_rows':0,'ungraded_joint_rows':unknown,'joint_probability':None,'identified_joint_probability_bounds':[lower,upper],'missing_weight_mass':missing_mass,'actionable':False}
 w=w/w.sum();m=np.clip(w@x,0,1);allwin=np.prod(x,axis=1);joint=float(np.clip(w@allwin,0,1));ind=float(np.clip(np.prod(m),0,1));unique=np.unique(clusters)
 rng=np.random.default_rng(seed);vals=[]
 if len(unique)>=2:
  sums=np.array([np.sum(w[clusters==g]*allwin[clusters==g]) for g in unique]);mass=np.array([w[clusters==g].sum() for g in unique]);sample=rng.integers(0,len(unique),(draws,len(unique)));vals=sums[sample].sum(axis=1)/mass[sample].sum(axis=1)
 covariance=(x-m).T@(w[:,None]*(x-m));sd=np.sqrt(np.maximum(np.diag(covariance),0));sd=np.where(sd<1e-12,0,sd);den=sd[:,None]*sd[None,:];corr=np.divide(covariance,den,out=np.full_like(covariance,np.nan),where=den>0)
 sole=[]
 for i,leg in enumerate(legs):
  other=np.prod(np.delete(x,i,axis=1),axis=1);only=float(w@(other*(1-x[:,i])));sole.append({'leg':leg,'marginal_win':float(m[i]),'sole_failure_mass':only,'joint_if_removed':float(np.clip(w@other,0,1)),'change_in_joint_if_removed':max(0.,float(np.clip(w@other,0,1))-joint),'expected_value_if_removed':None,'removal_quote_missing':True})
 payout=None
 if payout_decimal is not None:
  if not isinstance(payout_decimal,(int,float)) or not math.isfinite(payout_decimal) or payout_decimal<=1 or quote_kind not in ('AUTHENTICATED_QUOTE','SYNTHETIC_ASSUMPTION'):raise ValueError('Valid full-ticket decimal payout and explicit quote provenance required')
  payout={'decimal':float(payout_decimal),'kind':quote_kind,'expected_net_per_unit':joint*payout_decimal-1 if missing_mass==0 else None,'complete_case_expected_net':joint*payout_decimal-1,'identified_expected_net_bounds':[lower*payout_decimal-1,upper*payout_decimal-1],'break_even_joint_probability':1/payout_decimal,'not_profit_evidence':True}
 return {'status':'RESEARCH_ONLY','legs':legs,'scenario_provenance':scenario_provenance,'scenario_rows':len(x),'ungraded_joint_rows':unknown,'clusters':len(unique),'marginal_probabilities':m.tolist(),'joint_probability':joint,'joint_estimand':'complete-case scenario frequency; not a calibrated current-ticket probability','identified_joint_probability_bounds':[lower,upper],'missing_weight_mass':missing_mass,'independence_product_diagnostic':ind,'joint_minus_independence':joint-ind,'cluster_bootstrap_interval95':np.quantile(vals,[.025,.975]).tolist() if len(vals) else None,'interval_interpretation':'DESCRIPTIVE_RESAMPLING_NOT_CERTIFIED_CONFIDENCE','boundary_insufficient_for_tail_certainty':joint in (0.,1.),'independent_clusters_insufficient':len(unique)<2,'pair_correlations':[[None if not np.isfinite(v) else float(v) for v in row] for row in corr],'probability_two_or_more_fail':float(w@((k-x.sum(axis=1))>=2)),'leave_one_out':sole,'payout':payout,'actionable':False,'wager_authorized':False,'limitations':['Matched historical templates are not exact current-ticket probabilities','Joint scenario model can be misspecified','No automatic quote for removing/replacing a leg','Missing scenarios excluded with counts; selection bias possible']}

def compare_replacement(legs,joint_outcomes,remove_index,replacement_id,replacement_outcomes,**kwargs):
 if replacement_id in legs:raise ValueError('Replacement duplicates another leg')
 original=analyze(legs,joint_outcomes,**kwargs);x=np.asarray(joint_outcomes,float).copy();replacement=np.asarray(replacement_outcomes,float)
 if replacement.shape!=(len(x),):raise ValueError('Replacement must preserve joint scenario-row alignment')
 x[:,remove_index]=replacement;changed=list(legs);changed[remove_index]=replacement_id
 # Original ticket quote cannot be silently reused for a changed contract.
 newkw=dict(kwargs);newkw.pop('payout_decimal',None);newkw.pop('quote_kind',None)
 replaced=analyze(changed,x,**newkw)
 return {'original':original,'replaced':replaced,'replacement_quote_missing':True,'research_only':True}

def research_frontier(candidate_ids,joint_outcomes,*,cluster_ids,scenario_provenance,payouts=None,min_legs=3,max_legs=10,max_evaluations=512):
 """Bounded combination search, preserving payouts/uncertainty as separate axes.
 No search result authorizes wagering or claims global optimality when truncated.
 """
 if not 3<=min_legs<=max_legs<=10:raise ValueError('Leg search bounds3–10')
 if len(candidate_ids)!=len(set(candidate_ids)):raise ValueError('Duplicate candidate identities')
 x=np.asarray(joint_outcomes,float)
 if x.ndim!=2 or x.shape[1]!=len(candidate_ids):raise ValueError('Candidate/scenario columns mismatch')
 payouts=payouts or {};results=[];total=sum(math.comb(len(candidate_ids),k) for k in range(min_legs,min(max_legs,len(candidate_ids))+1));done=0
 for k in range(min_legs,min(max_legs,len(candidate_ids))+1):
  for ix in itertools.combinations(range(len(candidate_ids)),k):
   if done>=max_evaluations:break
   ids=[candidate_ids[i] for i in ix];key='|'.join(sorted(ids));quote=payouts.get(key,{});result=analyze(ids,x[:,ix],cluster_ids=cluster_ids,scenario_provenance=scenario_provenance,payout_decimal=quote.get('decimal'),quote_kind=quote.get('kind'),draws=100);results.append(result);done+=1
  if done>=max_evaluations:break
 frontier=[]
 for i,a in enumerate(results):
  if a.get('joint_probability') is None:continue
  # Missing prices do not become invented EV. Compare within price-coverage groups.
  def axes(z):
   ev=z['payout']['identified_expected_net_bounds'][0] if z.get('payout') else None;lo,hi=z['identified_joint_probability_bounds'];return [lo,ev,-(hi-lo)]
  aa=axes(a);dominated=False
  for j,b in enumerate(results):
   if i==j or b.get('joint_probability') is None:continue
   bb=axes(b)
   if (aa[1] is None)!=(bb[1] is None):continue
   av=[v for v in aa if v is not None];bv=[v for v in bb if v is not None]
   if all(x>=y for x,y in zip(bv,av)) and any(x>y for x,y in zip(bv,av)):dominated=True;break
  if not dominated:frontier.append(i)
 return {'tested_combinations':done,'possible_combinations':total,'search_truncated':done<total,'pareto_indices':frontier,'analyses':results,'objectives':['joint_success','explicit_quote_expected_value','missing-scenario_uncertainty'],'global_optimality_claim':False,'actionable':False}
