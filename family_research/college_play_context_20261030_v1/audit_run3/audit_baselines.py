"""Retrospective observed-row audit; no fitting, network or betting claims."""
import collections
import datetime as dt
import hashlib
import json
import math
import statistics
from pathlib import Path


def timestamp(value):
    result = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError('timezone required')
    return result


def normalize(rows):
    seen, groups, excluded = {}, collections.defaultdict(list), collections.Counter()
    duplicates = 0
    for row in rows:
        key = tuple(row.get(k) for k in ('game_id', 'team_id', 'player_id', 'category'))
        if any(x is None or x == '' for x in key):
            excluded['missing_identity'] += 1
            continue
        if key in seen:
            if seen[key] != row:
                raise ValueError('conflicting duplicate: ' + repr(key))
            duplicates += 1
            continue
        seen[key] = row
        if row['category'] not in ('rushing', 'receiving'):
            excluded['other_category'] += 1
            continue
        try:
            when = timestamp(row['game_date'])
            value = float(row['statistics']['YDS'])
            if not math.isfinite(value):
                raise ValueError('nonfinite')
        except (ValueError, KeyError, TypeError, AttributeError):
            excluded['invalid_date_or_yards'] += 1
            continue
        if when >= timestamp('2026-10-30T00:00:00Z'):
            raise ValueError('outside declared data cutoff')
        groups[(row['player_id'], row['category'])].append((when, value, row))
    return groups, dict(excluded), duplicates


def evaluate(rows):
    groups, excluded, duplicates = normalize(rows)
    cases = []
    short = 0
    for group, values in sorted(groups.items()):
        values.sort(key=lambda x: (x[0], x[2]['game_id']))
        for when, actual, row in values:
            # Strictly earlier event timestamps, never a row's own outcome.
            previous = [v for v in values if v[0] < when]
            if len(previous) < 3:
                short += 1
                continue
            prior = previous[-3:]
            estimates = {'last_observed': prior[-1][1],
                         'last3_median': statistics.median(v[1] for v in prior),
                         'last3_mean': statistics.mean(v[1] for v in prior)}
            cases.append({'game_id':row['game_id'], 'date':row['game_date'],
                          'player_id':group[0], 'player':row['player'],
                          'category':group[1], 'team_id':row['team_id'],
                          'prior_game_ids':[v[2]['game_id'] for v in prior],
                          'prior_latest_time':prior[-1][2]['game_date'],
                          'actual_yards':actual, 'estimates':estimates,
                          'absolute_errors':{k:abs(v-actual) for k,v in estimates.items()}})
    summaries = {}
    for category in ('rushing', 'receiving', 'all'):
        subset = [c for c in cases if category == 'all' or c['category']==category]
        summaries[category] = {'cases':len(subset),
            'unique_players':len({c['player_id'] for c in subset}),
            'unique_games':len({c['game_id'] for c in subset}),
            'mae_yards': {model: statistics.mean(c['absolute_errors'][model] for c in subset) if subset else None
                for model in ('last_observed','last3_median','last3_mean')}}
    return {'input_rows':len(rows), 'exact_duplicates_ignored':duplicates,
            'excluded':excluded,'insufficient_prior_history':short,
            'summaries':summaries, 'cases':cases}


def main():
    root=Path(__file__).resolve().parent
    source=root/'COLLEGE_PATTERN_PACK.json'
    data=json.loads(source.read_text())
    result=evaluate(data['player_boxscores'])
    result['source_sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
    result['source_git_blob']='4a2022e86bbc9ce9c3ee03af14f1cecfe1687a80'
    result['scope']='Retrospective rolling observed-row baselines; no trained model, no historical publication-time proof, no calibrated probability.'
    result['limits']=['Missing player-game appearances are not imputed as zero. Outcomes of omitted players cannot be graded.',
        'Observed games for opponent teams may be sparse: this is not their full season.',
        'Same players/games recur; rows are not independent.',
        'No current prices, injuries, routes, opportunity forecasts, predictive significance or ROI evaluated.',
        'All three baselines reported; no winning method selected or deployed.']
    (root/'AUDIT_RESULTS.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='cases'},indent=2))


if __name__=='__main__':
    main()
