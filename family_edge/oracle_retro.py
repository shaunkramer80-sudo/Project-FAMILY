"""Feature-only retrospective adapter for the saved B14 record-proxy rule.

NBA preseason use is an explicit extension, not the B21 Elo model. No past
capture timestamp or prospective eligibility is manufactured by this adapter.
"""
from collections import defaultdict
from .domain import FamilyError, digest, finite

FEATURE_FIELDS={'event_id','league','game_date','home_id','away_id','home_name','away_name',
                'season','stage','home_prior_wins','home_prior_games','away_prior_wins','away_prior_games',
                'latest_prior_date','source_id'}


def predict_row(row):
    if set(row)!=FEATURE_FIELDS:raise FamilyError('Worker accepts only the declared feature-only schema.')
    if row['league'] not in ('NBA','NHL'):raise FamilyError('Only the requested NBA/NHL replay is supported.')
    if row['season']!=2027 or row['stage']!=('preseason' if row['league']=='NBA' else 'regular-season'):
        raise FamilyError('Competition scope differs from the declared experiment.')
    if row['latest_prior_date'] is not None and row['latest_prior_date']>=row['game_date']:
        raise FamilyError('Same-date or future result entered the predictor.')
    for side in ('home','away'):
        wins=row[side+'_prior_wins'];games=row[side+'_prior_games']
        if type(wins) is not int or type(games) is not int or not 0<=wins<=games:
            raise FamilyError('Invalid reconstructed win/game count.')
    cold=not row['home_prior_games'] or not row['away_prior_games']
    delta=0. if cold else max(-.5,min(.5,row['home_prior_wins']/row['home_prior_games']-row['away_prior_wins']/row['away_prior_games']))
    side='home' if delta>=0 else 'away'
    return dict(event_id=row['event_id'],league=row['league'],game_date=row['game_date'],
                pick_id=row[side+'_id'],pick=row[side+'_name'],home=row['home_name'],away=row['away_name'],
                record_proxy_margin_adjustment=delta,cold_start=cold,forced_home_tie_break=delta==0,
                feature_hash=digest(row),calibrated_probability=None,
                adapter='B14_RECORD_PROXY_RETRO_DIRECTION_V1',
                scope='NBA_PRESEASON_UNVALIDATED_EXTENSION' if row['league']=='NBA' else 'NHL_EXISTING_RECORD_PROXY_RULE')


def feature_rows(events,target_dates):
    """Reconstruct current-stage records using only completed prior-date games."""
    days=defaultdict(list)
    for e in events:days[e['game_date']].append(e)
    counts=defaultdict(lambda:[0,0]);latest={};rows=[]
    for day,batch in sorted(days.items()):
        for e in batch:
            if day not in target_dates:continue
            hk=(e['league'],e['season'],e['stage'],e['home_id']);ak=(e['league'],e['season'],e['stage'],e['away_id'])
            hw,hg=counts[hk];aw,ag=counts[ak]
            priors=[latest[k] for k in (hk,ak) if k in latest]
            row={k:e[k] for k in ('event_id','league','game_date','home_id','away_id','home_name','away_name','season','stage','source_id')}
            row.update(home_prior_wins=hw,home_prior_games=hg,away_prior_wins=aw,away_prior_games=ag,
                       latest_prior_date=max(priors) if priors else None)
            rows.append(row)
        # No target-date result is used until every target on that date has features.
        for e in batch:
            if not e['completed'] or e['winner_id'] is None:continue
            for side in ('home','away'):
                key=(e['league'],e['season'],e['stage'],e[side+'_id'])
                counts[key][1]+=1;counts[key][0]+=int(e['winner_id']==e[side+'_id']);latest[key]=day
    return sorted(rows,key=lambda r:(r['game_date'],r['league'],r['event_id']))


def score(predictions,outcomes):
    if len({p['event_id'] for p in predictions})!=len(predictions):raise FamilyError('Duplicate predictions.')
    scored=[];unresolved=[]
    for p in predictions:
        actual=outcomes.get(p['event_id'])
        if not actual or not actual['completed'] or not actual['winner_id']:
            unresolved.append(dict(prediction=p,reason='FINAL_WINNER_UNRESOLVED',candidate_retained=True));continue
        scored.append(dict(p,actual_winner=actual['winner_name'],actual_winner_id=actual['winner_id'],
                           home_score=actual['home_score'],away_score=actual['away_score'],correct=p['pick_id']==actual['winner_id']))
    def tally(rows):
        return dict(games=len(rows),correct=sum(r['correct'] for r in rows),
                    incorrect=sum(not r['correct'] for r in rows),
                    accuracy=sum(r['correct'] for r in rows)/len(rows) if rows else None,
                    forced_home_tie_breaks=sum(r['forced_home_tie_break'] for r in rows),
                    cold_starts=sum(r['cold_start'] for r in rows))
    return dict(overall=tally(scored),by_league={league:tally([r for r in scored if r['league']==league]) for league in ('NBA','NHL')},
                by_date={day:tally([r for r in scored if r['game_date']==day]) for day in sorted({r['game_date'] for r in scored})},
                directional_only=tally([r for r in scored if not r['forced_home_tie_break']]),
                games=scored,unresolved=unresolved,unscored_outcome_ids=sorted(set(outcomes)-{p['event_id'] for p in predictions}),
                live_performance_proven=False,Hard_Rock_moneyline_prices_verified=False)
