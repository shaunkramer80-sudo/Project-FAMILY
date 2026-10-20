"""Paired saved-shot encounters from captured ESPN NHL play records.

This is a narrower measure than total SOG: goal events without an explicit
paired saver are not assigned a goalie. No optical tracking or future defensive
assignment is claimed. Original events and exclusions remain traceable.
"""
from collections import defaultdict,Counter
from datetime import timedelta
import json
from .domain import FamilyError,digest,moment,now,identifier
from .matchup_inputs import source


def extract(payload):
 h=payload.get('header',{});gid=str(h.get('id',''));competitions=h.get('competitions',[])
 if not gid or len(competitions)!=1:raise FamilyError('NHL event header missing or ambiguous.')
 c=competitions[0]
 if c.get('status',{}).get('type',{}).get('state')!='post':raise FamilyError('Historical encounter extraction requires a completed source game.')
 teams={str(x['team']['id']) for x in c['competitors']}
 if len(teams)!=2:raise FamilyError('Distinct historical teams required.')
 start=c.get('date');moment(start)
 groups=defaultdict(list);quarantine=[];counts=Counter();times=[]
 plays=payload.get('plays',[])
 if not isinstance(plays,list) or len(plays)>5000:raise FamilyError('Bounded source play list required.')
 for i,p in enumerate(plays):
  if p.get('wallclock'):
   try:times.append(moment(p['wallclock']))
   except (FamilyError,ValueError,TypeError):pass
  key=str(p.get('id',''))
  if not key:quarantine.append(dict(source_row=i,reason='MISSING_PLAY_ID'));continue
  groups[key].append((i,p))
 pairs=defaultdict(list)
 for pid,versions in groups.items():
  unique={digest(p):p for _,p in versions}
  if len(unique)!=1:quarantine.append(dict(play_id=pid,source_rows=[i for i,_ in versions],reason='CONFLICTING_PLAY_VERSIONS'));continue
  p=next(iter(unique.values()));kind=p.get('type',{}).get('abbreviation');period=p.get('period',{}).get('number')
  if kind!='shot-on-goal':
   counts['GOAL_EVENT_EXCLUDED_FROM_SAVED_SHOT_MEASURE' if kind=='goal' else 'OTHER_PLAY_NOT_SAVED_SHOT']+=1;continue
  if type(period) is not int or not 1<=period<=4:quarantine.append(dict(play_id=pid,reason='SHOOTOUT_OR_UNKNOWN_PERIOD_EXCLUDED'));continue
  shooters={str(x.get('athlete',{}).get('id','')) for x in p.get('participants',[]) if x.get('type')=='shooter'}
  savers={str(x.get('athlete',{}).get('id','')) for x in p.get('participants',[]) if x.get('type')=='saver'}
  if len(shooters)!=1 or len(savers)!=1 or '' in shooters|savers or shooters==savers:quarantine.append(dict(play_id=pid,reason='MISSING_OR_AMBIGUOUS_EXPLICIT_SHOOTER_SAVER'));continue
  shooter=next(iter(shooters));saver=next(iter(savers));tid=str(p.get('team',{}).get('id',''))
  if tid not in teams:quarantine.append(dict(play_id=pid,reason='SHOT_TEAM_NOT_IN_GAME'));continue
  other=next(iter(teams-{tid}));pairs[(shooter,saver,tid,other)].append(dict(play_id=pid,source_rows=[i for i,_ in versions]))
 records=[];trace=[]
 for (shooter,saver,team,opponent),events in sorted(pairs.items()):
  records.append(dict(game_id=gid,subject_id=shooter,opponent_id=saver,exposure=dict(kind='INDIVIDUAL_TRACKED',amount=len(events),unit='explicit_saved_shot_events'),outcomes=dict(saved_shots_on_goal=len(events))))
  trace.append(dict(record_index=len(records)-1,subject_team_id=team,opponent_team_id=opponent,plays=events))
 return dict(game_id=gid,starts_at=start,latest_recorded_play_at=max(times).isoformat() if times else None,records=records,trace=trace,quarantine=quarantine,counts=dict(counts),
  outcome_scope='EXPLICIT_SAVED_SHOTS_ONLY_NOT_TOTAL_SOG',historical_publication_time_verified=False,complete_play_coverage_verified=False)


def normalize(repo,request):
 if not isinstance(request,dict) or set(request)!={'id','source_ids'}:raise FamilyError('NHL normalization requires id and captured source_ids only.')
 identifier(request['id'])
 ids=request['source_ids']
 if not isinstance(ids,list) or not 1<=len(ids)<=500 or len(set(ids))!=len(ids):raise FamilyError('Declare 1-500 distinct captured historical NHL summaries.')
 key='nhl-encounters:'+request['id'];old=repo.get('genesis',key)
 if old:
  body=dict(old);seal=body.pop('seal_hash',None)
  if seal!=digest(body) or old['request_hash']!=digest(request):raise FamilyError('Immutable encounter normalization collision.')
  return old
 records=[];trace=[];gids=set();parents={};pending=[];counts=Counter();game_versions=defaultdict(list)
 for sid in ids:
  try:
   s,raw=source(repo,sid)
   if '/sports/hockey/nhl/summary' not in s.get('url',''):raise FamilyError('Source locator does not claim an NHL game summary.')
   result=extract(json.loads(raw));gid=result['game_id']
   if moment(result['starts_at'])>=moment(now()):raise FamilyError('Future game cannot contribute historical encounters.')
   game_versions[gid].append((sid,s,result))
  except (FamilyError,ValueError,KeyError,TypeError,OSError) as exc:pending.append(dict(source_id=sid,reason=str(exc),candidate_retained=True))
 for gid,versions in sorted(game_versions.items()):
  if len({s['local_sha256'] for _,s,_ in versions})!=1:
   pending.append(dict(game_id=gid,source_ids=[sid for sid,_,_ in versions],reason='CONFLICTING_GAME_SOURCE_REVISIONS',candidate_retained=True));continue
  sid,s,result=versions[0]
  if len(versions)>1:pending.append(dict(game_id=gid,reason='IDENTICAL_GAME_SOURCE_ALIASES_COLLAPSED',candidate_retained=True))
  gids.add(gid);parents[sid]=s['local_sha256'];offset=len(records);records.extend(result['records'])
  trace.extend(dict(t,record_index=t['record_index']+offset,source_id=sid,source_sha256=s['local_sha256'],game_id=gid,starts_at=result['starts_at'],latest_recorded_play_at=result['latest_recorded_play_at']) for t in result['trace'])
  counts.update(result['counts']);pending.extend(dict(source_id=sid,**q,candidate_retained=True) for q in result['quarantine'])
 packet=dict(schema='family.tracked-encounters.v1',league='NHL',namespace='ESPN',outcome_unit='PLAYER_ENCOUNTER',records=records)
 raw=json.dumps(packet,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
 if len(raw)>10_000_000:raise FamilyError('Split normalized encounter sources at the 10 MB downstream bound; originals remain retained.')
 sha=repo.put_raw(raw);issued=now();sid='B32_NHL_ENCOUNTERS_'+digest(dict(request=request,sha=sha))[:24]
 repo.append('genesis','acquired_source','source:'+sid,dict(id=sid,local_sha256=sha,captured_at=issued,public_available_at=issued,byte_count=len(raw),parent_source_hashes=parents,
  derivation='EXACT_EXPLICIT_ESPN_SHOOTER_SAVER_PAIRS_V1',trust='DERIVED_SOURCE_CLAIMS_NOT_INDEPENDENT_VERIFICATION',publisher_identity_verified=False,source_record_trace=trace),issued)
 result=dict(id=request['id'],request_hash=digest(request),issued_at=issued,status='ENCOUNTER_SOURCE_READY' if records else 'INVESTIGATION_OPEN',source_id=sid,source_sha256=sha,
  games=len(gids),encounter_records=len(records),paired_saved_shot_events=sum(r['exposure']['amount'] for r in records),distinct_shooters=len({r['subject_id'] for r in records}),distinct_goalies=len({r['opponent_id'] for r in records}),quarantine=pending,source_claim_counts=dict(counts),source_record_trace=trace,
  outcome_scope='EXPLICIT_SAVED_SHOTS_ONLY_NOT_TOTAL_SOG',independent_tracking_verification=False,confirmed_future_assignments=0,forecasts_created=0,fortress='HOLD',vault='NO_PROMOTION')
 result['seal_hash']=digest(result);return repo.append('genesis','nhl_encounter_source',key,result,issued)
