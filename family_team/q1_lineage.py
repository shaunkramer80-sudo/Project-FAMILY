"""Check supplied historical Q1 evidence clocks before creating features.

This authenticates neither publishers nor clock claims. It acquires no data,
predicts no result, and cannot certify an edge or a player's current role.
"""
from datetime import datetime
from urllib.parse import urlsplit


def moment(value):
    if not isinstance(value,str):
        raise ValueError('timestamp_missing')
    parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError('timezone_missing')
    return parsed


def validate_observation(target, row):
    if not isinstance(row,dict):raise ValueError('row_not_object')
    if row.get('protected') is not False or type(row.get('season')) is not int or row['season'] not in (2023,2024):
        raise ValueError('outside_approved_development_data')
    if type(row.get('quarter')) is not int or row['quarter']!=1:
        raise ValueError('not_first_quarter')
    if not isinstance(row.get('source_game_id'),str) or not row['source_game_id'] or row['source_game_id']==target['game_id']:
        raise ValueError('missing_or_target_game_in_features')
    if row.get('player_id')!=target['player_id']:
        raise ValueError('player_identity_mismatch')
    if not isinstance(row.get('source_url'),str):raise ValueError('source_reference_missing')
    url=urlsplit(row['source_url'])
    if url.scheme!='https' or not url.hostname or url.username or url.password:
        raise ValueError('source_reference_missing_or_credentialed')
    finished,published,captured=[moment(row.get(k)) for k in ('game_completed_at','published_at','captured_at')]
    prediction,kickoff=moment(target['prediction_at']),moment(target['kickoff_at'])
    if not finished<=published<=captured<=prediction<kickoff:
        raise ValueError('evidence_not_available_before_prediction')
    stats={}
    for key in ('snaps','routes','targets'):
        value=row.get(key)
        if value is not None and (type(value) is not int or value<0):
            raise ValueError('invalid_'+key)
        stats[key]=value
    for low,high in (('targets','routes'),('routes','snaps')):
        if stats[low] is not None and stats[high] is not None and stats[low]>stats[high]:
            raise ValueError('inconsistent_opportunity_counts')
    return stats


def build_features(target, observations, minimum_games=3):
    if not isinstance(target,dict) or any(not isinstance(target.get(k),str) or not target[k] for k in ('game_id','player_id','prediction_at','kickoff_at')):
        raise ValueError('target_identity_and_clocks_required')
    if moment(target['prediction_at'])>=moment(target['kickoff_at']):
        raise ValueError('prediction_must_precede_kickoff')
    if not isinstance(observations,list) or len(observations)>10000 or type(minimum_games) is not int or minimum_games<1:
        raise ValueError('finite_history_and_positive_minimum_required')
    valid=[]; held=[]; seen=set()
    for index,row in enumerate(observations):
        try:
            values=validate_observation(target,row)
            identity=row['source_game_id']
            if identity in seen:raise ValueError('duplicate_source_game')
            seen.add(identity);valid.append(values)
        except (ValueError,TypeError,KeyError) as exc:
            held.append({'row':index,'reason':str(exc)})
    features={}
    for key in ('snaps','routes','targets'):
        values=[r[key] for r in valid if r[key] is not None]
        features[key]={'mean':sum(values)/len(values) if values else None,
                       'observed_games':len(values),'missing_games':len(valid)-len(values)}
    return {'status':'READY_FOR_BASELINE_TEST' if features['targets']['observed_games']>=minimum_games and not held else 'HOLD',
            'eligible_games':len(valid),'held':held,'features':features,
            'source_authenticity':'NOT_VERIFIED','forecast':None,'calibrated_probability':None}
