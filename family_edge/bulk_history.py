"""Bulk NBA source index. Exact identities stay in their producer namespace.

This derived SQLite file belongs to GENESIS research, never PublicReader.
Original bytes remain authoritative; conflicted records retain row references.
"""
import csv
from collections import Counter, defaultdict
from datetime import date
import hashlib
import io
import json
from pathlib import Path
import sqlite3

from .domain import FamilyError, digest, identifier, now
from .prop_dates import read_rows
from .prop_history import COUNT_STATS, classify

STATS = tuple(sorted(COUNT_STATS))
STAGE_COMPARISON = {'1':'preseason','2':'regular-season','3':'all-star',
                    '4':'playoffs','5':'play-in','6':'nba-cup'}


def checked_player_rows(repo, source):
    p = repo.root/'raw'/source['local_sha256']
    if p.is_symlink() or not p.is_file(): raise FamilyError('Player original unavailable.')
    raw = p.read_bytes()
    if hashlib.sha256(raw).hexdigest() != source['local_sha256']:
        raise FamilyError('Player original changed.')
    return list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))


class BulkHistory:
    def __init__(self, repo): self.repo = repo

    def build(self, manifest, destination):
        identifier(manifest['id'])
        if manifest.get('league') != 'NBA' or manifest.get('namespace') != 'NBA_STATS':
            raise FamilyError('Only NBA_STATS identities are supported; other leagues/namespaces require their own adapters.')
        pairs = manifest.get('seasons')
        if not isinstance(pairs,list) or not 1 <= len(pairs) <= 50:
            raise FamilyError('Declare 1–50 explicit season/source pairs.')
        resolved = []; seen = {}; aliases = []
        for pair in pairs:
            y = pair.get('season')
            if not isinstance(y,str) or not y.isdigit(): raise FamilyError('Explicit season-ending label required.')
            player = self.repo.get('genesis','prop-history-source:'+identifier(pair['player_source_id']))
            schedule = self.repo.get('genesis','prop-date-source:'+identifier(pair['schedule_source_id']))
            if not player or not schedule: raise FamilyError('Capture both source originals first.')
            signature = (player['local_sha256'],schedule['local_sha256'])
            if y in seen:
                if seen[y] != signature: raise FamilyError('Conflicting season revisions need an explicit reconciliation; no overwrite.')
                aliases.append(pair);continue
            seen[y] = signature;resolved.append((pair,player,schedule))
        dest = Path(destination)
        if dest.exists() or dest.with_suffix(dest.suffix+'.partial').exists():
            raise FamilyError('Bulk checkpoints are immutable; choose a new output path.')
        dest.parent.mkdir(parents=True,exist_ok=True)
        partial = dest.with_suffix(dest.suffix+'.partial')
        reports = []; built_at = now()
        with sqlite3.connect(partial) as db:
            db.execute('PRAGMA journal_mode=DELETE')
            db.execute('CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID')
            db.execute('CREATE TABLE sources (season TEXT PRIMARY KEY, player_source TEXT, schedule_source TEXT, player_sha256 TEXT, schedule_sha256 TEXT) WITHOUT ROWID')
            db.execute('CREATE TABLE names (person_id TEXT, name TEXT, PRIMARY KEY(person_id,name)) WITHOUT ROWID')
            db.execute('CREATE TABLE teams (team_id TEXT, name TEXT, abbreviation TEXT, PRIMARY KEY(team_id,name,abbreviation)) WITHOUT ROWID')
            db.execute('''CREATE TABLE player_games (
                season TEXT, game_id TEXT, person_id TEXT, team_id TEXT,
                stage_code TEXT, schedule_stage TEXT, game_date TEXT, date_status TEXT,
                participation TEXT, minutes TEXT, stats TEXT, stat_issues TEXT, source_rows TEXT,
                PRIMARY KEY(season,game_id,person_id)) WITHOUT ROWID''')
            for pair,player,schedule in resolved:
                year = pair['season']; players = checked_player_rows(self.repo,player)
                schedules = read_rows(self.repo,schedule)
                if any(r['season'] != year for r in players+schedules):
                    raise FamilyError('Declared source season disagrees; do not merge mixed-year sources.')
                sg = defaultdict(list)
                for r in schedules: sg[r['game_id']].append(r)
                groups = defaultdict(list); unidentified = []
                for i,r in enumerate(players,2):
                    if not r['person_id'].strip() or not r['game_id'].strip():
                        unidentified.append(i);continue
                    groups[(r['game_id'],r['person_id'])].append((i,r))
                counts = Counter(); date_counts = Counter(); stages = Counter(); inserted = []
                for (game,person),versions in groups.items():
                    unique = {digest(r):r for _,r in versions}
                    counts['identical_duplicate_rows'] += len(versions)-len(unique)
                    r = next(iter(unique.values()))
                    for _,v in versions:
                        db.execute('INSERT OR IGNORE INTO names VALUES (?,?)',(person,(v['first_name']+' '+v['family_name']).strip()))
                        db.execute('INSERT OR IGNORE INTO teams VALUES (?,?,?)',(v['team_id'],(v.get('team_city','')+' '+v.get('team_name','')).strip(),v.get('team_tricode','')))
                    matches = sg.get(game,[]); keys = {(x['season'],x['season_type'],x['game_date'],x['home_team_id'],x['away_team_id']) for x in matches}
                    day = None; phase = None; date_status = 'GAME_ID_UNMATCHED'
                    if len(keys)>1: date_status = 'CONFLICTING_SCHEDULE_ROWS'
                    elif len(keys)==1:
                        s = matches[0];phase = s['season_type'];date_status = 'SOURCE_IDENTITY_DATE_AGREEMENT'
                        try:
                            parsed = date.fromisoformat(s['game_date'])
                            if parsed.isoformat()!=s['game_date']: raise ValueError()
                        except ValueError: date_status = 'INVALID_DATE'
                        if any(v['team_id'] not in (s['home_team_id'],s['away_team_id']) for _,v in versions):
                            date_status = 'TEAM_DISAGREEMENT'
                        if any(STAGE_COMPARISON.get(v['season_type_id']) != phase for _,v in versions):
                            date_status = 'DECLARED_STAGE_DISAGREEMENT'
                        if date_status == 'SOURCE_IDENTITY_DATE_AGREEMENT':day=s['game_date']
                        stages[(r['season_type_id'],phase)] += 1
                    values = {}; issues = {}
                    if len(unique)>1:
                        participation='DISPUTED_PLAYER_GAME_VERSIONS';team=None;minutes=None
                        issues={'all':'DISPUTED_PLAYER_GAME_VERSIONS'}
                    else:
                        team=r['team_id'];minutes=r['minutes']
                        participation=classify(dict(r,points='0'),'points')[0]
                        for stat in STATS:
                            status,value=classify(r,stat);values[stat]=value
                            if status != 'MEASURED_APPEARANCE':issues[stat]=status
                    counts[participation]+=1;date_counts[date_status]+=1
                    codes={v['season_type_id'] for _,v in versions}
                    inserted.append((year,game,person,team,next(iter(codes)) if len(codes)==1 else None,phase,day,date_status,
                                     participation,minutes,json.dumps(values,separators=(',',':')),json.dumps(issues,separators=(',',':')),json.dumps([i for i,_ in versions])))
                db.executemany('INSERT INTO player_games VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',inserted)
                db.execute('INSERT INTO sources VALUES (?,?,?,?,?)',(year,pair['player_source_id'],pair['schedule_source_id'],player['local_sha256'],schedule['local_sha256']))
                reports.append(dict(season=year,raw_player_rows=len(players),indexed_player_games=len(groups),
                                    source_schedule_rows=len(schedules),unique_recorded_games=len({g for g,p in groups}),
                                    unidentified_source_rows=unidentified,participation_counts=dict(counts),date_status_counts=dict(date_counts),
                                    observed_stage_correspondences=[dict(player_code=k[0],schedule_stage=k[1],player_games=v) for k,v in sorted(stages.items())]))
                db.commit()
            receipt=dict(id=manifest['id'],built_at=built_at,namespace='NBA_STATS',seasons=reports,
                         reused_identical_season_aliases=aliases,total_raw_player_rows=sum(r['raw_player_rows'] for r in reports),
                         indexed_player_games=db.execute('SELECT count(*) FROM player_games').fetchone()[0],
                         unique_people=db.execute('SELECT count(DISTINCT person_id) FROM names').fetchone()[0],
                         competition_stages_kept_separate=True,complete_player_schedules_verified=False,
                         pregame_model_input_eligible=False,fortress='HOLD',vault='NO_PROMOTION')
            db.execute('INSERT INTO metadata VALUES (?,?)',('receipt',json.dumps(receipt)))
            for table in ('metadata','sources','names','teams','player_games'):
                for action in ('UPDATE','DELETE','INSERT'):
                    db.execute(f"CREATE TRIGGER freeze_{table}_{action} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'frozen research index'); END")
            db.commit()
            if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':raise FamilyError('Bulk database integrity failure.')
        partial.rename(dest)
        receipt['index_sha256'] = hashlib.sha256(dest.read_bytes()).hexdigest()
        receipt['manifest_hash'] = digest(manifest)
        return self.repo.append('genesis','bulk_history_index','bulk-history:'+manifest['id'],receipt,built_at)

    @staticmethod
    def query(path, person_id, stat, season, *, before_date, limit=20, stage_code='2'):
        if stat not in COUNT_STATS or type(limit) is not int or not 1 <= limit <= 100:
            raise FamilyError('Choose a count stat and 1–100 source-recorded games.')
        before=date.fromisoformat(before_date).isoformat()
        p=Path(path).resolve()
        with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as db:
            db.row_factory=sqlite3.Row
            all_rows=db.execute('SELECT * FROM player_games WHERE season=? AND person_id=? AND (stage_code=? OR stage_code IS NULL)',(season,person_id,stage_code)).fetchall()
        unresolved=[dict(game_id=r['game_id'],reason=r['date_status'] if r['game_date'] is None else 'DISPUTED_STAGE_CODE') for r in all_rows if r['game_date'] is None or r['stage_code'] is None]
        eligible=sorted([r for r in all_rows if r['game_date'] and r['game_date']<before],key=lambda r:(r['game_date'],r['game_id']))
        ambiguous=len(eligible)>limit and eligible[-limit]['game_date']==eligible[-limit-1]['game_date']
        selected=[] if unresolved or ambiguous else eligible[-limit:]
        records=[dict(game_id=r['game_id'],game_date=r['game_date'],participation=r['participation'],value=json.loads(r['stats']).get(stat),stat_issue=json.loads(r['stat_issues']).get(stat) or json.loads(r['stat_issues']).get('all'),source_rows=json.loads(r['source_rows'])) for r in selected]
        return dict(namespace='NBA_STATS',person_id=person_id,season=season,stage_code=stage_code,stat=stat,
                    window='LAST_SOURCE_RECORDED_GAMES_NOT_COMPLETE_APPEARANCE_HISTORY',requested=limit,
                    before_date_exclusive=before,records=records,unresolved_dates=unresolved,boundary_date_tie=ambiguous,
                    current_roster_or_appearance_verified=False,future_probability=None,grade=None)
