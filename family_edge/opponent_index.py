"""Separate, frozen NBA opponent join; original index and schedules stay untouched."""
from collections import Counter,defaultdict
from contextlib import closing
import hashlib,json,sqlite3
from pathlib import Path
from .career_archive import checked
from .domain import FamilyError,now
from .prop_dates import read_rows


def build(source_repo,index_path,expected_sha256,destination):
 parent=checked(index_path,expected_sha256);dest=Path(destination)
 if dest.exists() or dest.with_suffix('.partial').exists():raise FamilyError('Opponent index is immutable; use a new destination.')
 dest.parent.mkdir(parents=True,exist_ok=True);partial=dest.with_suffix('.partial');counts=Counter();sources=[]
 with closing(sqlite3.connect(parent.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as old,closing(sqlite3.connect(partial)) as db:
  old.row_factory=sqlite3.Row
  db.execute('CREATE TABLE metadata (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
  db.execute('CREATE TABLE opponents (season TEXT,game_id TEXT,person_id TEXT,team_id TEXT,opponent_id TEXT,is_home INTEGER,status TEXT,schedule_sha256 TEXT,PRIMARY KEY(season,game_id,person_id)) WITHOUT ROWID')
  for source in old.execute('SELECT * FROM sources ORDER BY season'):
   record=source_repo.get('genesis','prop-date-source:'+source['schedule_source'])
   if not record or record['local_sha256']!=source['schedule_sha256']:raise FamilyError('Schedule source does not bind the parent index hash.')
   schedule=read_rows(source_repo,record);groups=defaultdict(list)
   for r in schedule:groups[r['game_id']].append(r)
   joined=[]
   for r in old.execute('SELECT season,game_id,person_id,team_id,game_date,schedule_stage,date_status FROM player_games WHERE season=?',(source['season'],)):
    versions=groups.get(r['game_id'],[]);unique={(s['season'],s['game_date'],s['home_team_id'],s['away_team_id'],s['season_type']) for s in versions}
    opponent=None;home=None;status='SCHEDULE_MISSING' if not versions else 'SCHEDULE_CONFLICT'
    if len(unique)==1:
     season,day,h,a,stage=next(iter(unique))
     if season!=r['season'] or day!=r['game_date'] or stage!=r['schedule_stage'] or r['date_status']!='SOURCE_IDENTITY_DATE_AGREEMENT':status='PARENT_DATE_OR_STAGE_DISAGREEMENT'
     elif not h or not a or h==a or r['team_id'] not in (h,a):status='TEAM_IDENTITY_DISAGREEMENT'
     else:opponent=a if r['team_id']==h else h;home=int(r['team_id']==h);status='SOURCE_IDENTITY_JOINED'
    counts[status]+=1;joined.append((r['season'],r['game_id'],r['person_id'],r['team_id'],opponent,home,status,record['local_sha256']))
   db.executemany('INSERT INTO opponents VALUES (?,?,?,?,?,?,?,?)',joined);db.commit()
   sources.append(dict(season=source['season'],source_id=source['schedule_source'],sha256=record['local_sha256'],source_rows=len(schedule)))
  receipt=dict(engine='NBA_OPPONENT_INDEX_V1',built_at=now(),parent_index_sha256=expected_sha256,counts=dict(counts),sources=sources,
   individual_defensive_assignments_verified=False,current_team_membership_verified=False,complete_schedule_verified=False,fortress='HOLD',vault='NO_PROMOTION')
  db.execute('INSERT INTO metadata VALUES (?,?)',('receipt',json.dumps(receipt)))
  for table in ('opponents','metadata'):
   for action in ('INSERT','UPDATE','DELETE'):db.execute(f"CREATE TRIGGER freeze_{table}_{action} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'frozen opponent index'); END")
  db.commit()
  if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise FamilyError('Opponent index integrity check failed.')
 partial.rename(dest);receipt['sha256']=hashlib.sha256(dest.read_bytes()).hexdigest();return receipt


def lookup(path,expected_sha256,parent_sha256,person_id):
 p=checked(path,expected_sha256)
 with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
  db.row_factory=sqlite3.Row;r=json.loads(db.execute("SELECT value FROM metadata WHERE key='receipt'").fetchone()[0])
  if r['parent_index_sha256']!=parent_sha256:raise FamilyError('Opponent index belongs to a different parent history.')
  return {(r['season'],r['game_id']):dict(r) for r in db.execute('SELECT * FROM opponents WHERE person_id=?',(person_id,))}
