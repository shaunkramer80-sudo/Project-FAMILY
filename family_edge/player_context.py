"""Source-scoped identity assumptions and event-bound availability reports.

Producer match scores are not calibrated probabilities or independent reviews.
Roster listings, historical minutes and injury-list omissions do not establish
tonight's appearance or playing time.
"""
import csv
from collections import defaultdict
import hashlib
import io
import json
import math
import re
from statistics import median
import unicodedata

from .domain import FamilyError, digest, moment, now, stamp


def name_key(s):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',s).casefold()
                           if c.isalnum() or c.isspace()).split())


def checked_source(repo, source_id, *, as_of=None):
    source=repo.get('genesis','source:'+source_id)
    if not source:raise FamilyError('Capture source provenance before deriving context.')
    raw_path=repo.root/'raw'/source['local_sha256']
    if raw_path.is_symlink() or not raw_path.is_file():raise FamilyError('Source original unavailable.')
    raw=raw_path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source['local_sha256']:raise FamilyError('Source original changed.')
    if as_of and moment(source['captured_at'])>moment(as_of):raise FamilyError('Do not backdate new source knowledge.')
    return source,raw


def parse_crosswalk(raw):
    if len(raw)>2_000_000:raise FamilyError('Crosswalk bound exceeded.')
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    required={'season','espn_team_id','espn_athlete_id','espn_full_name','nba_player_id','nba_player_name','match_method','match_confidence'}
    if not required<=set(reader.fieldnames or []):raise FamilyError('Unknown crosswalk identity schema.')
    rows=list(reader)
    if any(None in r or any(r[k] is None for k in required) for r in rows):raise FamilyError('Malformed crosswalk rows.')
    return rows


def identity_links(rows, roster, season, history_names, source_id):
    """Allow transparent research joins only for unique, same-team name agreement."""
    selected=[(i,r) for i,r in enumerate(rows,2) if r['season']==str(season)]
    by_espn=defaultdict(list);reverse=defaultdict(set)
    for i,r in selected:
        by_espn[r['espn_athlete_id']].append((i,r))
        if r['nba_player_id']:reverse[r['nba_player_id']].add(r['espn_athlete_id'])
    result=[]
    for athlete in roster['reported_players']:
        versions=by_espn.get(athlete['person_id'],[])
        matches=[(i,r) for i,r in versions if r['espn_team_id']==roster['team_id']]
        unique={digest(r):r for i,r in matches}
        reasons=[];nba_id=None;row=None
        if not versions:reasons.append('NO_SOURCE_ID_LINK')
        elif not matches:reasons.append('CURRENT_TEAM_DISAGREEMENT')
        elif len(unique)!=1:reasons.append('CONFLICTING_SOURCE_LINK_ROWS')
        else:
            row=next(iter(unique.values()));nba_id=row['nba_player_id'] or None
            if row['match_method'] in ('','unmatched'):reasons.append('PRODUCER_DOES_NOT_ASSERT_A_MATCH')
            try:
                score=float(row['match_confidence'])
                if not math.isfinite(score) or not 0<=score<=1:raise ValueError()
            except (TypeError,ValueError):reasons.append('PRODUCER_SCORE_INVALID_OR_MISSING')
            targets={r['nba_player_id'] for _,r in versions if r['nba_player_id']}
            if not nba_id:reasons.append('SOURCE_NBA_ID_MISSING')
            elif len(targets)!=1 or len(reverse[nba_id])!=1:reasons.append('NON_UNIQUE_IDENTITY_MAPPING')
            if name_key(row['espn_full_name'])!=name_key(athlete['name']):reasons.append('CURRENT_ROSTER_NAME_DISAGREEMENT')
            if name_key(row['nba_player_name'])!=name_key(athlete['name']):reasons.append('CROSS_PROVIDER_NAME_DISAGREEMENT')
            if nba_id and nba_id not in history_names:reasons.append('NO_CAPTURED_HISTORY_FOR_SOURCE_ID')
            elif nba_id and name_key(athlete['name']) not in {name_key(n) for n in history_names[nba_id]}:
                reasons.append('HISTORICAL_ID_NAME_DISAGREEMENT')
        result.append(dict(ESPN_person_id=athlete['person_id'],name=athlete['name'],team_id=roster['team_id'],
                           season=str(season),NBA_STATS_person_id=nba_id,source_id=source_id,
                           source_rows=[i for i,r in matches],source_link_claims=[r for i,r in versions],
                           producer_method=row.get('match_method') if row else None,
                           producer_score=row.get('match_confidence') if row else None,
                           producer_score_is_probability=False,independently_verified=False,
                           status='EVIDENCE_SUPPORTED_IDENTITY_ASSUMPTION' if not reasons else 'IDENTITY_INVESTIGATION_OPEN',
                           research_join_allowed=not reasons,investigation_reasons=reasons,candidate_retained=True,
                           confirmed_appearance=False))
    return result


def availability_report(raw, game, as_of):
    payload=json.loads(raw);header=payload.get('header',{})
    if str(header.get('id'))!=str(game['event_id']):raise FamilyError('Summary event identity disagrees.')
    comps=header.get('competitions',[])
    if len(comps)!=1:raise FamilyError('Summary competition missing or ambiguous.')
    c=comps[0]
    sides={x['homeAway']:str(x['team']['id']) for x in c['competitors']}
    if sides!={s:str(game[s]['id']) for s in ('home','away')} or moment(c['date'])!=moment(game['starts_at']):
        raise FamilyError('Summary orientation, teams or start disagree with the captured slate.')
    state=c.get('status',{}).get('type',{}).get('state')
    # Scores/boxscores can exist in originals, but are never copied into context features.
    claims=[];disputes=[]
    for ti,team in enumerate(payload.get('injuries',[])):
        team_id=str(team['team']['id'])
        if team_id not in sides.values():raise FamilyError('Summary injury team not in this matchup.')
        for pi,entry in enumerate(team.get('injuries',[])):
            athlete=entry['athlete'];reported=entry.get('date');age=None;temporal='UPDATE_TIME_UNKNOWN'
            if reported:
                age=(moment(as_of)-moment(reported)).total_seconds()/3600
                temporal='FUTURE_UPDATE_DISPUTED' if age<0 else 'OLDER_THAN_24_HOURS' if age>24 else 'WITHIN_24_HOURS'
            raw_status=entry.get('status','UNKNOWN')
            status={'Out':'REPORTED_OUT','Injured Reserve':'REPORTED_INJURED_RESERVE',
                    'Day-To-Day':'REPORTED_DAY_TO_DAY','Questionable':'REPORTED_QUESTIONABLE'}.get(raw_status,'REPORTED_STATUS_OTHER')
            row=dict(event_namespace='ESPN',event_id=game['event_id'],team_id=team_id,
                     person_namespace='ESPN',person_id=str(athlete['id']),name=athlete['displayName'],
                     status=status,source_status=raw_status,source_updated_at=reported,update_age_hours=age,
                     freshness_status=temporal,source_locator=f'injuries[{ti}].injuries[{pi}]',
                     source_details=entry.get('details'),confirmed_appearance=False,expected_minutes_or_ice_time=None,
                     candidate_retained=True)
            claims.append(row)
            if temporal=='FUTURE_UPDATE_DISPUTED':disputes.append(row)
    return dict(event_namespace='ESPN',event_id=game['event_id'],as_of=stamp(as_of),source_game_state=state,
                reported_claims=claims,temporal_disputes=disputes,
                no_injury_entry_means='NO_REPORT_IN_CAPTURED_LIST_NOT_ACTIVE_CLEARANCE',
                appearance_or_playing_time_confirmed=False,outcome_features_created=False)


def historical_minutes(db, person_id, season, before_date, stage_code='2', limit=20):
    rows=db.execute('SELECT game_id,game_date,minutes,participation FROM player_games WHERE season=? AND person_id=? AND stage_code=? ORDER BY game_date,game_id',(str(season),person_id,stage_code)).fetchall()
    unresolved=[r[0] for r in rows if r[1] is None]
    eligible=[r for r in rows if r[1] and r[1]<before_date]
    tie=len(eligible)>limit and eligible[-limit][1]==eligible[-limit-1][1]
    chosen=[] if unresolved or tie else eligible[-limit:]
    minutes=[]
    for _,_,m,status in chosen:
        match=re.fullmatch(r'(\d+):([0-5]\d)',m or '')
        if status=='MEASURED_APPEARANCE' and match:
            minutes.append(int(match[1])+int(match[2])/60)
    return dict(season=str(season),stage_code=stage_code,window='LAST_SOURCE_RECORDED_GAMES',
                selected_games=len(chosen),measured_minutes_count=len(minutes),historical_median_minutes=median(minutes) if minutes else None,
                unresolved_date_game_ids=unresolved,boundary_date_tie=tie,
                tonight_expected_minutes=None,applicability='PRIOR_REGULAR_SEASON_CONTEXT_NOT_PRESEASON_MINUTES_FORECAST')


class PlayerContext:
    def __init__(self,repo):self.repo=repo

    def summary(self,source_id,game,as_of=None):
        as_of=stamp(as_of or now())
        if moment(as_of)>moment(now()):raise FamilyError('Future report not permitted.')
        source,raw=checked_source(self.repo,source_id,as_of=as_of)
        result=availability_report(raw,game,as_of)
        result.update(source_id=source_id,source_sha256=source['local_sha256'],recorded_at=now(),
                      model_input_eligible=False,fortress='HOLD',vault='NO_PROMOTION')
        return self.repo.append('genesis','player_context_report','player-context:'+digest(result),result,as_of,game['event_id'])
