"""Read-only career bridges to already captured archives; never open holdouts.

These reports are retrospective evidence inventories, not pregame forecasts.
Original publication timing, current identity joins, and individual defensive
exposure cannot be inferred from a boxscore or team schedule.
"""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import sqlite3
from statistics import mean, median

from .domain import FamilyError, digest, finite, identifier, now, moment
from .prop_history import COUNT_STATS


def checked(path,expected):
 p=Path(path)
 if p.is_symlink() or not p.is_file():raise FamilyError('Archive original missing or symlinked.')
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 if h.hexdigest()!=expected:raise FamilyError('Archive SHA-256 changed.')
 return p


def summary(rows):
 values=[r['value'] for r in rows if r['status']=='MEASURED']
 return dict(source_recorded_games=len(rows),measured_games=len(values),
  participation_counts=dict(Counter(r['status'] for r in rows)),mean=mean(values) if values else None,
  median=median(values) if values else None,minimum=min(values) if values else None,maximum=max(values) if values else None)


def summarize(league,namespace,subject,stat,rows,provenance,unresolved,stage):
 ordered=sorted(rows,key=lambda r:(r['order'],r['game_id']))
 # A same-day tie at the boundary is not arbitrarily resolved as recent form.
 n=10 if league=='NBA' else 6;measured=[r for r in ordered if r['status']=='MEASURED']
 tie=len(measured)>n and measured[-n]['order']==measured[-n-1]['order']
 recent=[] if tie else measured[-n:]
 return dict(engine='ORACLE_ARCHIVE_CAREER_V1',status='ARCHIVE_CAREER_REPORTED',league=league,namespace=namespace,
  subject_id=subject,stat=stat,stage=stage,career_available=summary(ordered),
  by_season={str(y):summary([r for r in ordered if r['season']==y]) for y in sorted({r['season'] for r in ordered})},
  by_team={str(y):summary([r for r in ordered if r['team_id']==y]) for y in sorted({r['team_id'] for r in ordered})},
  by_opponent_team={str(y):summary([r for r in ordered if r['opponent_id']==y]) for y in sorted({r['opponent_id'] for r in ordered if r['opponent_id']})},
  recent_form=summary(recent),recent_boundary_tie=tie,source_provenance=provenance,
  records=ordered,unresolved=unresolved,complete_career_verified=False,
  current_roster_or_appearance_verified=False,individual_head_to_head_verified=False,
  pregame_model_input_eligible=False,historical_pregame_publication_times_verified=False,
  current_forecast_probability=None,grade=None,fortress='HOLD',vault='NO_PROMOTION',
  limitations=['All available source-recorded history, not certification of a complete career.',
   'Team opponent history does not identify a direct defensive assignment or tracked individual encounter.',
   'Names are not used for identity joins; source namespaces and producer IDs are retained.',
   'Absent source rows are unknown; DNP and missing values are never zero-imputed.',
   'Retrospective archive reports cannot masquerade as a pregame source or untouched evaluation.'])


def nba(request):
 if request['stat'] not in COUNT_STATS:raise FamilyError('Unsupported NBA archive stat.')
 p=checked(request['index_path'],request['expected_sha256']);before=date.fromisoformat(request['before_date'])
 if before>moment(now()).date():raise FamilyError('Future archive cutoff not allowed.')
 stage=request.get('stage','regular-season');codes={'regular-season':'2','playoffs':'4','preseason':'1'}
 if stage not in codes:raise FamilyError('Explicit supported NBA competition stage required.')
 rows=[];unresolved=[];opponents={}
 if request.get('opponent_index_path'):
  from .opponent_index import lookup
  opponents=lookup(request['opponent_index_path'],request['opponent_expected_sha256'],request['expected_sha256'],request['subject_id'])
 with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
  db.row_factory=sqlite3.Row
  sources=[dict(r) for r in db.execute('SELECT * FROM sources')]
  # No season restriction, team restriction, or LIMIT: a traded player's history stays together by producer ID.
  query='SELECT * FROM player_games WHERE person_id=? AND (stage_code=? OR stage_code IS NULL)'
  for r in db.execute(query,(request['subject_id'],codes[stage])):
   if r['date_status']!='SOURCE_IDENTITY_DATE_AGREEMENT' or not r['game_date'] or r['stage_code'] is None:
    unresolved.append(dict(game_id=r['game_id'],season=r['season'],reason=r['date_status'],source_rows=json.loads(r['source_rows'])));continue
   if date.fromisoformat(r['game_date'])>=before:continue
   value=json.loads(r['stats']).get(request['stat']);status='MEASURED' if r['participation']=='MEASURED_APPEARANCE' and value is not None else ('DNP' if r['participation']=='REPORTED_NON_PARTICIPATION' else 'UNKNOWN')
   rows.append(dict(game_id=r['game_id'],season=int(r['season']),team_id=r['team_id'] or 'UNKNOWN',opponent_id=opponents.get((r['season'],r['game_id']),{}).get('opponent_id'),
    opponent_join_status=opponents.get((r['season'],r['game_id']),{}).get('status','NOT_JOINED'),
    order=r['game_date'],value=value if status=='MEASURED' else None,status=status,source_rows=json.loads(r['source_rows'])))
 result=summarize('NBA','NBA_STATS',request['subject_id'],request['stat'],rows,[dict(index_sha256=request['expected_sha256'],sources=sources)],unresolved,stage)
 result['opponent_join_status']='SOURCE_SCHEDULE_JOIN_AVAILABLE' if opponents else 'NBA_INDEX_HAS_NO_OPPONENT_COLUMN_REQUIRES_SOURCE_SCHEDULE_JOIN'
 result['opponent_index_sha256']=request.get('opponent_expected_sha256')
 result['before_date_exclusive']=before.isoformat()
 return result


def references(root,manifest,league):
 path=checked(manifest['path'],manifest['sha256']);m=json.loads(path.read_text());entries=[r for r in m['references'] if r['sport']==league]
 seen=set()
 for ref in entries:
  season=ref['season']
  if league=='NFL' and (type(season) is not int or not 1999<=season<=2019):raise FamilyError('NFL archive adapter permits declared 1999-2019 sources only; protected seasons never opened.')
  if league=='CFB' and (type(season) is not int or not 2004<=season<=2025):raise FamilyError('CFB protected season not opened.')
  if ref['sha256'] in seen:continue
  seen.add(ref['sha256']);p=Path(ref['path'])
  if not p.is_absolute():
   p=(Path(root)/p)
   if not p.resolve().is_relative_to(Path(root).resolve()):raise FamilyError('Archive relative source escaped project root.')
  yield ref,checked(p,ref['sha256'])


def multi(request):
 league=request['league'];stat=request['stat'];subject=request['subject_id'];rows=[];unresolved=[];provenance=[]
 if league not in ('NFL','CFB','NHL'):raise FamilyError('Unsupported archive league.')
 allowed={'NFL':{'passing_yards','passing_tds','attempts','completions','rushing_yards','carries','rushing_tds','receiving_yards','receptions','receiving_tds','targets'},'CFB':{'points_for','points_against','total','margin'},'NHL':{'goals_for','goals_against','total','margin','shots_for','shots_against'}}
 if stat not in allowed[league]:raise FamilyError('Unsupported archive stat; college props and NHL individual exposure are unavailable in this adapter.')
 before=date.fromisoformat(request['before_date'])
 if before>moment(now()).date():raise FamilyError('Future archive cutoff not allowed.')
 for ref,p in references(request['project_root'],request['source_manifest'],league):
  provenance.append({k:ref.get(k) for k in ('sport','season','path','sha256','rights','include_original_in_delivery')})
  opener=gzip.open if p.suffix=='.gz' else open
  with opener(p,'rt',encoding='utf-8-sig',newline='') as f:
   groups=defaultdict(list)
   for i,r in enumerate(csv.DictReader(f),2):
    if league=='NFL':
     if r.get('player_id')!=subject or r.get('season_type')!='REG':continue
     # Weekly source lacks exact dates. Restrict complete seasons before cutoff year; no invented game dates.
     if int(r['season'])>=before.year:continue
     key=(r['game_id'],subject)
    elif league=='CFB':
     if subject not in (r.get('home_id'),r.get('away_id')) or r.get('season_type')!='2':continue
     if r.get('status')!='STATUS_FINAL':unresolved.append(dict(source_row=i,reason='NOT_FINAL',game_id=r.get('game_id')));continue
     key=(r['game_id'],subject)
    else:
     if r.get('team')!=subject or r.get('situation')!='all' or r.get('playoffGame')!='0':continue
     if not 2008<=int(r['season'])<=2025:continue
     key=(r['gameId'],subject)
    groups[key].append((i,r))
   for (gid,_),versions in groups.items():
    unique={digest(r):r for _,r in versions}
    if len(unique)!=1:unresolved.append(dict(game_id=gid,reason='CONFLICTING_SOURCE_VERSIONS',source_rows=[i for i,_ in versions]));continue
    r=next(iter(unique.values()))
    try:
     if league=='NFL':
      if int(r['season'])!=ref['season']:raise FamilyError('NFL row/source season disagreement.')
      order=f"{int(r['season']):04d}-W{int(r['week']):02d}";value=finite(float(r[stat]),stat);team=r['team'];opp=r['opponent_team']
     elif league=='CFB':
      if int(r['season'])!=ref['season']:raise FamilyError('CFB row/source season disagreement.')
      order=moment(r['game_date']).date().isoformat()
      if date.fromisoformat(order)>=before:continue
      home=r['home_id']==subject;pf=float(r['home_score'] if home else r['away_score']);pa=float(r['away_score'] if home else r['home_score'])
      value={'points_for':pf,'points_against':pa,'total':pf+pa,'margin':pf-pa}[stat];team=subject;opp=r['away_id'] if home else r['home_id']
     else:
      order=date(int(r['gameDate'][:4]),int(r['gameDate'][4:6]),int(r['gameDate'][6:8])).isoformat()
      if date.fromisoformat(order)>=before:continue
      pf=float(r['goalsFor']);pa=float(r['goalsAgainst'])
      value=({'goals_for':pf,'goals_against':pa,'total':pf+pa,'margin':pf-pa}.get(stat))
      if stat=='shots_for':value=float(r['shotsOnGoalFor'])
      if stat=='shots_against':value=float(r['shotsOnGoalAgainst'])
      team=subject;opp=r['opposingTeam']
     finite(value,stat)
     rows.append(dict(game_id=gid,season=int(r['season']),team_id=team,opponent_id=opp,order=order,value=value,status='MEASURED',source_sha256=ref['sha256'],source_rows=[i for i,_ in versions]))
    except (FamilyError,ValueError,TypeError,KeyError) as exc:unresolved.append(dict(game_id=gid,reason=str(exc),source_rows=[i for i,_ in versions]))
 result=summarize(league,'NFLVERSE' if league=='NFL' else ('ESPN' if league=='CFB' else 'MONEYPUCK_TEAM'),subject,stat,rows,provenance,unresolved,'regular-season')
 if league=='NFL':result['limitations'].append('NFL source lists recorded player weeks without verified appearance status; source numeric zero is a source stat claim, not proof of participation. Exact game dates unavailable; only complete prior calendar-year seasons selected.')
 if league=='NHL':result['limitations'].append('MoneyPuck.com noncommercial research only; raw source not included in checkpoint. Team goal totals do not establish shootout winners or player-versus-defenseman exposure.')
 return result


class CareerArchive:
 def __init__(self,repo):self.repo=repo
 def report(self,request):
  if not isinstance(request,dict):raise FamilyError('Archive request must be an object.')
  required={'id','league','subject_id','stat','before_date'}
  allowed=required|({'index_path','expected_sha256','stage','opponent_index_path','opponent_expected_sha256'} if request.get('league')=='NBA' else {'project_root','source_manifest'})
  if not required<=set(request) or set(request)-allowed:raise FamilyError('Unknown archive input, including market/probability overrides.')
  identifier(request['id'])
  if not isinstance(request['subject_id'],str) or not request['subject_id'].strip():raise FamilyError('Exact producer identity required.')
  key='oracle-archive-career:'+request['id'];old=self.repo.get('genesis',key)
  if old:
   body=dict(old);seal=body.pop('seal_hash',None)
   if seal!=digest(body) or old['request_hash']!=digest(request):raise FamilyError('Immutable archive report collision.')
   return old
  result=nba(request) if request['league']=='NBA' else multi(request)
  result.update(id=request['id'],request_hash=digest(request),issued_at=now(),candidate_retained=True)
  result['seal_hash']=digest(result)
  return self.repo.append('genesis','oracle_archive_career',key,result,result['issued_at'])
