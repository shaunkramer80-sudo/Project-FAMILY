"""Structural Q1 feature-snapshot checks, not proof of forecast validity.

Counts must refer to prior observations available by the target kickoff.
The schema cannot itself establish source-game provenance or calibration.
"""
from datetime import datetime
from urllib.parse import urlsplit

FIELDS=('player_id','game_id','source_url','captured_at','kickoff_at','quarter','snaps','routes','targets','active_status')


def validate(record):
    if not isinstance(record,dict):
        return {'eligible':False,'missing':list(sorted(FIELDS)),'errors':['Record must be a dictionary']}
    missing={k for k in FIELDS if record.get(k) is None or (isinstance(record.get(k),str) and not record[k].strip())}
    errors=[]
    for field in ('player_id','game_id'):
        if field not in missing and not isinstance(record[field],str):
            errors.append(field+' must be a nonempty string')
    if 'source_url' not in missing:
        try:
            u=urlsplit(record['source_url'])
            if u.scheme!='https' or not u.hostname or u.username is not None or u.password is not None:
                errors.append('source_url must be an HTTPS URL with a host and no credentials')
        except (TypeError,ValueError,AttributeError):
            errors.append('source_url must be an HTTPS URL')
    if 'quarter' not in missing and (type(record['quarter']) is not int or record['quarter']!=1):
        errors.append('quarter must be integer 1')
    counts={}
    for field in ('snaps','routes','targets'):
        if field not in missing:
            v=record[field]
            if type(v) is not int or v<0:errors.append(field+' must be a nonnegative integer')
            else:counts[field]=v
    if 'targets' in counts and 'routes' in counts and counts['targets']>counts['routes']:
        errors.append('targets cannot exceed routes')
    if 'routes' in counts and 'snaps' in counts and counts['routes']>counts['snaps']:
        errors.append('routes cannot exceed snaps')
    if record.get('active_status')=='unknown':missing.add('active_status')
    elif 'active_status' not in missing and record['active_status']!='active':
        errors.append('active_status must be active')
    dates={}
    for field in ('captured_at','kickoff_at'):
        if field in missing:continue
        try:
            value=record[field]
            if not isinstance(value,str):raise ValueError()
            date=datetime.fromisoformat(value[:-1]+'+00:00' if value.endswith('Z') else value)
            if date.tzinfo is None or date.utcoffset() is None:raise ValueError()
            dates[field]=date
        except (ValueError,TypeError,OverflowError):errors.append(field+' must be a timezone-aware ISO8601 timestamp')
    if len(dates)==2 and dates['captured_at']>dates['kickoff_at']:
        errors.append('captured_at cannot be after kickoff_at')
    return {'eligible':not missing and not errors,'missing':sorted(missing),'errors':errors}
