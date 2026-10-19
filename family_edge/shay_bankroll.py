"""SHAY CB2: fixed-policy seven-day simulation over complete joint scenario paths.
Scenario probabilities are conditional on supplied evidence/assumptions, not truth.
No automatic wagers or model promotion. Decimal payouts already include book margin.
"""
import math,itertools
import numpy as np
from .availability_guard import moment,digest,_bytes,assess_availability


def number(x,name,low=0,high=float('inf')):
 if type(x) not in (int,float) or not math.isfinite(x) or not low<=x<=high:raise ValueError(name+' out of range')
 return float(x)


def validate_policy(p):
 fields={'id','stake_fraction','reserve_fraction','daily_stop_loss_fraction','profit_lock_fraction','daily_exposure_fraction','max_tickets_per_wave','minimum_stake','fee_rate','fixed_fee','minimum_expected_net'}
 if set(p)!=fields:raise ValueError('Exact policy schema required')
 if not isinstance(p['id'],str) or not p['id']:raise ValueError('Policy identity required')
 for k in ['stake_fraction','reserve_fraction','daily_stop_loss_fraction','profit_lock_fraction','daily_exposure_fraction','fee_rate']:number(p[k],k,0,1)
 for k in ['minimum_stake','fixed_fee']:number(p[k],k)
 number(p['minimum_expected_net'],'minimum_expected_net',-1,1000)
 if type(p['max_tickets_per_wave']) is not int or not 1<=p['max_tickets_per_wave']<=100:raise ValueError('Bounded per-wave ticket count required')
 if p['minimum_stake']<=0:raise ValueError('Minimum stake must be positive')
 return p


def validate_schedule(schedule,k):
 if not isinstance(schedule,list) or len(schedule)!=7:raise ValueError('Exactly seven daily schedules required')
 ids=set()
 for day in schedule:
  if not isinstance(day,list):raise ValueError('Day contains ordered settlement waves')
  previous=None
  for wave in day:
   if set(wave)!={'opens_at','settles_at','tickets'} or moment(wave['opens_at'])>=moment(wave['settles_at']):raise ValueError('Explicit valid wave times required')
   if previous is not None and moment(wave['opens_at'])<previous:raise ValueError('Prior wave must settle before new allocation')
   previous=moment(wave['settles_at'])
   if not isinstance(wave['tickets'],list):raise ValueError('Explicit ticket list required')
   for t in wave['tickets']:
    if set(t)!={'id','legs','decimal_odds','quote_kind','quote_at'}:raise ValueError('Exact ticket quote schema required')
    if not isinstance(t['id'],str) or not t['id'] or t['id'] in ids:raise ValueError('Unique ticket identity required')
    ids.add(t['id']);legs=t['legs']
    if not isinstance(legs,list) or not 1<=len(legs)<=10 or len(set(legs))!=len(legs) or any(type(i) is not int or not 0<=i<k for i in legs):raise ValueError('Singles or2–10 unique valid legs required')
    number(t['decimal_odds'],'Full-ticket payout',1.000000001,1e9)
    if t['quote_kind'] not in {'SYNTHETIC_ASSUMPTION','SOURCE_LINKED_BOOK_QUOTE'}:raise ValueError('Explicit quote provenance required')
    if moment(t['quote_at'])>moment(wave['opens_at']):raise ValueError('Quote lookahead')
 # Calendar dates and cross-day waves must remain chronological.
 waves=[w for day in schedule for w in day]
 if any(moment(a['settles_at'])>moment(b['opens_at']) for a,b in zip(waves,waves[1:])):raise ValueError('Cross-day overlap or reversed time')
 dates=[{moment(w['opens_at']).date() for w in day} for day in schedule]
 if any(len(s)>1 for s in dates):raise ValueError('Each daily schedule has one date')
 nonempty=[next(iter(s)) for s in dates if s]
 if nonempty!=sorted(set(nonempty)):raise ValueError('Distinct chronological daily dates required')
 dated=[(i,next(iter(s))) for i,s in enumerate(dates) if s]
 if dated and any((day-dated[0][1]).days!=i-dated[0][0] for i,day in dated):raise ValueError('Schedule must span seven consecutive calendar days')
 return schedule


def ticket_probability(paths,day,ticket):
 return float(np.all(paths[:,day,ticket['legs']]==1,axis=1).mean())


def simulate(schedule, probability_paths, outcome_paths, policy, *, starting_bankroll=300, milestones=(500,1000,10000,100000),provenance='SIMULATION_ASSUMPTION',save_paths=False, initial_state=None):
 p=validate_policy(policy);start=number(starting_bankroll,'Starting bankroll',.01);milestones=[number(x,'Milestone',.01) for x in milestones]
 if initial_state is not None:
  if set(initial_state)!={'bankroll','locked_profit','day_start','daily_spent'}:raise ValueError('Exact settled bankroll state required')
  for key in initial_state:number(initial_state[key],key)
  if initial_state['bankroll']!=start or initial_state['locked_profit']>start:raise ValueError('State bankroll/locked reserve mismatch')
 model=np.asarray(probability_paths);out=np.asarray(outcome_paths)
 for a in (model,out):
  if a.ndim!=3 or a.shape[1]!=7 or not len(a) or not np.isin(a,[0,1]).all():raise ValueError('Complete binary joint seven-day paths required; voids need explicit repriced payouts')
 if model.shape[2]!=out.shape[2]:raise ValueError('Shared leg schema required')
 if provenance not in {'SIMULATION_ASSUMPTION','RETAINED_JOINT_MODEL'}:raise ValueError('Explicit probability provenance required')
 validate_schedule(schedule,out.shape[2]);n=len(out);bank=np.full(n,start);locked=np.full(n,initial_state['locked_profit'] if initial_state else 0.);high=bank.copy();drawdown=np.zeros(n);longest=np.zeros(n,int);streak=np.zeros(n,int);recovery=np.zeros(n,int);max_recovery=np.zeros(n,int);ever={x:bank>=x for x in milestones};daily=[];tracks=[bank.copy()];settlement_records=[]
 for d,day in enumerate(schedule):
  daystart=np.full(n,initial_state['day_start']) if d==0 and initial_state else bank.copy();reserve=np.maximum(locked,p['reserve_fraction']*daystart);spent=np.full(n,initial_state['daily_spent'] if d==0 and initial_state else 0.);halt=np.zeros(n,bool);day_wins=np.zeros(n);day_losses=np.zeros(n);initial_available=np.maximum(0,bank-reserve);plans=[];expected_wins=np.zeros(n);expected_losses=np.zeros(n)
  for wave in day:
   candidates=[]
   for t in wave['tickets']:
    q=ticket_probability(model,d,t);ev=q*t['decimal_odds']-1-p['fee_rate']
    if ev>=p['minimum_expected_net']:candidates.append((ev,t['id'],t,q))
   candidates.sort(key=lambda x:(-x[0],x[1]));selected=candidates[:p['max_tickets_per_wave']]
   halt|=bank<=daystart*(1-p['daily_stop_loss_fraction'])
   remaining=np.maximum(0,p['daily_exposure_fraction']*daystart-spent)
   available=np.minimum(np.minimum(np.maximum(0,bank-reserve),remaining),np.maximum(0,bank-daystart*(1-p['daily_stop_loss_fraction'])))
   # All wave stakes are committed before observing any wave outcomes.
   stake=np.minimum(p['stake_fraction']*bank, np.maximum(0,available-len(selected)*p['fixed_fee'])/(max(1,len(selected))*(1+p['fee_rate'])))
   stake=np.where((stake>=p['minimum_stake'])&~halt,stake,0)
   delta=np.zeros(n)
   for _,_,t,q in selected:
    s=stake.copy();fee=np.where(s>0,s*p['fee_rate']+p['fixed_fee'],0)
    # Fixed costs can eliminate an otherwise positive expected wager.
    s=np.where(s*(q*t['decimal_odds']-1-p['fee_rate'])-np.where(s>0,p['fixed_fee'],0)>=0,s,0);fee=np.where(s>0,s*p['fee_rate']+p['fixed_fee'],0)
    wins=np.all(out[:,d,t['legs']]==1,axis=1);active=s>0;profit=s*(wins*t['decimal_odds']-1)-fee;delta+=profit;spent+=s+fee
    day_wins+=active&wins;day_losses+=active&~wins;expected_wins+=active*q;expected_losses+=active*(1-q)
    streak=np.where(active,np.where(wins,0,streak+1),streak);longest=np.maximum(longest,streak)
    plans.append({'ticket_id':t['id'],'legs':t['legs'],'decimal_odds':t['decimal_odds'],'quote_kind':t['quote_kind'],'joint_probability_conditional_on_inputs':q,'independence_product_not_used':True,'stake_p05_median_p95':np.quantile(s,[.05,.5,.95]).tolist(),'expected_net_median':float(np.median(s*(q*t['decimal_odds']-1)-fee))})
   bank=np.maximum(0,bank+delta);high=np.maximum(high,bank);drawdown=np.maximum(drawdown,(high-bank)/high)
   for m in milestones:ever[m]|=bank>=m
  profit=np.maximum(0,bank-daystart);locked=np.minimum(bank,locked+p['profit_lock_fraction']*profit)
  recovery=np.where(bank<high-1e-9,recovery+1,0);max_recovery=np.maximum(max_recovery,recovery)
  daily.append({'day':d+1,'starting_bankroll_p05_median_p95':np.quantile(daystart,[.05,.5,.95]).tolist(),'available_capital_p05_median_p95':np.quantile(initial_available,[.05,.5,.95]).tolist(),'wagers':plans,'expected_wins_mean':float(expected_wins.mean()),'expected_losses_mean':float(expected_losses.mean()),'realized_simulated_wins_mean':float(day_wins.mean()),'realized_simulated_losses_mean':float(day_losses.mean()),'ending_bankroll_p05_median_p95':np.quantile(bank,[.05,.5,.95]).tolist(),'ending_bankroll_mean':float(bank.mean()),'minimum_simulated_ending_bankroll':float(bank.min()),'milestones_end_of_day':{str(m):float((bank>=m).mean()) for m in milestones},'locked_profit_median':float(np.median(locked))});tracks.append(bank.copy())
 result={'engine':'SHAY_CB2_V1','policy':p,'probability_provenance':provenance,'scenarios':n,'starting_bankroll':start,'ending_bankroll_min_p05_median_p95_max':[float(bank.min()),*np.quantile(bank,[.05,.5,.95]).tolist(),float(bank.max())],'maximum_drawdown_p50_p95':np.quantile(drawdown,[.5,.95]).tolist(),'loss_streak_p50_p95':np.quantile(longest,[.5,.95]).tolist(),'underwater_days_p50_p95':np.quantile(max_recovery,[.5,.95]).tolist(),'below_start_probability':float((bank<start).mean()),'economic_ruin_probability':float((bank<p['minimum_stake']).mean()),'unable_to_place_minimum_stake_probability':float((bank-np.maximum(locked,p['reserve_fraction']*bank)<p['minimum_stake']).mean()),'milestones_ever':{str(m):{'probability':float(ever[m].mean()),'hits':int(ever[m].sum()),'zero_hit_mc_upper_95_if_independent_paths':float(1-.05**(1/n)) if not ever[m].any() else None} for m in milestones},'daily':daily,'worst_case':'Minimum shown is among sampled paths, not an exhaustive mathematical worst case. Loss exposure is capped before each wave; prior gains can be lost.','median_is_not_mode':True,'book_margin':'Already embedded in quoted decimal payouts; not subtracted twice.','uncertainty':'Conditional empirical scenario probabilities; model misspecification is not Monte Carlo sampling error.','automatic_wagering':False,'independently_validated':False}
 if save_paths:result['bankroll_paths']=np.asarray(tracks).T.tolist()
 return result


def compare_policies(schedule,probability_paths,selection_paths,evaluation_paths,policies,*,target=100000,starting_bankroll=300):
 """Choose on separate selection scenarios; evaluate fixed choice without reselection."""
 selection=[simulate(schedule,probability_paths,selection_paths,p,starting_bankroll=starting_bankroll,milestones=[target]) for p in policies]
 if not selection:raise ValueError('Nonempty predeclared policies required')
 # Primary target hits; tie by median then smaller drawdown, frozen before eval.
 idx=max(range(len(selection)),key=lambda i:(selection[i]['milestones_ever'][str(float(target))]['probability'],selection[i]['ending_bankroll_min_p05_median_p95_max'][2],-selection[i]['maximum_drawdown_p50_p95'][1]))
 evaluated=[simulate(schedule,probability_paths,evaluation_paths,p,starting_bankroll=starting_bankroll,milestones=[500,1000,10000,target]) for p in policies]
 return {'selection_objective':'Target probability, then median, then lower95th-percentile drawdown','selected_policy_id':policies[idx]['id'],'selection_results':selection,'evaluation_results':evaluated,'selected_evaluation':evaluated[idx],'optimality':'Best within supplied finite policy grid under supplied scenarios only','parameter_selection_is_not_independent_real_world_validation':True}


def historical_windows(days,policy,*,evidence_root,starting_bankroll=300):
 """Actual settled-multiplier ledger; full-ticket void repricing must be supplied.
Strict input gate rejects late-captured odds/model information. No filling gaps.
"""
 from datetime import date,timedelta
 if not isinstance(days,list):raise ValueError('Chronological daily ledger required')
 checked=[]
 for day in days:
  if set(day)!={'date','protected','wagers'} or day['protected'] is not False:raise ValueError('Explicit unprotected daily ledger required')
  date.fromisoformat(day['date']);rows=[]
  for w in day['wagers']:
   fields={'id','legs','quoted_decimal_odds','settled_multiplier','probability','forecast_at','placed_at','starts_at','settled_at','quote_at','quote_source','forecast_source','settlement_source','availability_rows'}
   if set(w)!=fields:raise ValueError('Exact historical wager ledger required')
   if type(w['legs']) is not int or not 1<=w['legs']<=10:raise ValueError('Singles or2–10leg historical tickets')
   if not isinstance(w['availability_rows'],list) or len(w['availability_rows'])!=w['legs'] or any(assess_availability(row,w['placed_at'],evidence_root)['status']!='PASS_AVAILABILITY_ONLY' for row in w['availability_rows']):raise ValueError('Historical critical availability evidence unresolved')
   odds=number(w['quoted_decimal_odds'],'Full-ticket price',1.00000001);number(w['settled_multiplier'],'Actual settled payout',0,odds)
   number(w['probability'],'Retained probability',0,1)
   if not moment(w['quote_at'])<=moment(w['placed_at'])<moment(w['starts_at'])<=moment(w['settled_at']) or moment(w['forecast_at'])>moment(w['placed_at']):raise ValueError('Historical lookahead or settlement sequence')
   for kind in ['quote_source','forecast_source','settlement_source']:
    s=w[kind]
    if set(s)!={'published_at','retrieved_at','raw_path','raw_sha256'}:raise ValueError('Historical evidence clocks and bytes required')
    _bytes(evidence_root,s['raw_path'],s['raw_sha256'])
    limit=(w['forecast_at'] if kind=='forecast_source' else w['placed_at']) if kind!='settlement_source' else s['retrieved_at']
    if not moment(s['published_at'])<=moment(s['retrieved_at'])<=moment(limit):raise ValueError('Historical source not available at decision')
    if kind=='forecast_source' and moment(s['retrieved_at'])>moment(w['forecast_at']):raise ValueError('Forecast source postdates forecast')
    if kind=='settlement_source' and moment(s['published_at'])<moment(w['settled_at']):raise ValueError('Settlement source too early')
   if moment(w['placed_at']).date().isoformat()!=day['date']:raise ValueError('Wager day mismatch (UTC ledger convention)')
   rows.append(w)
  rows.sort(key=lambda w:(moment(w['placed_at']),w['id']))
  if len({w['id'] for w in rows})!=len(rows) or any(moment(a['settled_at'])>moment(b['placed_at']) for a,b in zip(rows,rows[1:])):raise ValueError('Historical serial ledger cannot reuse unsettled capital')
  checked.append({'date':day['date'],'wagers':rows})
 if [x['date'] for x in checked]!=sorted(set(x['date'] for x in checked)):raise ValueError('Unique chronological daily ledger required')
 all_wagers=[w for day in checked for w in day['wagers']]
 if any(moment(a['settled_at'])>moment(b['placed_at']) for a,b in zip(all_wagers,all_wagers[1:])):raise ValueError('Unsettled capital crosses daily ledger boundary')
 p=validate_policy(policy);number(starting_bankroll,'Starting bankroll',.01);results=[]
 for start in range(max(0,len(checked)-6)):
  block=checked[start:start+7]
  if any(date.fromisoformat(b['date'])-date.fromisoformat(a['date'])!=timedelta(days=1) for a,b in zip(block,block[1:])):continue
  bank=float(starting_bankroll);locked=0.;peak=bank;dd=0.;hits={x:False for x in [500,1000,10000,100000]};daily=[];pred=[]
  for day in block:
   ds=bank;spent=0.;reserve=max(locked,p['reserve_fraction']*ds)
   for w in day['wagers']:
    if bank<=ds*(1-p['daily_stop_loss_fraction']):break
    ev=w['probability']*w['quoted_decimal_odds']-1-p['fee_rate']
    if ev<p['minimum_expected_net']:continue
    available=min(max(0,bank-reserve),max(0,p['daily_exposure_fraction']*ds-spent),max(0,bank-ds*(1-p['daily_stop_loss_fraction'])));stake=min(bank*p['stake_fraction'],max(0,available-p['fixed_fee'])/(1+p['fee_rate']))
    if stake<p['minimum_stake'] or stake*ev<p['fixed_fee']:continue
    fee=stake*p['fee_rate']+p['fixed_fee'];spent+=stake+fee;bank+=stake*(w['settled_multiplier']-1)-fee;peak=max(peak,bank);dd=max(dd,(peak-bank)/peak)
    if w['settled_multiplier'] in (0,w['quoted_decimal_odds']):pred.append((w['probability'],int(w['settled_multiplier']>0)))
    for m in hits:hits[m]|=bank>=m
   locked=min(bank,locked+p['profit_lock_fraction']*max(0,bank-ds));daily.append(bank)
  results.append({'start':block[0]['date'],'end':block[-1]['date'],'ending_bankroll':bank,'maximum_drawdown':dd,'milestones':hits,'daily':daily,'brier':sum((q-y)**2 for q,y in pred)/len(pred) if pred else None,'graded_tickets':len(pred)})
 calibration=[]
 observations=[(w['probability'],int(w['settled_multiplier']>0)) for day in checked for w in day['wagers'] if w['settled_multiplier'] in (0,w['quoted_decimal_odds'])]
 for lo in np.arange(0,1,.1):
  group=[(q,y) for q,y in observations if min(9,int(q*10))==int(round(lo*10))]
  if group:calibration.append({'lower':float(lo),'count':len(group),'mean_forecast':sum(q for q,y in group)/len(group),'observed_win_rate':sum(y for q,y in group)/len(group)})
 qualified=sum(any(day['wagers'] for day in checked if r['start']<=day['date']<=r['end']) for r in results)
 return {'historical_windows':len(results),'source_populated_windows':qualified,'acceptance_100_windows':qualified>=100,'windows':results,'ending_bankroll_p05_median_p95':np.quantile([r['ending_bankroll'] for r in results],[.05,.5,.95]).tolist() if results else None,'empirical_milestone_frequencies':{str(m):sum(r['milestones'][m] for r in results)/len(results) if results else None for m in [500,1000,10000,100000]},'calibration_unique_ledger_tickets':calibration,'calibration_ticket_count':len(observations),'overlapping_windows_are_not_independent':True,'source_metadata_is_attested_not_publisher_authentication':True,'no_global_optimality_claim':True}


def settle_and_recalculate(state,settlement,policy,schedule,probability_paths,outcome_paths):
 """Explicit serial settlement; recomputes future paths preserving today's caps.
 Caller supplies newly available joint forecasts; no automatic posterior invented.
 """
 validate_policy(policy)
 if set(state)!={'bankroll','locked_profit','day_start','daily_spent'}:raise ValueError('Exact settled state required')
 if set(settlement)!={'stake','quoted_decimal_odds','settled_multiplier'}:raise ValueError('Exact settled cashflow required')
 for k in state:number(state[k],k)
 s=number(settlement['stake'],'Stake',policy['minimum_stake']);odds=number(settlement['quoted_decimal_odds'],'Odds',1.000000001);mult=number(settlement['settled_multiplier'],'Payout',0,odds)
 cost=s*(1+policy['fee_rate'])+policy['fixed_fee'];reserve=max(state['locked_profit'],state['day_start']*policy['reserve_fraction'])
 if cost>min(state['bankroll']-reserve,policy['daily_exposure_fraction']*state['day_start']-state['daily_spent'],max(0,state['bankroll']-state['day_start']*(1-policy['daily_stop_loss_fraction'])))+1e-9 or state['bankroll']<=state['day_start']*(1-policy['daily_stop_loss_fraction']):raise ValueError('Settlement represents an allocation outside policy')
 new={**state,'bankroll':state['bankroll']+s*mult-cost,'daily_spent':state['daily_spent']+cost}
 if new['bankroll']<=0:return {'settled_state':new,'projection':None,'status':'NO_BETTING_CAPITAL'}
 return {'settled_state':new,'projection':simulate(schedule,probability_paths,outcome_paths,policy,starting_bankroll=new['bankroll'],initial_state=new),'status':'RECALCULATED_FROM_SETTLED_STATE'}
