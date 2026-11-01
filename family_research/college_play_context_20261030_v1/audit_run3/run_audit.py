import hashlib
from paired_evaluator import score,chronological_split
from audit_baselines import evaluate


def audit(pack, digest):
    prior=evaluate(pack['player_boxscores'])
    comparisons={}
    for method in ('last3_mean','last3_median'):
        rows=[]
        for c in prior['cases']:
            rows.append({'case_id':':'.join((c['game_id'],c['team_id'],c['player_id'],c['category'])),
                         'event_start':c['date'],'history_latest_event':c['prior_latest_time'],
                         'game_id':c['game_id'],'player_id':c['player_id'],'category':c['category'],
                         'predicted_yards':c['estimates'][method],
                         'baseline_yards':c['estimates']['last_observed'],'actual_yards':c['actual_yards']})
        result=score(rows,'retrospective')
        assert result['summary']['count']==262
        early,late=chronological_split(rows,'2026-10-15')
        result['date_partitions']={label:score(values,'retrospective')['summary']
                                   for label,values in [('before_2026_10_15',early),('from_2026_10_15',late)]}
        result['category_summaries']={cat:score([r for r in rows if r['category']==cat],'retrospective')['summary']
                                      for cat in ('rushing','receiving')}
        result['unique_games']=len({r['game_id'] for r in rows})
        result['unique_players']=len({r['player_id'] for r in rows})
        comparisons[method]=result
    assert [c['case_id'] for c in comparisons['last3_mean']['cases']]==[c['case_id'] for c in comparisons['last3_median']['cases']]
    return {'source_sha256':digest,'input_rows':len(pack['player_boxscores']),
            'exclusions':{'passing_outside_yardage_diagnostic':180,'fewer_than_three_prior_observations':prior['insufficient_prior_history']},
            'comparisons':comparisons,
            'limits':['Retrospective only. No original source publication times or actual pregame forecasts.',
                      'Date partitions are diagnostics on an already inspected dataset, NOT unseen validation.',
                      'Same players/games recur. No resampling or independence assumption.',
                      'Missing appearances are ungradable, not zero. No actual calibrated probabilities.',
                      'No new later-game outcomes evaluated; frozen prospective protocol unchanged.']}, {}
