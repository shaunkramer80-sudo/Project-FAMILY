"""Source-bound pregame facade. Caller attestations are not authentication."""
from .domain import moment
from .turnover_dna import validate,team_forecast,entity_forecast

def bind(request,matchup):
    required={'game_id','away','home','starts_at','source_id','captured_at','evidence_lane'}
    if set(matchup)!=required or not matchup['source_id']:raise ValueError('Complete matchup evidence required')
    if matchup['away']==matchup['home']:raise ValueError('Distinct teams required')
    if request['game_id']!=matchup['game_id'] or moment(request['target_starts_at'])!=moment(matchup['starts_at']):raise ValueError('Game/date mismatch')
    cutoff=moment(request['cutoff_at'])
    if cutoff>moment(matchup['starts_at']):raise ValueError('Pregame cutoff required')
    if moment(matchup['captured_at'])>cutoff:raise ValueError('Matchup evidence captured after cutoff')
    if matchup['evidence_lane']!='ARCHIVED_PREGAME':raise ValueError('Archived pregame matchup evidence required')
    if request['team'] not in {matchup['away'],matchup['home']}:raise ValueError('Team mismatch')
    other=matchup['home'] if request['team']==matchup['away'] else matchup['away']
    if 'opponent' in request and request['opponent']!=other:raise ValueError('Opponent mismatch')
    return other

def bound_team(rows,request,matchup):
    validate(rows);bind(request,matchup)
    result=team_forecast(rows,request)
    return dict(result,matchup_source_id=matchup['source_id'],source_authentication='REQUIRED_EXTERNAL_TO_CALLER_ATTESTATION',release=False)

def bound_player(rows,request,matchup,personnel):
    validate(rows);bind(request,matchup)
    fields={'game_id','entity_id','team','role','status','captured_at','source_id','valid_until'}
    if set(personnel)!=fields or not personnel['source_id']:raise ValueError('Complete personnel evidence required')
    if any(personnel[k]!=request[k] for k in ['game_id','entity_id','team','role']):raise ValueError('Personnel identity/role mismatch')
    if personnel['status']!='AVAILABLE':raise ValueError('Availability unresolved or unavailable')
    cutoff=moment(request['cutoff_at'])
    if moment(personnel['captured_at'])>cutoff or moment(personnel['valid_until'])<cutoff:raise ValueError('Stale/future personnel evidence')
    result=entity_forecast(rows,request)
    return dict(result,personnel_source_id=personnel['source_id'],matchup_source_id=matchup['source_id'],participation_probability=None,release=False)
