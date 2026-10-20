"""Performance first: frozen threshold patterns -> explicit research projections.

No sportsbook or market price is accepted by the projection request. Distribution
reconstruction is a new, unvalidated assumption, not a newly trained model.
"""
import copy,math
from datetime import timedelta
import hashlib
from pathlib import Path
from statistics import mean,median
import numpy as np
from .domain import FamilyError,digest,identifier,moment,now
from .oracle_pregame import OraclePregame
from .oracle_nba import calculate as nba_calculate
from .oracle_football import context_states
from .oracle_pattern_coa import artifact,apply_market
from .multisport_patterns import PROTOCOL
from .pick_research import PickResearch

ENGINE='ORACLE_PERFORMANCE_V1'

def decreasing(values):
 """Equal-weight pool-adjacent-violators; reconcile thresholds, never fit outcomes."""
 blocks=[]
 for value in values:
  blocks.append([float(value),1])
  while len(blocks)>1 and blocks[-2][0]/blocks[-2][1]<blocks[-1][0]/blocks[-1][1]:
   b=blocks.pop();blocks[-1][0]+=b[0];blocks[-1][1]+=b[1]
 return [total/n for total,n in blocks for _ in range(n)]

def empirical_projection(values):
 if not values:raise FamilyError('No measured observations for a projection.')
 a=np.array(values,dtype=float)
 if not np.isfinite(a).all():raise FamilyError('Nonfinite measured performance.')
 return dict(point_projection=float(a.mean()),median_projection=float(np.median(a)),
  research_range_p10_p90=[float(np.quantile(a,.1)),float(np.quantile(a,.9))],
  method='EMPIRICAL_OBSERVED_DISTRIBUTION',support=[float(a.min()),float(a.max())],
  range_coverage_calibrated=False,appearance_condition='CONDITIONAL_ON_MEASURED_PARTICIPATION_NOT_A_CONFIRMED_APPEARANCE')

def reconstruct(values,thresholds):
 baseline=empirical_projection(values)
 if not thresholds:return dict(**baseline,empirical_baseline=baseline,thresholds=[],pattern_distribution_used=False)
 rows=sorted(thresholds,key=lambda r:r['line']);lines=[r['line'] for r in rows]
 if len(set(lines))!=len(lines):raise FamilyError('Duplicate pattern thresholds.')
 raw=[r['over_estimate'] for r in rows]
 if any(not math.isfinite(p) or not 0<=p<=1 for p in raw):raise FamilyError('Invalid threshold survival estimate.')
 reconciled=decreasing(raw)
 cap=int(math.ceil(max(max(values),max(lines)+1,0)))
 if min(values)<0 or cap>10000:raise FamilyError('Signed values or extreme support require a separately specified distribution; retain source evidence.')
 x=np.array([-.5]+lines+[cap+.5]);s=np.array([1.]+reconciled+[0.])
 grid=np.arange(cap+1);edges=np.arange(cap+2)-.5;survival=np.interp(edges,x,s)
 masses=survival[:-1]-survival[1:]
 if (masses< -1e-10).any() or not np.isclose(masses.sum(),1):raise FamilyError('Inconsistent reconstructed probability mass.')
 masses=np.maximum(masses,0);cdf=np.cumsum(masses)
 quantile=lambda q:int(grid[min(len(grid)-1,int(np.searchsorted(cdf,q)))])
 point=float(np.dot(grid,masses))
 return dict(point_projection=point,median_projection=quantile(.5),difference_from_empirical_mean=point-baseline['point_projection'],
  research_range_p10_p90=[quantile(.1),quantile(.9)],method='FROZEN_THRESHOLD_SURVIVAL_RECONSTRUCTION_V1',
  support=[0,cap],empirical_baseline=baseline,pattern_distribution_used=True,
  thresholds=[dict(r,reconciled_over_estimate=p) for r,p in zip(rows,reconciled)],
  monotonicity_repair_applied=any(abs(a-b)>1e-10 for a,b in zip(raw,reconciled)),
  range_coverage_calibrated=False,appearance_condition=baseline['appearance_condition'],
  assumptions=['Equal-weight monotone reconciliation of frozen threshold estimates; no target outcomes used.',
   'Linear interpolation of survival probabilities between thresholds is an unvalidated distribution assumption.',
   'Right tail is truncated at max(observed maximum, highest modeled threshold plus one), rounded upward.',
   'Mean, median and 10th-90th percentile range are uncalibrated research projections, not guarantees.'])

class OraclePerformance:
 def __init__(self,repo,policy):self.repo,self.policy=repo,policy
 def latest(self,candidate_id,as_of=None):
  when=moment(as_of or now());rows=[r for r in self.repo.rows('predictions','oracle_performance_forecast') if r['candidate_id']==candidate_id and moment(r['issued_at'])<=when]
  result=max(rows,key=lambda r:r['issued_at']) if rows else None
  if result:
   body=dict(result);seal=body.pop('seal_hash',None)
   if not seal or digest(body)!=seal:raise FamilyError('Performance forecast seal changed.')
  return result
 def player(self,c,e,packet):
  selected=[r for r in e['rows'] if r['status']=='MEASURED'];selected.sort(key=lambda r:(moment(r['ended_at']),r['game_id']));selected=selected[-(10 if c['league']=='NBA' else 6):]
  values=[r['value'] for r in selected];stat=e['stat'];curves=[]
  if c['league']=='NBA':
   markets=[m for m in PROTOCOL['sports']['NBA']['markets'] if m['stat']==stat]
   for market in markets:
    p=copy.deepcopy(packet);p['market_identity'].update(line=market['line'],side='over');p['history'].update(line=market['line'],over_hits=sum(v>market['line'] for v in values),pushes=sum(v==market['line'] for v in values))
    r=nba_calculate(p)
    if r['primary_model']=='B23_NBA':curves.append(dict(line=market['line'],over_estimate=r['adjusted_over_estimate'],pattern_id=r['applied_pattern'],context_effect=r['pattern_effect'],global_effect=r['global_discrepancy'],model='B23_NBA',B24_disagreement=r['B24_disagreement']))
  else:
   model=artifact('B24_NFL')
   for mi,market in enumerate(PROTOCOL['sports']['NFL']['markets']):
    if market['stat']!=stat:continue
    history=dict(packet['history'],stat=stat,line=market['line'],over_hits=sum(v>market['line'] for v in values),pushes=0)
    states,_=context_states('NFL',packet['features'],history)
    if len(values)!=6 or states.get('ROLE_QUALIFIED') is not True:continue
    r=apply_market(model,mi,(history['over_hits']+1)/8,states)
    curves.append(dict(line=market['line'],over_estimate=r['estimated_over_probability'],pattern_id=r['selected_pattern_id'],context_effect=r['net_context_effect'],global_effect=r['global_training_discrepancy'],model='B24_NFL'))
  return dict(kind='PLAYER_PERFORMANCE',stat=stat,participant=c['market_identity']['participant'],player=c.get('player'),
   measured_games=len(values),scope_transfer=packet.get('scope_transfer',[]),projection=reconstruct(values,curves))
 def college(self,c,e,packet):
  ctx=e['context'];h=[];a=[]
  for row in sorted(e['rows'],key=lambda r:(moment(r['ended_at']),r['game_id'])):
   for tid,store in ((ctx['home_id'],h),(ctx['away_id'],a)):
    if tid in (row['home_id'],row['away_id']):
     pf,pa=(row['home_points'],row['away_points']) if tid==row['home_id'] else (row['away_points'],row['home_points'])
     store.append(dict(id=row['game_id'],pf=pf,pa=pa))
  h,a=h[-6:],a[-6:];home_values=[r['pf'] for r in h];away_values=[r['pf'] for r in a]
  union={r['id']:r for r in h+a};total_values=[r['pf']+r['pa'] for r in union.values()]
  model=artifact('B24_CFB');curves={'home_score':[],'total':[]}
  states,_=context_states('CFB',packet['features'],packet['history'])
  for mi,m in enumerate(PROTOCOL['sports']['CFB']['markets']):
   if m['stat'] not in curves:continue
   vals=home_values if m['stat']=='home_score' else total_values
   r=apply_market(model,mi,(sum(v>m['line'] for v in vals)+1)/(len(vals)+2),states)
   curves[m['stat']].append(dict(line=m['line'],over_estimate=r['estimated_over_probability'],pattern_id=r['selected_pattern_id'],context_effect=r['net_context_effect'],global_effect=r['global_training_discrepancy'],model='B24_CFB'))
  home=reconstruct(home_values,curves['home_score']);away=reconstruct(away_values,[]);total=reconstruct(total_values,curves['total'])
  hp,ap=home['point_projection'],away['point_projection']
  return dict(kind='COLLEGE_GAME_PERFORMANCE',home_id=ctx['home_id'],away_id=ctx['away_id'],home_points=home,away_points=away,
   game_score_projection=dict(home_points=hp,away_points=ap,total_points=hp+ap,home_margin=hp-ap),
   separate_total_pattern_projection=total,total_model_disagreement=total['point_projection']-(hp+ap),
   limitations=['Away-team points use an empirical baseline; home-team coefficients are not borrowed.',
    'Separately reconstructed team and total distributions may disagree; no reconciliation or joint win/parlay probability is claimed.'])
 def forecast(self,request):
  if not isinstance(request,dict) or set(request)-{'id','candidate_id','history_source_id','allow_scope_transfer','career_source_id'}:raise FamilyError('Performance accepts captured history identifiers only; no market inputs.')
  if 'career_source_id' in request:identifier(request['career_source_id'])
  identifier(request['id']);key='oracle-performance:'+request['id'];old=self.repo.get('predictions',key)
  if old:
   body=dict(old);seal=body.pop('seal_hash',None)
   if not seal or digest(body)!=seal or old['request_hash']!=digest(request):raise FamilyError('Immutable performance forecast changed or request identity reused.')
   return old
  common=dict(engine=ENGINE,id=request['id'],candidate_id=request.get('candidate_id'),issued_at=now(),candidate_retained=True,calibrated=False,grade=None,fortress='HOLD',vault='NO_PROMOTION')
  try:
   if self.policy.production_release or self.policy.vault_promotion:raise FamilyError('Performance projection grants no release authority.')
   builder=OraclePregame(self.repo,self.policy);assembly_request={k:v for k,v in request.items() if k!='career_source_id'};assembled=builder.assemble(assembly_request,performance_only=True);_,packet=builder.original(assembled['source_id']);source,e=builder.original(request['history_source_id']);c=PickResearch(self.repo)._candidate(request['candidate_id'])
   result=dict(**common,status='PERFORMANCE_SEALED',event_id=c['event_id'],league=c['league'],starts_at=c['starts_at'],
    request_hash=digest(request),source_id=request['history_source_id'],source_sha256=source['local_sha256'],assembly=assembled,
    forecast=self.college(c,e,packet) if c['league']=='CFB' else self.player(c,e,packet),
    implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    performance_scope={k:c['market_identity'][k] for k in ('period','overtime','participant','stat')},
    market_inputs_used=False,source_claims_not_promoted=True,validated_accuracy=None,current_Hard_Rock_odds_required=False)
   from .oracle_career import OracleCareer
   career=OracleCareer(self.repo,self.policy)
   evidence=career.run(dict(id=request['id']+':career',candidate_id=c['id'],career_source_id=request['career_source_id'])) if request.get('career_source_id') else career.latest(c['id'],common['issued_at'])
   result['career_matchup_evidence']=evidence
   fresh=bool(evidence and evidence['status']=='CAREER_MATCHUP_SEALED' and moment(common['issued_at'])-moment(evidence['target']['profile_as_of'])<=timedelta(minutes=60))
   result['career_evidence_status']=('CAREER_MATCHUP_SEALED' if fresh else 'STALE_TARGET_PROFILE' if evidence and evidence['status']=='CAREER_MATCHUP_SEALED' else evidence['status'] if evidence else 'NOT_YET_CAPTURED')
   result['career_target_profile_fresh']=fresh
   result['career_research_point_projection']=evidence.get('research_point_projection') if fresh else None
   point=result['forecast'].get('projection',{}).get('point_projection')
   result['career_minus_recent_pattern_projection']=(result['career_research_point_projection']-point) if result['career_research_point_projection'] is not None and point is not None else None
   result['career_primary_promotion']=False
   result['seal_hash']=digest(result);return self.repo.append('predictions','oracle_performance_forecast',key,result,result['issued_at'],c['event_id'])
  except (FamilyError,ValueError,KeyError,TypeError,OSError) as exc:
   result=dict(**common,status='INVESTIGATION_OPEN',reason=str(exc),point_projection=None)
   return self.repo.append('genesis','oracle_performance_investigation','oracle-performance-pending:'+digest(dict(request=request,reason=str(exc))),result,result['issued_at'])
 def batch(self,requests):
  if not isinstance(requests,list) or not 1<=len(requests)<=500:raise FamilyError('Performance batch requires 1-500 requests.')
  ids=[r.get('id') for r in requests if isinstance(r,dict)]
  if len(ids)!=len(requests) or len(set(ids))!=len(ids):raise FamilyError('Unique performance request IDs required.')
  results=[]
  for request in requests:
   try:results.append(self.forecast(request))
   except (FamilyError,ValueError,KeyError,TypeError) as exc:results.append(dict(status='INVESTIGATION_OPEN',candidate_retained=True,request=request,reason=str(exc)))
  return dict(engine=ENGINE,results=results,sealed=sum(r['status']=='PERFORMANCE_SEALED' for r in results),pending=sum(r['status']!='PERFORMANCE_SEALED' for r in results),market_inputs_used=False,fortress='HOLD',vault='NO_PROMOTION')
