"""Observed college box-score history only. No inferred appearances or live data."""
import collections
import datetime as dt
import math
import statistics


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError('timestamp must be a string')
    try:
        result = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError('invalid timestamp') from exc
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError('timezone required')
    return result.astimezone(dt.timezone.utc)


def number(value):
    if value is None or (isinstance(value, str) and value.strip().upper() in ('', 'N/A', 'NA', '--', '-')):
        return None
    if isinstance(value, bool):
        raise ValueError('boolean is not a statistic')
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('invalid statistic') from exc
    if not math.isfinite(result):
        raise ValueError('nonfinite statistic')
    return result


def statistics_values(raw, category):
    values = {key: number(raw.get(key)) for key in ('YDS', 'REC', 'CAR', 'C', 'ATT', 'TD', 'LONG')}
    if raw.get('C/ATT') not in (None, '', '--', 'N/A'):
        parts = str(raw['C/ATT']).split('/')
        if len(parts) != 2:
            raise ValueError('C/ATT needs completions/attempts')
        completed, attempted = map(number, parts)
        if completed is None or attempted is None:
            raise ValueError('incomplete C/ATT')
        for key, value in (('C', completed), ('ATT', attempted)):
            if values[key] is not None and values[key] != value:
                raise ValueError('conflicting passing statistics')
            values[key] = value
    for key in ('REC', 'CAR', 'C', 'ATT', 'TD'):
        value = values[key]
        if value is not None and (value < 0 or not value.is_integer()):
            raise ValueError('invalid count: ' + key)
    if values['C'] is not None and values['ATT'] is not None and values['C'] > values['ATT']:
        raise ValueError('completions exceed attempts')
    opportunity_key = {'receiving': 'REC', 'rushing': 'CAR', 'passing': 'ATT'}[category]
    values['opportunity_kind'] = opportunity_key
    values['opportunities'] = values[opportunity_key]
    return values


def normalize(records, as_of):
    cutoff = timestamp(as_of)
    seen, rows, excluded = {}, [], collections.Counter()
    exact_duplicates = 0
    for source in records:
        when = timestamp(source.get('game_date'))
        # Future values and duplicate conflicts cannot change an earlier snapshot.
        if when >= cutoff:
            excluded['at_or_after_cutoff'] += 1
            continue
        key = tuple(source.get(k) for k in ('game_id', 'team_id', 'player_id', 'category'))
        if any(not isinstance(v, str) or not v for v in key):
            raise ValueError('missing or invalid identity')
        if key in seen:
            if seen[key] != source:
                raise ValueError('conflicting duplicate: ' + repr(key))
            exact_duplicates += 1
            continue
        seen[key] = source
        if key[3] not in ('passing', 'rushing', 'receiving'):
            excluded['unsupported_category'] += 1
            continue
        raw = source.get('statistics')
        if not isinstance(raw, dict):
            raise ValueError('statistics must be a mapping')
        values = statistics_values(raw, key[3])
        rows.append(dict(zip(('game_id', 'team_id', 'player_id', 'category'), key),
                         player=source.get('player'), game_date=when.isoformat(),
                         raw_statistics=dict(raw), values=values))
    rows.sort(key=lambda r: (r['game_date'], r['game_id'], r['team_id'], r['player_id'], r['category']))
    return {'rows': rows, 'input_rows': len(records), 'exact_duplicates_ignored': exact_duplicates,
            'excluded': dict(excluded), 'observed_rows': len(rows)}


def complete_mean(values):
    return statistics.mean(values) if values and all(v is not None for v in values) else None


def build_features(records, as_of):
    normalized = normalize(records, as_of)
    groups = collections.defaultdict(list)
    for row in normalized['rows']:
        groups[(row['player_id'], row['category'])].append(row)
    features = []
    for (player_id, category), history in sorted(groups.items()):
        last3 = history[-3:]
        yards = [r['values']['YDS'] for r in last3]
        opps = [r['values']['opportunities'] for r in last3]
        last = history[-1]
        features.append({'player_id': player_id, 'category': category,
                         'observed_count': len(history), 'history': history,
                         'last3_mean_yards': complete_mean(yards),
                         'last3_median_yards': statistics.median(yards) if yards and all(x is not None for x in yards) else None,
                         'last_opportunities': last['values']['opportunities'],
                         'opportunity_kind': last['values']['opportunity_kind'],
                         'last3_mean_opportunities': complete_mean(opps),
                         'team_ids': sorted({r['team_id'] for r in history}),
                         'missing': {'history_shorter_than_three': len(history) < 3,
                                     'last3_yards': sum(x is None for x in yards),
                                     'last3_opportunities': sum(x is None for x in opps)}})
    return {'as_of': timestamp(as_of).isoformat(), 'features': features,
            'counts': {k: v for k, v in normalized.items() if k != 'rows'},
            'scope': 'Observed college appearances only; game dates are not publication timestamps.'}
