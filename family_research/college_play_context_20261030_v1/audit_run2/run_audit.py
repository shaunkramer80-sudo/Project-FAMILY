"""Validate all source rows and retain retrospective paired baseline errors."""
import collections
import hashlib
import json
import os
from pathlib import Path
from college_history import build_features, normalize, timestamp
from audit_baselines import evaluate


def audit(pack, source_hash):
    records = pack['player_boxscores']
    cutoff = '2026-10-30T00:00:00Z'
    normalized = normalize(records, cutoff)
    features = build_features(records, cutoff)
    assert normalized['observed_rows'] == 1706
    assert len({r['game_id'] for r in normalized['rows']}) == 56
    assert features['features'] == build_features(records[::-1], cutoff)['features']
    pairs = evaluate(records)
    assert len(pairs['cases']) == 262
    for case in pairs['cases']:
        history = build_features(records, case['date'])['features']
        f = next(f for f in history if (f['player_id'], f['category']) == (case['player_id'], case['category']))
        assert f['last3_mean_yards'] == case['estimates']['last3_mean']
        assert f['last3_median_yards'] == case['estimates']['last3_median']
        assert all(timestamp(r['game_date']) < timestamp(case['date']) for r in f['history'])
    claims = []
    for name, category in [('Gavin Freeman','receiving'), ('Henry Rutledge','rushing'),
                           ('Tyren Hornes','receiving'), ('Destyn Hill','receiving')]:
        rows = [r for r in normalized['rows'] if r['player'] == name and r['category'] == category]
        claims.append({'player': name, 'category': category, 'observed_rows': len(rows),
                       'opportunities_range': [min(r['values']['opportunities'] for r in rows), max(r['values']['opportunities'] for r in rows)],
                       'yards_range': [min(r['values']['YDS'] for r in rows), max(r['values']['YDS'] for r in rows)],
                       'records': rows})
    result = {
        'scope':'Retrospective data integrity and paired baseline audit; not a validated forecast.',
        'source_git_blob':'4a2022e86bbc9ce9c3ee03af14f1cecfe1687a80',
        'source_sha256':source_hash,
        'input_counts':{k:v for k,v in normalized.items() if k!='rows'},
        'unique_player_category_histories':len(features['features']),
        'unique_games':len({r['game_id'] for r in normalized['rows']}),
        'category_counts':dict(collections.Counter(r['category'] for r in normalized['rows'])),
        'missing_by_category':{c:{key:sum(r['values'][key] is None for r in normalized['rows'] if r['category']==c)
                              for key in ('YDS','opportunities','TD','LONG')}
                              for c in ('passing','rushing','receiving')},
        'multiple_team_histories':sum(len(f['team_ids'])>1 for f in features['features']),
        'paired_cases_reproduced':len(pairs['cases']),
        'paired_summaries':pairs['summaries'],
        'excluded_from_yardage_evaluation':{'other_category':180,'insufficient_prior_history':pairs['insufficient_prior_history']},
        'claim_checks':claims,
        'limits':['Original release timestamps missing: never label this historically actionable.',
                  'Observed rows omit absent players; never impute absent outcomes as zero.',
                  'No routes, coverage, targets, snaps or proven role changes in this pack.',
                  'No new unseen games acquired or tested; no protected NFL holdouts accessed.',
                  'All baseline methods retained on identical cases, including losing comparisons.'],
        'cases':pairs['cases']}
    return result, features


def main():
    source = Path(__file__).resolve().parent/'COLLEGE_PATTERN_PACK.json'
    raw = source.read_bytes()
    result, features = audit(json.loads(raw), hashlib.sha256(raw).hexdigest())
    output = Path(os.environ['AUDIT_OUTPUT_DIR'])
    (output/'AUDIT_RESULTS.json').write_text(json.dumps(result,indent=2)+'\n')
    (output/'NORMALIZED_HISTORY.json').write_text(json.dumps(features,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('cases','claim_checks')},indent=2))


if __name__=='__main__': main()
