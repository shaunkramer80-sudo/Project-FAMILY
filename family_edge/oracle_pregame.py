"""Normalize captured prior observations into actual NFL/CFB/NBA ORACLE inputs.

No network or historical holdout file is opened. This adapter consumes explicitly
captured public prospective evidence, not presumed live-provider availability.
"""
from datetime import timedelta
from statistics import mean
import hashlib,json
from .domain import FamilyError,digest,finite,identifier,moment,now
from .pick_research import PickResearch
from .oracle_football import OracleFootball,canonical_market
from .oracle_nba import OracleNBA

ENVELOPE={'schema','league','season','target_stage','history_stage','stat','participant','team_id','rows','context'}
PLAYER_ROW={'game_id','ended_at','season','stage','participant','team_id','status','value','opportunity','opportunity_share','minutes','week'}
TEAM_ROW={'game_id','ended_at','season','stage','home_id','away_id','home_points','away_points','neutral_site'}

def numeric(value,name):
 v=finite(value,name)
 if v<0:raise FamilyError(name+' cannot be negative.')
 return v

class OraclePregame:
 def __init__(self,repo,policy):self.repo,self.policy=repo,policy
 def original(self,source_id):
  s=self.repo.get('public','source:'+identifier(source_id)) or self.repo.get('genesis','source:'+source_id)
  if not s:raise FamilyError('Capture original public history before input assembly.')
  p=self.repo.root/'raw'/s['local_sha256']
  if p.is_symlink() or not p.is_file():raise FamilyError('History original missing.')
  b=p.read_bytes()
  if len(b)>10_000_000 or hashlib.sha256(b).hexdigest()!=s['local_sha256']:raise FamilyError('History original changed or exceeds intake bound.')
  return s,json.loads(b)
 def assemble(self,request,*,performance_only=False):
  if not {'id','candidate_id','history_source_id'}<=set(request) or set(request)-{'id','candidate_id','history_source_id','allow_scope_transfer'}:raise FamilyError('Pregame assembly requires id, candidate_id and history_source_id; optional Boolean allow_scope_transfer.')
  identifier(request['id'])
  if len(request['id'])>100:raise FamilyError('Assembly id exceeds downstream seal bound.')
  allow=request.get('allow_scope_transfer',False)
  if type(allow) is not bool:raise FamilyError('Scope transfer requires an explicit Boolean.')
  c=PickResearch(self.repo)._candidate(request['candidate_id']);issued=now();cutoff=moment(c['starts_at'])-timedelta(minutes=self.policy.cutoff_minutes)
  if moment(issued)>=cutoff:raise FamilyError('Pregame assembly cutoff passed; preserve evidence without backdating.')
  s,e=self.original(request['history_source_id'])
  if any(moment(s[k])>moment(issued) or moment(s[k])>cutoff for k in ('captured_at','public_available_at')):raise FamilyError('Source was unavailable at assembly.')
  if moment(issued)-moment(s['captured_at'])>timedelta(minutes=60):raise FamilyError('Parent input capture is stale; refresh evidence rather than give old context a fresh summary clock.')
  if set(e)!=ENVELOPE or e['schema']!='family.oracle.prior-observations.v1':raise FamilyError('Strict normalized prior-observations schema required.')
  if e['league']!=c['league'] or e['league'] not in ('NFL','CFB','NBA'):raise FamilyError('History league does not match candidate.')
  if type(e['season']) is not int:raise FamilyError('Explicit target season required.')
  if e['target_stage'] not in ('regular-season','preseason') or e['history_stage']!='regular-season':raise FamilyError('Only declared regular-season history is modeled; target stage must be explicit.')
  if not isinstance(e['rows'],list) or not 1<=len(e['rows'])<=10000:raise FamilyError('Bounded nonempty prior history required.')
  if not isinstance(e['context'],dict):raise FamilyError('Context must be a typed object.')
  seen=set();rows=[]
  for row in e['rows']:
   if not isinstance(row,dict) or set(row)!=(TEAM_ROW if c['league']=='CFB' else PLAYER_ROW):raise FamilyError('Unknown/missing observation fields; target results and overrides are not accepted.')
   if row['game_id']==c['event_id'] or row['game_id'] in seen:raise FamilyError('Current or duplicate game entered prior observations.')
   seen.add(row['game_id'])
   if moment(row['ended_at'])>=moment(issued) or moment(row['ended_at'])>moment(s['captured_at']):raise FamilyError('Unfinished/future observation cannot be used as prior history.')
   if row['stage']!=e['history_stage']:raise FamilyError('Mixed competition-stage observations require separate evidence.')
   if type(row['season']) is not int:raise FamilyError('Observation season must be explicit.')
   rows.append(row)
  rows.sort(key=lambda r:(moment(r['ended_at']),r['game_id']))
  base=dict(data_use='prospective_public_features',candidate_id=c['id'],event_id=c['event_id'],league=c['league'],season=e['season'],stage=e['target_stage'],as_of=issued,
   history_latest_at=rows[-1]['ended_at'],market_identity=c.get('market_identity'))
  target=c
  if performance_only:
   # A fixed research staging threshold removes any need for a quoted book line.
   from .multisport_patterns import PROTOCOL
   target=dict(c,market_identity=dict(c.get('market_identity') or {}))
   m=target['market_identity']
   if c['league']=='CFB':m.update(family='total',participant='game',stat='points',side='over',line=35.5)
   else:
    lines=[x['line'] for x in PROTOCOL['sports'][c['league']]['markets'] if x['stat']==e['stat']]
    m.update(side='over',line=lines[0] if lines else .5)
   base['market_identity']=m
  if c['league']=='CFB':packet,detail=self.college(target,e,rows,base)
  else:packet,detail=self.player(target,e,rows,base,allow)
  if performance_only:detail['fixed_research_staging_threshold_not_a_book_line']=base['market_identity']['line']
  raw=json.dumps(packet,sort_keys=True,separators=(',',':'),allow_nan=False).encode();sha=self.repo.put_raw(raw)
  # Derived knowledge is dated now; an old source is never given a new old timestamp.
  sid='oracle-summary:'+digest(dict(request=request,packet=packet))
  derived=dict(id=sid,local_sha256=sha,byte_count=len(raw),captured_at=issued,public_available_at=issued,
   trust='DERIVED_FROM_CAPTURED_PUBLIC_SOURCE_CLAIMS',parent_source_id=request['history_source_id'],parent_source_sha256=s['local_sha256'],
   parent_captured_at=s['captured_at'],publisher_identity_verified=False,derivation=detail)
  self.repo.append('genesis','acquired_source','source:'+sid,derived,issued)
  result=dict(id=request['id'],status='SUMMARY_READY',candidate_id=c['id'],source_id=sid,source_sha256=sha,assembled_at=issued,derivation=detail,
   source_claims_not_promoted=True,fortress='HOLD',vault='NO_PROMOTION')
  self.repo.append('genesis','oracle_input_assembly','oracle-input:'+digest(result),result,issued,c['event_id'])
  return result
 def player(self,c,e,rows,base,allow):
  nba=c['league']=='NBA';m=c.get('market_identity') or {}
  if c['market_type']!='player_prop' or e['participant']!=m.get('participant') or e['stat']!=m.get('stat'):raise FamilyError('Exact player and stat must bind source and market.')
  if not e['team_id']:raise FamilyError('Source must declare current team identity.')
  transfer=[]
  if e['target_stage']=='preseason':transfer.append('REGULAR_TO_PRESEASON')
  if any(r['season']!=e['season'] for r in rows):transfer.append('PRIOR_SEASON_HISTORY')
  if transfer and (not nba or not allow):raise FamilyError('Cross-season or preseason transfer is not silently permitted; NBA research requires explicit allow_scope_transfer.')
  if any(r['participant']!=e['participant'] or r['team_id']!=e['team_id'] for r in rows):raise FamilyError('Player/team identities conflict; do not silently join traded-team histories.')
  ctx=e['context'];allowed={'opponent_allowance_ratio','team_days_since_game','is_home'} if nba else {'opponent_allowance_ratio'}
  if set(ctx)-allowed:raise FamilyError('Unsupported player context field or probability override.')
  measured=[];unknown=dnp=0
  for r in rows:
   if r['status'] not in ('MEASURED','UNKNOWN','DNP'):raise FamilyError('Explicit measured, unknown or DNP participation required.')
   if r['status']=='DNP':dnp+=1;continue
   if r['status']=='UNKNOWN':unknown+=1;continue
   numeric(r['value'],'stat value');measured.append(r)
  take=10 if nba else 6;selected=measured[-take:]
  if not selected:raise FamilyError('No measured observations; unknown and DNP are not zeros.')
  if not nba and len(selected)<6:raise FamilyError(f'NFL has {len(selected)} measured observations; six are required by the existing frozen-model input contract. Candidate and all source rows retained.')
  canonical=dict(stat=e['stat'],line=finite(m.get('line'),'threshold')) if nba else canonical_market(c)
  hits=sum(r['value']>canonical['line'] for r in selected);pushes=sum(r['value']==canonical['line'] for r in selected)
  features={}
  if nba:
   for r in selected:numeric(r['minutes'],'measured minutes')
   if len(selected)==10:
    mm=[r['minutes'] for r in selected];features.update(minutes_recent3=mean(mm[-3:]),minutes_previous7=mean(mm[:-3]),minutes_range3=max(mm[-3:])-min(mm[-3:]))
   if 'is_home' in ctx:
    if type(ctx['is_home']) is not bool:raise FamilyError('Home indicator must be Boolean.')
    features['is_home']=ctx['is_home']
   if 'team_days_since_game' in ctx:features['team_days_since_game']=numeric(ctx['team_days_since_game'],'team schedule gap')
   if 'opponent_allowance_ratio' in ctx:features['opponent_allowed_ratio']=numeric(ctx['opponent_allowance_ratio'],'opponent ratio')
  else:
   if all(r['opportunity'] is not None for r in selected):
    ops=[numeric(r['opportunity'],'opportunity') for r in selected];features.update(recent3_opportunity=mean(ops[-3:]),previous3_opportunity=mean(ops[:3]),range3_opportunity=max(ops[-3:])-min(ops[-3:]))
   if all(r['opportunity_share'] is not None for r in selected):
    shares=[numeric(r['opportunity_share'],'opportunity share') for r in selected]
    if any(s>1 for s in shares):raise FamilyError('Opportunity share exceeds one.')
    features.update(recent3_opportunity_share=mean(shares[-3:]),previous3_opportunity_share=mean(shares[:3]))
   if all(type(r['week']) is int for r in selected):features['source_week_gap']=selected[-1]['week']-selected[-2]['week']
   if 'opponent_allowance_ratio' in ctx:features['opponent_allowance_ratio']=numeric(ctx['opponent_allowance_ratio'],'opponent ratio')
  history=dict(observations=len(selected),over_hits=hits,pushes=pushes,unknown=unknown,reported_nonparticipation=dnp,stat=canonical['stat'],line=canonical['line'])
  packet=dict(base,schema='family.oracle.nba-summary.v1' if nba else 'family.oracle.football-summary.v1',history=history,features=features)
  if nba:packet['scope_transfer']=transfer
  return packet,dict(selected_prior_games=[r['game_id'] for r in selected],all_source_rows_retained=len(rows),unknown=unknown,reported_DNP=dnp,
   stage_transfer=transfer,missing_opportunity=not nba and 'recent3_opportunity' not in features,individual_travel_not_inferred=True)
 def college(self,c,e,rows,base):
  if c['market_type']!='team_market' or e['target_stage']!='regular-season':raise FamilyError('College game markets only; college player props excluded.')
  m=canonical_market(c);ctx=e['context'];required={'home_id','away_id','neutral_site'}
  allowed=required|{'home_elo','away_elo','rating_method'}
  if not required<=set(ctx) or set(ctx)-allowed or ctx['home_id']==ctx['away_id']:raise FamilyError('Explicit home/away college identities and supported context required.')
  if type(ctx['neutral_site']) is not bool:raise FamilyError('College venue flag must be Boolean.')
  if any(r['season']!=e['season'] for r in rows):raise FamilyError('College histories must remain in the target season.')
  histories={side:[] for side in ('home','away')}
  for r in rows:
   hp=numeric(r['home_points'],'home points');ap=numeric(r['away_points'],'away points')
   if hp%1 or ap%1 or r['home_id']==r['away_id'] or type(r['neutral_site']) is not bool:raise FamilyError('Invalid college historical score or venue claim.')
   for side in histories:
    tid=ctx[side+'_id']
    if tid in (r['home_id'],r['away_id']):
     pf,pa=(hp,ap) if tid==r['home_id'] else (ap,hp);histories[side].append(dict(row=r,points_for=pf,points_against=pa))
  histories={s:h[-6:] for s,h in histories.items()}
  if any(len(h)<6 for h in histories.values()):raise FamilyError('College pattern input requires six measured prior games per team; retain partial histories.')
  features=dict(neutral_site=ctx['neutral_site'])
  for side,h in histories.items():
   features[side+'6_points_for']=mean(x['points_for'] for x in h);features[side+'6_points_against']=mean(x['points_against'] for x in h)
   margins=[x['points_for']-x['points_against'] for x in h];features[side+'_margin_recent3']=mean(margins[-3:]);features[side+'_margin_previous3']=mean(margins[:3])
   features[side+'_source_gap_days']=(moment(c['starts_at']).date()-moment(h[-1]['row']['ended_at']).date()).days
  if {'home_elo','away_elo'}<=set(ctx):
   if ctx.get('rating_method')!='B24_SEASON_RESET_ELO_K20_HOME50':raise FamilyError('College Elo source method must match the frozen baseline.')
   features.update(home_elo=finite(ctx['home_elo'],'home Elo'),away_elo=finite(ctx['away_elo'],'away Elo'))
  if m['stat']=='home_win' and 'home_elo' not in features:raise FamilyError('College moneyline needs source-backed compatible pregame Elo ratings; no invented rating.')
  union={x['row']['game_id']:x['row'] for h in histories.values() for x in h};values=[]
  if m['stat']=='total':values=[r['home_points']+r['away_points'] for r in union.values()]
  elif m['stat']=='home_margin':values=[x['points_for']-x['points_against'] for x in histories['home']]
  else:values=[float(x['points_for']>x['points_against']) for x in histories['home']]
  history=dict(observations=len(values),over_hits=sum(v>m['line'] for v in values),pushes=sum(v==m['line'] for v in values),unknown=0,reported_nonparticipation=0,stat=m['stat'],line=m['line'])
  return dict(base,schema='family.oracle.football-summary.v1',history=history,features=features),dict(selected_prior_games=sorted(union),all_source_rows_retained=len(rows),opponent_adjusted_spread_model=False,ratings_missing='home_elo' not in features)
 def run(self,requests):
  if not isinstance(requests,list) or not 1<=len(requests)<=500:raise FamilyError('Pregame batch requires 1-500 requests.')
  ids=[r.get('id') for r in requests if isinstance(r,dict)]
  if len(ids)!=len(requests) or len(set(ids))!=len(ids):raise FamilyError('Unique per-request IDs required.')
  results=[]
  for request in requests:
   try:
    # Existing sealed jobs are idempotent: do not rebuild time-varying derived packets.
    old=self.repo.get('genesis','oracle-pregame-job:'+identifier(request['id']))
    if old:
     if old['request_hash']!=digest(request):raise FamilyError('Pregame sealed job request collision.')
     forecast=old['forecast'];body=dict(forecast);seal=body.pop('seal_hash',None)
     if not seal or digest(body)!=seal:raise FamilyError('Pregame forecast seal changed or missing.')
     results.append(old);continue
    assembled=self.assemble(request);c=PickResearch(self.repo)._candidate(request['candidate_id'])
    downstream=dict(id=request['id'],candidate_id=c['id'],source_id=assembled['source_id'])
    if c['league']=='NBA':forecast=OracleNBA(self.repo,self.policy).forecast(downstream)
    else:
     football=OracleFootball(self.repo,self.policy);football.install();forecast=football.forecast(downstream)
    result=dict(id=request['id'],request_hash=digest(request),status=forecast['status'],assembly=assembled,forecast=forecast,candidate_retained=True)
    if forecast['status']=='FORECAST_SEALED':self.repo.append('genesis','oracle_pregame_job','oracle-pregame-job:'+request['id'],result,now(),c['event_id'])
   except (FamilyError,ValueError,KeyError,TypeError,OSError) as exc:
    result=dict(id=request.get('id'),status='INVESTIGATION_OPEN',reason=str(exc),candidate_retained=True,estimated_win_probability=None)
    self.repo.append('genesis','oracle_pregame_investigation','oracle-pregame-pending:'+digest(dict(request=request,reason=str(exc))),result,now())
   results.append(result)
  return dict(results=results,sealed=sum(r['status']=='FORECAST_SEALED' for r in results),pending=sum(r['status']!='FORECAST_SEALED' for r in results),
   model_training_performed=False,scope=['NFL_PLAYER_PROPS','CFB_GAME_MARKETS','NBA_PLAYER_PROPS'],fortress='HOLD',vault='NO_PROMOTION')
