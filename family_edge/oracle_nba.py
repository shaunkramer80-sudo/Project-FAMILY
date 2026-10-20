"""Captured pregame NBA estimates from frozen B23 and B24 player patterns."""
from datetime import timedelta
from pathlib import Path
import hashlib,json
import numpy as np
from .domain import FamilyError,digest,finite,identifier,moment,now
from .pick_research import PickResearch
from .player_patterns import MARKETS,STATS,context_masks
from .multisport_patterns import nba_data,NBA_CONTEXTS
from .oracle_pattern_coa import artifact,PINS,apply_market

ENGINE='ORACLE_NBA_PLAYER_V1'
FIELDS={'schema','data_use','candidate_id','event_id','league','season','stage','as_of','history_latest_at','market_identity','history','features','scope_transfer'}
FEATURES={'minutes_recent3','minutes_previous7','minutes_range3','is_home','team_days_since_game','opponent_allowed_ratio'}

def missing_for(context,features):
 needed=set()
 if context!='ALL_WARMED':needed.add('minutes_recent3')
 if 'STABLE' in context:needed.update(('minutes_previous7','minutes_range3'))
 if 'ROLE_UP' in context or 'ROLE_DOWN' in context:needed.add('minutes_previous7')
 if 'HOME' in context or 'AWAY' in context:needed.add('is_home')
 if 'B2B' in context or 'REST' in context or 'LONG_BREAK' in context:needed.add('team_days_since_game')
 if 'SOFT_OPP' in context or 'HARD_OPP' in context:needed.add('opponent_allowed_ratio')
 return sorted(needed-set(features))

def calculate(packet):
 m=packet['market_identity'];h=packet['history'];f=packet['features']
 if set(m)!={'family','participant','stat','side','line','period','overtime','jurisdiction'} or m['family']!='player_prop' or m['stat'] not in STATS or m['side'] not in ('over','under') or m['period']!='full_game':raise FamilyError('Exact supported NBA full-game player threshold required.')
 line=finite(m['line'],'line')
 if line<0:raise FamilyError('Negative count threshold.')
 if set(h)!={'observations','over_hits','pushes','unknown','reported_nonparticipation','stat','line'} or h['stat']!=m['stat'] or h['line']!=line:raise FamilyError('NBA history must bind exact stat and threshold.')
 for k in ('observations','over_hits','pushes','unknown','reported_nonparticipation'):
  if type(h[k]) is not int or h[k]<0:raise FamilyError('Explicit nonnegative NBA denominator categories required.')
 n=h['observations'];hits=h['over_hits'];push=h['pushes']
 if not 1<=n<=10 or hits+push>n or (line%1 and push):raise FamilyError('Inconsistent NBA measured history.')
 if not isinstance(f,dict) or set(f)-FEATURES:raise FamilyError('Unknown NBA feature or arbitrary probability override.')
 for name,value in f.items():
  if name=='is_home':
   if type(value) is not bool:raise FamilyError('Home indicator must be Boolean.')
  elif finite(value,name)<0:raise FamilyError('NBA features cannot be negative.')
 raw=(hits+1)/(n+(2 if line%1 else 3));push_p=0. if line%1 else (push+1)/(n+3)
 primary=raw;challenger=None;selected=None;trace=[];deferred=[]
 trained=n==10 and line%1 and (m['stat'],line) in MARKETS
 if trained:
  mi=MARKETS.index((m['stat'],line));model=artifact('B23_NBA')
  a=np.full((1,10),np.nan);a[0,0]=10
  for i,name in enumerate(('minutes_recent3','minutes_previous7','minutes_range3','is_home','team_days_since_game'),1):
   if name in f:a[0,i]=f[name]
  if 'opponent_allowed_ratio' in f:a[0,6+STATS.index(m['stat'])]=f['opponent_allowed_ratio']
  masks=context_masks(a,np.array([hits]),m['stat']);base=float(np.clip(raw+model['markets'][str(mi)]['global_shift'],.01,.99));primary=base
  candidates={r['id']:r for r in model['candidates']}
  for cid in model['strategy_order']:
   r=candidates[cid]
   if r['market_index']==mi and not missing_for(r['context'],f) and masks[r['context']][0]:selected=r;primary=float(np.clip(base+r['training_adjustment'],.01,.99));break
  # B24 remains a parallel challenger, never stacked onto B23's adjustment.
  allhits=np.full((1,len(MARKETS)),-1,dtype=np.int8);allhits[0,mi]=hits
  data=nba_data(dict(ids=np.array([['SNAPSHOT']]),features=a,hits=allhits),dict(values=np.full((1,4),-1)))
  b24=artifact('B24_NBA');states={name:None if missing_for(name,f) else bool(int(data['bits'][0,mi])&(1<<i)) for i,name in enumerate(NBA_CONTEXTS)}
  # Unavailable context inputs are explicitly deferred; false masks never certify absent facts.
  deferred=sorted(FEATURES-set(f));challenger=apply_market(b24,mi,raw,states)
  trace=[dict(id=r['id'],context=r['context'],state='UNKNOWN' if missing_for(r['context'],f) else 'MATCH' if masks[r['context']][0] else 'NO_MATCH',missing_features=missing_for(r['context'],f),research_eligible=r['eligible_for_research_strategy'],investigation_reasons=r['investigation_reasons']) for r in model['candidates'] if r['market_index']==mi]
 else:base=raw;deferred=sorted(FEATURES-set(f))
 probability=1-primary-push_p if m['side']=='under' else primary
 return dict(estimated_win_probability=probability,estimated_push_probability=push_p,empirical_over_estimate=raw,
  baseline_after_global_discrepancy=base,global_discrepancy=base-raw,pattern_effect=primary-base,
  adjusted_over_estimate=primary,net_effect=primary-raw,applied_pattern=selected['id'] if selected else None,
  primary_model='B23_NBA' if trained else 'EMPIRICAL_BASELINE_ONLY',primary_model_sha256=PINS['B23_NBA'][1] if trained else None,
  B24_parallel_challenger=challenger,B24_disagreement=(challenger['estimated_over_probability']-primary) if challenger else None,
  contexts=trace,missing_context_inputs=deferred,scope_transfer=packet['scope_transfer'],
  model_status='UNVALIDATED_SCOPE_TRANSFER' if packet['scope_transfer'] else 'FROZEN_RESEARCH_COEFFICIENTS' if trained else 'COLD_OR_UNTRAINED_THRESHOLD_BASELINE',
  calibrated_probability=None,grade=None,coefficient_stacking=False,appearance_confirmed=False,Hard_Rock_market_execution_verified=False)

class OracleNBA:
 def __init__(self,repo,policy):self.repo,self.policy=repo,policy
 def latest(self,candidate_id,as_of=None):
  when=moment(as_of or now());rows=[r for r in self.repo.rows('predictions','oracle_nba_forecast') if r['candidate_id']==candidate_id and moment(r['issued_at'])<=when]
  result=max(rows,key=lambda r:r['issued_at']) if rows else None
  if result:
   body=dict(result);seal=body.pop('seal_hash',None)
   if digest(body)!=seal:raise FamilyError('NBA forecast seal changed.')
  return result
 def forecast(self,request):
  if set(request)!={'id','candidate_id','source_id'}:raise FamilyError('NBA request requires id, candidate_id, source_id.')
  identifier(request['id'])
  if len(request['id'])>120:raise FamilyError('NBA request id exceeds sealed-key bound.')
  c=PickResearch(self.repo)._candidate(request['candidate_id']);issued=now()
  key='oracle-nba:'+request['id'];old=self.repo.get('predictions',key)
  if old:
   body=dict(old);seal=body.pop('seal_hash',None)
   if digest(body)!=seal or old['request_hash']!=digest(request):raise FamilyError('NBA sealed request collision or changed forecast.')
   return old
  common=dict(engine=ENGINE,candidate_id=c['id'],event_id=c['event_id'],issued_at=issued,candidate_retained=True,fortress='HOLD',vault='NO_PROMOTION')
  try:
   if self.policy.production_release or self.policy.vault_promotion:raise FamilyError('No release authority granted.')
   if c['league']!='NBA' or c['market_type']!='player_prop':raise FamilyError('NBA player prop route only.')
   cutoff=moment(c['starts_at'])-timedelta(minutes=self.policy.cutoff_minutes)
   if moment(issued)>=cutoff:raise FamilyError('NBA pregame cutoff passed; never backdate.')
   source=self.repo.get('public','source:'+identifier(request['source_id'])) or self.repo.get('genesis','source:'+request['source_id'])
   if not source:raise FamilyError('Captured NBA summary missing.')
   path=self.repo.root/'raw'/source['local_sha256']
   if path.is_symlink() or not path.is_file():raise FamilyError('NBA original missing.')
   raw=path.read_bytes()
   if len(raw)>2_000_000 or hashlib.sha256(raw).hexdigest()!=source['local_sha256']:raise FamilyError('NBA original changed or over size limit.')
   packet=json.loads(raw)
   if set(packet)!=FIELDS or packet['schema']!='family.oracle.nba-summary.v1' or packet['data_use']!='prospective_public_features':raise FamilyError('Strict NBA pregame summary schema required.')
   for name in ('event_id','league','market_identity'):
    if packet[name]!=c[name]:raise FamilyError('NBA summary identity/market mismatch.')
   if packet['candidate_id']!=c['id']:raise FamilyError('NBA candidate mismatch.')
   if type(packet['season']) is not int or packet['season'] not in (moment(c['starts_at']).year,moment(c['starts_at']).year+1):raise FamilyError('NBA summary season does not fit target event.')
   if packet['stage'] not in ('regular-season','preseason'):raise FamilyError('Unsupported NBA competition stage.')
   if type(packet['scope_transfer']) is not list or not all(isinstance(x,str) for x in packet['scope_transfer']):raise FamilyError('NBA transfer scope must be explicit.')
   if packet['stage']=='preseason' and 'REGULAR_TO_PRESEASON' not in packet['scope_transfer']:raise FamilyError('Preseason transfer must be explicitly declared.')
   for t in (source['captured_at'],source['public_available_at'],packet['as_of']):
    if moment(t)>min(moment(issued),cutoff):raise FamilyError('NBA source postdates forecast knowledge.')
   if moment(issued)-moment(packet['as_of'])>timedelta(minutes=60):raise FamilyError('NBA summary is stale.')
   if moment(packet['history_latest_at'])>=moment(packet['as_of']):raise FamilyError('NBA history includes current/future information.')
   result=dict(**common,status='FORECAST_SEALED',request_hash=digest(request),market_identity=c['market_identity'],source_id=request['source_id'],source_sha256=source['local_sha256'],source_claims_not_promoted=True,
    history=packet['history'],feature_claims=packet['features'],**calculate(packet))
   result['seal_hash']=digest(result);return self.repo.append('predictions','oracle_nba_forecast',key,result,issued,c['event_id'])
  except (FamilyError,ValueError,TypeError,KeyError,OSError) as exc:
   result=dict(**common,status='INVESTIGATION_OPEN',estimated_win_probability=None,reason=str(exc),calibrated_probability=None,grade=None)
   return self.repo.append('genesis','oracle_nba_investigation','oracle-nba-pending:'+digest(dict(request=request,reason=str(exc))),result,issued,c['event_id'])
