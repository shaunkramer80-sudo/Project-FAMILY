"""Event-bound roster identities and source-linked tracked encounter claims.

Byte agreement and consistent producer identities do not establish independent
human review, appearance, assignment, data completeness or predictive validity.
"""
from collections import defaultdict
from contextlib import closing
from datetime import timedelta
from pathlib import Path
import csv,hashlib,io,json,sqlite3,re
from .domain import FamilyError,digest,identifier,moment,now,finite
from .oracle_pregame import OraclePregame
from .pick_research import PickResearch
from .player_context import parse_crosswalk,identity_links,name_key
from .career_archive import checked

SPORT_PATHS={'NBA':'basketball/nba','NFL':'football/nfl','CFB':'football/college-football','NHL':'hockey/nhl'}


def source(repo,sid,_seen=None):
 seen=set(_seen or ())
 if sid in seen or len(seen)>=8:raise FamilyError('Source derivation cycle or excessive depth.')
 seen.add(sid)
 s=repo.get('public','source:'+identifier(sid)) or repo.get('genesis','source:'+sid)
 if not s:raise FamilyError('Capture the original source first.')
 if not isinstance(s.get('local_sha256'),str) or not re.fullmatch(r'[a-f0-9]{64}',s['local_sha256']):raise FamilyError('Invalid original source hash.')
 p=repo.root/'raw'/s['local_sha256']
 if p.is_symlink() or not p.is_file():raise FamilyError('Source original unavailable.')
 raw=p.read_bytes()
 if len(raw)>10_000_000 or hashlib.sha256(raw).hexdigest()!=s['local_sha256']:raise FamilyError('Source original changed or exceeds bound.')
 if moment(s['public_available_at'])>moment(s['captured_at']) or moment(s['captured_at'])>moment(now()):raise FamilyError('Inconsistent source knowledge dates.')
 parents=s.get('parent_source_hashes',{})
 if not isinstance(parents,dict) or len(parents)>1000:raise FamilyError('Invalid bounded source derivation parents.')
 for parent,expected in parents.items():
  ps,_=source(repo,parent,seen)
  if ps['local_sha256']!=expected:raise FamilyError('Derived-source parent hash changed.')
 return s,raw


def fresh(s):
 if moment(now())-moment(s['captured_at'])>timedelta(minutes=60):raise FamilyError('Current event/roster capture is stale; refresh rather than relabel it current.')


def flatten(items):
 if not isinstance(items,list):raise FamilyError('Roster athletes must be a list.')
 for item in items:
  if not isinstance(item,dict):raise FamilyError('Malformed roster entry.')
  if 'items' in item:yield from flatten(item['items'])
  else:yield item


def parse_roster(payload,team_id):
 if str(payload.get('team',{}).get('id'))!=team_id:raise FamilyError('Roster team ID disagrees.')
 groups=defaultdict(list)
 for index,p in enumerate(flatten(payload.get('athletes',[]))):
  if not isinstance(p.get('id'),str) or not p['id'] or not p.get('displayName'):raise FamilyError('Roster lacks stable producer IDs/names.')
  groups[p['id']].append((index,p))
 players=[];unresolved=[]
 for pid,vs in groups.items():
  versions={digest(v):v for _,v in vs}
  if len(versions)!=1:unresolved.append(dict(player_id=pid,reason='CONFLICTING_ROSTER_VERSIONS',candidate_retained=True));continue
  p=next(iter(versions.values()))
  players.append(dict(player_id=pid,name=p['displayName'],team_id=team_id,position=(p.get('position') or {}).get('abbreviation') if isinstance(p.get('position') or {},dict) else None,
   source_active_claim=p.get('active'),source_status=p.get('status',{}),source_rows=[i for i,_ in vs],confirmed_appearance=False))
 return players,unresolved


def event(payload,event_id):
 matches=[e for e in payload.get('events',[]) if str(e.get('id'))==event_id]
 if not matches and str(payload.get('header',{}).get('id'))==event_id:matches=[payload['header']]
 if len(matches)!=1:raise FamilyError('Event source is missing or ambiguous.')
 e=matches[0];cs=e.get('competitions',[])
 if len(cs)!=1:raise FamilyError('Event competition is ambiguous.')
 c=cs[0];teams={r['homeAway']:str(r['team']['id']) for r in c['competitors']}
 if set(teams)!={'home','away'} or teams['home']==teams['away']:raise FamilyError('Explicit distinct event teams required.')
 state=c.get('status',e.get('status',{})).get('type',{}).get('state')
 return dict(event_id=event_id,starts_at=c.get('date',e.get('date')),teams=teams,state=state)


def checked_binding(repo,binding_id,candidate_id,namespace,subject_id,as_of):
 b=repo.get('genesis','matchup-binding:'+identifier(binding_id))
 if not b:raise FamilyError('Current identity binding missing.')
 body=dict(b);seal=body.pop('seal_hash',None)
 if seal!=digest(body):raise FamilyError('Identity binding seal changed.')
 if b['status']!='IDENTITY_BOUND_RESEARCH_ASSUMPTION' or b['candidate_id']!=candidate_id or b['history_namespace']!=namespace or b['history_player_id']!=subject_id:raise FamilyError('Identity binding does not establish this exact research join.')
 if moment(b['issued_at'])>moment(as_of) or moment(as_of)-moment(b['roster_captured_at'])>timedelta(minutes=60) or moment(as_of)-moment(b['event_captured_at'])>timedelta(minutes=60):raise FamilyError('Identity binding is unavailable or stale.')
 # Original sources remain available for provenance; a changed object invalidates the join.
 for sid,expected in b['source_hashes'].items():
  s,_=source(repo,sid)
  if s['local_sha256']!=expected:raise FamilyError('Identity binding source changed.')
 return b


class MatchupInputs:
 def __init__(self,repo,policy):
  self.repo,self.policy=repo,policy;self._history_cache={}
 def history_names(self,path,expected):
  p=Path(path)
  if p.is_symlink():raise FamilyError('History index must not be symlinked.')
  st=p.stat();key=(str(p.resolve()),expected,st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
  if key in self._history_cache:return self._history_cache[key]
  p=checked(p,expected);names=defaultdict(set)
  with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
   for pid,name in db.execute('SELECT person_id,name FROM names'):names[pid].add(name)
  self._history_cache={key:names};return names
 def bind(self,q):
  required={'id','candidate_id','roster_source_id','event_source_id','player_id','history_namespace','history_player_id'}
  allowed=required|{'crosswalk_source_id','history_index_path','history_expected_sha256'}
  if not isinstance(q,dict) or not required<=set(q) or set(q)-allowed:raise FamilyError('Strict roster binding request required; caller verified flags are not accepted.')
  identifier(q['id']);key='matchup-binding:'+q['id'];old=self.repo.get('genesis',key)
  if old:
   body=dict(old);seal=body.pop('seal_hash',None)
   if seal!=digest(body) or old['request_hash']!=digest(q):raise FamilyError('Immutable binding request collision.')
   return old
  issued=now();c=PickResearch(self.repo)._candidate(q['candidate_id']);sources={}
  result=dict(id=q['id'],candidate_id=c['id'],league=c['league'],issued_at=issued,request_hash=digest(q),
   history_namespace=q['history_namespace'],history_player_id=q['history_player_id'],current_namespace='ESPN',current_player_id=q['player_id'],
   candidate_retained=True,independently_verified=False,confirmed_appearance=False,expected_workload=None,fortress='HOLD',vault='NO_PROMOTION')
  try:
   if c['league'] not in SPORT_PATHS or c['league']=='CFB' or c['market_type']!='player_prop':raise FamilyError('Player binding supports NFL/NBA/NHL props; college props remain excluded.')
   if c['market_identity']['participant']!=q['player_id']:raise FamilyError('Candidate and current producer player ID disagree.')
   if moment(issued)>=moment(c['starts_at'])-timedelta(minutes=self.policy.cutoff_minutes):raise FamilyError('Identity binding must precede forecast cutoff.')
   rs,rr=source(self.repo,q['roster_source_id']);es,er=source(self.repo,q['event_source_id']);fresh(rs);fresh(es)
   for s,sid in ((rs,q['roster_source_id']),(es,q['event_source_id'])):sources[sid]=s['local_sha256']
   path='/apis/site/v2/sports/'+SPORT_PATHS[c['league']]+'/'
   if path not in rs.get('url','') or path not in es.get('url',''):raise FamilyError('Source locator does not claim the candidate sport.')
   game=event(json.loads(er),c['event_id'])
   if moment(game['starts_at'])!=moment(c['starts_at']) or game['state']!='pre':raise FamilyError('Event start disagrees or source is not pregame.')
   roster=json.loads(rr);tid=str(roster.get('team',{}).get('id'))
   if tid not in game['teams'].values():raise FamilyError('Roster team does not participate in this event.')
   players,unresolved=parse_roster(roster,tid);matches=[p for p in players if p['player_id']==q['player_id']]
   if len(matches)!=1:raise FamilyError('Current player ID is absent or disputed in captured roster.')
   player=matches[0];link=None
   if name_key(c['player'])!=name_key(player['name']):raise FamilyError('Candidate name disagrees with its current producer ID; retain for identity repair.')
   if q['history_namespace']=='ESPN':
    if q['history_player_id']!=q['player_id']:raise FamilyError('Same-namespace producer IDs cannot be substituted.')
    method='SAME_PRODUCER_ID_EVENT_AND_ROSTER_AGREEMENT'
   elif c['league']=='NBA' and q['history_namespace']=='NBA_STATS':
    xs,xraw=source(self.repo,q['crosswalk_source_id']);sources[q['crosswalk_source_id']]=xs['local_sha256'];names=self.history_names(q['history_index_path'],q['history_expected_sha256'])
    season=str(roster.get('season',{}).get('year',''))
    link=identity_links(parse_crosswalk(xraw),dict(team_id=tid,reported_players=[dict(person_id=player['player_id'],name=player['name'])]),season,names,q['crosswalk_source_id'])[0]
    if not link['research_join_allowed'] or link['NBA_STATS_person_id']!=q['history_player_id']:raise FamilyError('Cross-provider link is missing, nonunique, or disagrees with roster/history evidence.')
    method='SOURCE_CROSSWALK_ROSTER_AND_HISTORY_AGREEMENT'
    result['history_index_sha256']=q['history_expected_sha256']
   else:raise FamilyError('No verified source-specific cross-provider adapter; keep identity investigation open.')
   result.update(status='IDENTITY_BOUND_RESEARCH_ASSUMPTION',source_hashes=sources,event=game,player=player,team_id=tid,
    roster_captured_at=rs['captured_at'],event_captured_at=es['captured_at'],method=method,cross_provider_link=link,
    publisher_update_time_verified=False,source_claims_not_independent_verification=True)
  except (FamilyError,ValueError,KeyError,TypeError,OSError) as exc:result.update(status='INVESTIGATION_OPEN',reason=str(exc),source_hashes=sources)
  result['seal_hash']=digest(result)
  return self.repo.append('genesis','matchup_identity_binding',key,result,issued,c['event_id'])
 def bind_batch(self,requests):
  if not isinstance(requests,list) or not 1<=len(requests)<=1000:raise FamilyError('Binding batch needs 1-1000 jobs.')
  ids=[q.get('id') for q in requests if isinstance(q,dict)]
  if len(ids)!=len(requests) or len(set(ids))!=len(ids):raise FamilyError('Unique binding request IDs required.')
  results=[]
  for q in requests:
   try:results.append(self.bind(q))
   except (FamilyError,ValueError,KeyError,TypeError) as exc:results.append(dict(status='INVESTIGATION_OPEN',request=q,reason=str(exc),candidate_retained=True))
  return dict(results=results,bound=sum(r['status']=='IDENTITY_BOUND_RESEARCH_ASSUMPTION' for r in results),pending=sum(r['status']!='IDENTITY_BOUND_RESEARCH_ASSUMPTION' for r in results),confirmed_appearances=0,fortress='HOLD',vault='NO_PROMOTION')
 def encounter_context(self,q):
  if not isinstance(q,dict) or set(q)!={'id','candidate_id','identity_binding_id','tracking_source_id','opponent_roster_source_id'}:raise FamilyError('Strict current encounter-context request required.')
  identifier(q['id']);key='current-encounter-context:'+q['id'];old=self.repo.get('genesis',key)
  if old:
   body=dict(old);seal=body.pop('seal_hash',None)
   if seal!=digest(body) or old['request_hash']!=digest(q):raise FamilyError('Immutable current encounter context collision.')
   return old
  issued=now()
  try:
   c=PickResearch(self.repo)._candidate(q['candidate_id'])
   if c['league']!='NHL':raise FamilyError('Saved-shot context adapter is NHL-only; other sports need their own tracked source.')
   if moment(issued)>=moment(c['starts_at'])-timedelta(minutes=self.policy.cutoff_minutes):raise FamilyError('Current encounter context must precede forecast cutoff.')
   pid=c['market_identity']['participant'];b=checked_binding(self.repo,q['identity_binding_id'],c['id'],'ESPN',pid,issued)
   os,raw=source(self.repo,q['opponent_roster_source_id']);fresh(os);roster=json.loads(raw);tid=str(roster.get('team',{}).get('id'))
   if tid==b['team_id'] or tid not in b['event']['teams'].values():raise FamilyError('Opponent roster is not the opposing team in this event.')
   if '/sports/hockey/nhl/' not in os.get('url',''):raise FamilyError('Opponent source does not claim NHL roster context.')
   players,disputes=parse_roster(roster,tid);goalies=[p for p in players if p['position']=='G'];goalie_ids={p['player_id'] for p in goalies}
   ts,traw=source(self.repo,q['tracking_source_id']);packet=json.loads(traw)
   if set(packet)!={'schema','league','namespace','outcome_unit','records'} or packet['schema']!='family.tracked-encounters.v1' or packet['league']!='NHL' or packet['namespace']!='ESPN' or packet['outcome_unit']!='PLAYER_ENCOUNTER':raise FamilyError('Exact NHL saved-shot encounter source required.')
   if not ts.get('parent_source_hashes') or ts.get('derivation')!='EXACT_EXPLICIT_ESPN_SHOOTER_SAVER_PAIRS_V1':raise FamilyError('Context requires the source-linked NHL saved-shot adapter; no caller assertion shortcut.')
   rows=packet['records'];mine=[(i,r) for i,r in enumerate(rows) if r['subject_id']==pid];as_goalie=[(i,r) for i,r in enumerate(rows) if r['opponent_id']==pid]
   def describe(selected):
    return dict(recorded_pair_games=len(selected),distinct_games=len({r['game_id'] for _,r in selected}),explicit_saved_shots=sum(r['outcomes']['saved_shots_on_goal'] for _,r in selected),source_record_indices=[i for i,_ in selected])
   result=dict(status='CURRENT_ENCOUNTER_CONTEXT_SEALED',measure='saved_shots_on_goal',outcome_scope='EXPLICIT_SAVED_SHOTS_ONLY_NOT_TOTAL_SOG',
    current_identity_binding_id=q['identity_binding_id'],player_id=pid,team_id=b['team_id'],opponent_team_id=tid,
    source_id=q['tracking_source_id'],source_sha256=ts['local_sha256'],opponent_roster_source_id=q['opponent_roster_source_id'],opponent_roster_sha256=os['local_sha256'],
    own_roster_captured_at=b['roster_captured_at'],opponent_roster_captured_at=os['captured_at'],as_shooter=describe(mine),as_goalie=describe(as_goalie),
    possible_opposing_roster_goalies=[dict(player_id=g['player_id'],name=g['name'],confirmed_starter=False,recorded_direct_history=describe([(i,r) for i,r in mine if r['opponent_id']==g['player_id']])) for g in goalies],
    scope='SOURCE_RECORDED_PAIRS_IN_ACQUIRED_GAME_COHORT_NOT_COMPLETE_CAREER',complete_career_verified=False,
    historical_source_cohort_selection_bias=True,confirmed_appearance=False,confirmed_future_assignment=False,
    valid_as_total_SOG_or_win_probability=False,model_probability=None,grade=None,forecast_created=False,opponent_roster_disputes=disputes)
  except (FamilyError,ValueError,KeyError,TypeError,OSError) as exc:result=dict(status='INVESTIGATION_OPEN',reason=str(exc),candidate_retained=True)
  result.update(id=q['id'],candidate_id=q['candidate_id'],issued_at=issued,request_hash=digest(q),fortress='HOLD',vault='NO_PROMOTION')
  result['seal_hash']=digest(result)
  return self.repo.append('genesis','current_encounter_context',key,result,issued)
 def track(self,q):
  if not isinstance(q,dict) or set(q)!={'id','candidate_id','career_source_id','tracking_source_ids','identity_binding_id'}:raise FamilyError('Strict tracked encounter handoff required.')
  identifier(q['id']);issued=now();key='tracked-handoff:'+q['id'];old=self.repo.get('genesis',key)
  if old:
   body=dict(old);seal=body.pop('seal_hash',None)
   if seal!=digest(body) or old['request_hash']!=digest(q):raise FamilyError('Immutable tracked handoff collision.')
   return old
  try:
   ids=q['tracking_source_ids']
   if not isinstance(ids,list) or not 1<=len(ids)<=50 or len(set(ids))!=len(ids):raise FamilyError('Supply 1-50 distinct captured tracked-evidence sources; no team-proxy fallback.')
   career_source,p=OraclePregame(self.repo,self.policy).original(q['career_source_id'])
   if p['data_use']!='prospective_public_features':raise FamilyError('Historical replay cannot become a prospective tracked handoff.')
   binding=checked_binding(self.repo,q['identity_binding_id'],q['candidate_id'],p['namespace'],p['target']['subject_id'],issued)
   if binding['league']!=p['league']:raise FamilyError('Tracking and identity binding league disagree.')
   records=defaultdict(list);hashes={}
   for sid in ids:
    s,raw=source(self.repo,sid);e=json.loads(raw);hashes[sid]=s['local_sha256']
    if set(e)!={'schema','league','namespace','outcome_unit','records'} or e['schema']!='family.tracked-encounters.v1' or e['league']!=p['league'] or e['namespace']!=p['namespace'] or e['outcome_unit']!=p['unit']:raise FamilyError('Tracked source schema/sport/namespace/outcome unit disagrees.')
    if not isinstance(e['records'],list) or not 1<=len(e['records'])<=100000:raise FamilyError('Bounded nonempty tracked records required.')
    for i,r in enumerate(e['records']):
     if set(r)!={'game_id','subject_id','opponent_id','exposure','outcomes'}:raise FamilyError('Tracked record has missing/unknown fields; verified flags cannot be supplied.')
     if not isinstance(r['exposure'],dict) or not isinstance(r['outcomes'],dict):raise FamilyError('Tracked exposure/outcomes must be structured objects.')
     records[(r['game_id'],r['subject_id'],r['opponent_id'])].append((sid,i,r))
   trace=[]
   for r in p['rows']:
    if r['status']!='MEASURED':continue
    versions=records.get((r['game_id'],r['subject_id'],r['opponent_id']),[])
    values={digest(x):x for _,_,x in versions}
    if len(values)!=1:raise FamilyError('Every measured encounter needs a unique source-linked tracking record; missing/conflicting evidence retained.')
    record=next(iter(values.values()));ex=record['exposure']
    if ex!=r['exposure'] or ex.get('kind') not in ('INDIVIDUAL_TRACKED','UNIT_TRACKED'):raise FamilyError('Recorded tracked exposure disagrees; team history is not defensive tracking.')
    if finite(ex['amount'],'tracked exposure')<=0:raise FamilyError('Tracked exposure must be positive.')
    value=record['outcomes'].get(p['stat'])
    if type(value) not in (int,float) or finite(value,'tracked outcome')!=r['value']:raise FamilyError('Outcome disagrees with captured tracking source; game totals cannot be substituted for encounter totals.')
    trace.append(dict(observation_id=r['observation_id'],source_rows=[dict(source_id=sid,row=i) for sid,i,_ in versions]))
   if not trace:raise FamilyError('No measured source-linked tracked encounters.')
   from .oracle_career import OracleCareer
   career=OracleCareer(self.repo,self.policy).run(dict(id=q['id']+':career',candidate_id=q['candidate_id'],career_source_id=q['career_source_id'],identity_binding_id=q['identity_binding_id']))
   if career['status']!='CAREER_MATCHUP_SEALED':raise FamilyError(career.get('reason','Career handoff unresolved.'))
   result=dict(status='TRACKED_SOURCE_HANDOFF_SEALED',career=career,tracking_sources=hashes,source_row_trace=trace,
    tracking_origin_independently_verified=False,recorded_assignment_not_future_assignment=True,verified_scope='ORIGINAL_BYTE_AND_EXACT_IDENTITY_VALUE_AGREEMENT_ONLY')
  except (FamilyError,ValueError,KeyError,TypeError,OSError) as exc:result=dict(status='INVESTIGATION_OPEN',reason=str(exc),candidate_retained=True)
  result.update(id=q['id'],candidate_id=q['candidate_id'],issued_at=issued,request_hash=digest(q),fortress='HOLD',vault='NO_PROMOTION')
  result['seal_hash']=digest(result)
  return self.repo.append('genesis','tracked_matchup_handoff',key,result,issued)
