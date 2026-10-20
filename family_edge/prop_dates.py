"""Exact-key NBA schedule joins. Source agreement is not independent verification."""
import csv
from datetime import date
import gzip
import hashlib
import io
from pathlib import Path
import re

from .domain import FamilyError, identifier, moment, now


def read_rows(repo, source):
    p = repo.root / 'raw' / source['local_sha256']
    if p.is_symlink() or not p.is_file():
        raise FamilyError('Schedule original bytes unavailable.')
    raw = p.read_bytes()
    if hashlib.sha256(raw).hexdigest() != source['local_sha256']:
        raise FamilyError('Schedule original bytes changed.')
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
        expanded = f.read(5_000_001)
    if len(expanded) > 5_000_000:
        raise FamilyError('Expanded schedule exceeds bound.')
    reader = csv.DictReader(io.StringIO(expanded.decode('utf-8-sig')))
    required = {'game_id','season','season_type','game_date','home_team_id','away_team_id'}
    if not required <= set(reader.fieldnames or []):
        raise FamilyError('Schedule identity/date columns missing.')
    rows = list(reader)
    if any(None in r or any(r[k] is None for k in required) for r in rows):
        raise FamilyError('Schedule CSV shape invalid.')
    return rows


class PropDates:
    def __init__(self, repo): self.repo = repo

    def capture(self, manifest, path):
        if manifest.get('league') != 'NBA':
            raise FamilyError('NBA schedule adapter only.')
        for k in ('source_locator','attribution','rights_note'):
            if not isinstance(manifest.get(k),str) or not manifest[k].strip():
                raise FamilyError('Schedule provenance requires '+k)
        sha = manifest.get('expected_sha256','')
        if not re.fullmatch('[a-f0-9]{64}',sha):
            raise FamilyError('Exact schedule digest required.')
        p = Path(path)
        if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
            raise FamilyError('Schedule must be a bounded regular gzip file.')
        raw = p.read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise FamilyError('Schedule digest mismatch.')
        definition = {k:manifest[k] for k in ('id','league','source_locator','attribution','rights_note','expected_sha256')}
        key = 'prop-date-source:'+identifier(manifest['id'])
        old = self.repo.get('genesis',key)
        if old and old['definition'] != definition:
            raise FamilyError('Schedule source identity is immutable.')
        self.repo.put_raw(raw)
        source = dict(definition=definition,local_sha256=sha,captured_at=now(),byte_count=len(raw),
                      publisher_identity_independently_verified=False,pregame_model_input_eligible=False)
        rows = read_rows(self.repo,source)
        if old: return old
        source['row_count'] = len(rows)
        return self.repo.append('genesis','prop_date_source',key,source,source['captured_at'])

    def select(self, groups, manifest, as_of):
        source = self.repo.get('genesis','prop-date-source:'+identifier(manifest['schedule_source_id']))
        if not source or moment(source['captured_at']) > moment(as_of):
            raise FamilyError('Capture schedule before reporting; do not backdate.')
        rows = read_rows(self.repo,source)
        stage = manifest.get('schedule_season_type')
        if not isinstance(stage,str) or not stage.strip():
            raise FamilyError('Declare the schedule stage to test against raw player stage; do not infer it.')
        schedule = {}
        for r in rows: schedule.setdefault(r['game_id'],[]).append(r)
        joined = {}; issues = []
        for game, versions in groups.items():
            matches = schedule.get(game,[])
            keys = {(r['season'],r['season_type'],r['game_date'],r['home_team_id'],r['away_team_id']) for r in matches}
            reason = None
            if not matches: reason = 'GAME_ID_NOT_IN_SCHEDULE'
            elif len(keys) != 1: reason = 'CONFLICTING_SCHEDULE_ROWS'
            else:
                r = matches[0]
                try:
                    d = date.fromisoformat(r['game_date'])
                    if d.isoformat() != r['game_date']: raise ValueError()
                except ValueError: reason = 'INVALID_GAME_DATE'
                if r['season'] != manifest['season'] or r['season_type'] != stage:
                    reason = 'SEASON_OR_DECLARED_STAGE_DISAGREEMENT'
                if not r['home_team_id'] or not r['away_team_id'] or r['home_team_id'] == r['away_team_id'] or any(v.get('team_id') not in (r['home_team_id'],r['away_team_id']) for v in versions):
                    reason = 'TEAM_ID_DISAGREEMENT'
            if reason: issues.append(dict(game_id=game,reason=reason,retained_for_investigation=True))
            else: joined[game] = matches[0]['game_date']
        audit = dict(schedule_source_id=manifest['schedule_source_id'],schedule_sha256=source['local_sha256'],
                     schedule_rows=len(rows),matched_recorded_games=len(joined),unresolved_games=issues,
                     date_precision='CALENDAR_DATE_ONLY',independent_verification=False,
                     declared_stage_comparison=stage,complete_player_schedule_verified=False)
        teams = {v.get('team_id') for versions in groups.values() for v in versions if v.get('team_id')}
        team_games = {r['game_id'] for r in rows if r['season'] == manifest['season'] and r['season_type'] == stage
                      and teams.intersection((r['home_team_id'],r['away_team_id']))}
        audit['observed_team_ids'] = sorted(teams)
        audit['observed_teams_schedule_game_count'] = len(team_games)
        audit['team_schedule_ids_without_player_record'] = sorted(team_games - set(groups))
        audit['coverage_limitation'] = 'Team schedule comparison is not proof of player roster eligibility or absence; roster spans remain unknown.'
        if manifest.get('window','full_source_cohort') == 'full_source_cohort': return groups,audit
        if manifest['window'] != 'last_source_recorded_games':
            raise FamilyError('Unsupported dated window.')
        n = manifest.get('last_n')
        if type(n) is not int or not 1 <= n <= 100:
            raise FamilyError('last_n must be an integer from 1 to 100.')
        try: before = date.fromisoformat(manifest['before_date']).isoformat()
        except (KeyError,TypeError,ValueError): raise FamilyError('Explicit before_date required.')
        if before > as_of[:10]: raise FamilyError('Future historical window not allowed.')
        if issues: raise FamilyError('Unresolved dates/identities prevent chronological selection; inspect full-cohort date audit.')
        ordered = sorted((day,game) for game,day in joined.items() if day < before)
        if len(ordered)>n and ordered[-n][0] == ordered[-n-1][0]:
            raise FamilyError('Calendar-date tie at window boundary; exact ordering unavailable.')
        selected = ordered[-n:]
        audit.update(window='last_source_recorded_games',requested_games=n,before_date_exclusive=before,
                     selected_games=[dict(game_id=g,game_date=d) for d,g in selected],
                     scope='Last N source-recorded player-games, including non-participation and unresolved stats; not last N appearances or complete team games.')
        return {g:groups[g] for d,g in selected},audit
