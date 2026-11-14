"""Retrospective NBA game-winner benchmark, isolated from live/sealed forecasts.

Same-date games are predicted before any same-date result updates. Recovered
historical sources do not establish contemporaneous publication timestamps.
"""
from collections import defaultdict
from datetime import date
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

from .domain import FamilyError, digest, finite, now
from .prop_dates import read_rows
from .statistics import binary_scores, block_interval


PROTOCOL = {
    'version':'B21_NBA_BASELINE_V1','league':'NBA','target':'home_win_binary',
    'stage':'regular-season','training_seasons':list(range(1997,2019)),
    'development_seasons':[2019,2020,2021,2022,2023,2025],
    'evaluation_seasons':[2026], 'known_missing_seasons':[2024],
    'primary_metric':'binary_brier_vs_training_home_prior',
    'challenger':'SEASON_RESET_ELO_K20', 'elo_k':20.0,'elo_scale':400.0,'initial_rating':1500.0,
    'season_reset':'ALL_TEAMS_NEUTRAL_EACH_SEASON',
    'home_advantage':'FIT_ON_TRAINING_ONLY_400_LOG10_ODDS_OF_HOME_WIN',
    'update_order':'PREDICT_ALL_GAMES_ON_CALENDAR_DATE_THEN_APPLY_RESULTS',
    'evaluation_mode':'WALK_FORWARD_RESULTS_UPDATE_RATINGS_AFTER_DATE_NOT_PARAMETERS',
    'parameters_selected_using_development_or_evaluation':False,
    'calibration_bins':10,'bootstrap_date_draws':2000,'bootstrap_seed':2101,
    'prior_evaluation_inspection':'2026_SOURCE_PREVIOUSLY_INSPECTED_NOT_UNTOUCHED_HOLDOUT',
    'rights_scope':'SOURCE_QUALIFIED_NBA_RETROSPECTIVE_RESEARCH_ONLY',
    'prospective_eligibility':False,'production_release':False,'vault_promotion':False,
}


def validate_protocol(protocol):
    if protocol != PROTOCOL:
        raise FamilyError('B21 is one fixed protocol; variants require a newly versioned experiment.')


def freeze_protocol(repo, manifest):
    """Freeze exact source cohort and implementation before loading outcome rows."""
    validate_protocol(manifest['protocol'])
    refs=manifest.get('schedule_sources')
    if not isinstance(refs,list) or not refs:raise FamilyError('Explicit schedule source IDs required.')
    sources=[];seen=set()
    for ref in refs:
        season=ref['season']
        if type(season) is not int or season in seen:raise FamilyError('Unique integer NBA season labels required.')
        seen.add(season)
        if season not in sum((PROTOCOL[k] for k in ('training_seasons','development_seasons','evaluation_seasons')),[]):
            raise FamilyError('Season outside the frozen NBA scope.')
        source=repo.get('genesis','prop-date-source:'+ref['source_id'])
        if not source or source['definition']['league']!='NBA':raise FamilyError('Captured NBA schedule source required.')
        sources.append(dict(season=season,source_id=ref['source_id'],sha256=source['local_sha256']))
    expected=set(sum((PROTOCOL[k] for k in ('training_seasons','development_seasons','evaluation_seasons')),[]))
    if seen!=expected:raise FamilyError('Frozen protocol requires all declared NBA seasons; gaps must be versioned explicitly.')
    row=dict(protocol=PROTOCOL,source_cohort=sorted(sources,key=lambda x:x['season']),frozen_at=now(),
             implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
             parameters_frozen_before_this_run_outcomes=True,prior_inspection_disclosed=True)
    return repo.append('genesis','nba_baseline_protocol','nba-baseline-protocol:'+manifest['id'],row,row['frozen_at'])


def load_games(repo, frozen):
    """Retain excluded/unresolved source identities in audit, never force labels."""
    groups=defaultdict(list);other=[]
    for ref in frozen['source_cohort']:
        source=repo.get('genesis','prop-date-source:'+ref['source_id'])
        if source['local_sha256']!=ref['sha256']:raise FamilyError('Frozen source hash changed.')
        for index,r in enumerate(read_rows(repo,source),2):
            base=dict(source_id=ref['source_id'],source_sha256=ref['sha256'],source_csv_row=index,
                      game_id=r.get('game_id'),season=ref['season'])
            if r['season']!=str(ref['season']):raise FamilyError('Schedule season disagrees with frozen cohort.')
            if r['season_type']!='regular-season':
                other.append(dict(base,reason='OTHER_COMPETITION_STAGE_RETAINED_SEPARATELY',source_stage=r['season_type']));continue
            if not r['game_id'].strip():other.append(dict(base,reason='MISSING_GAME_ID'));continue
            groups[(ref['season'],r['game_id'])].append((base,r))
    games=[];unresolved=[]
    for (season,game_id),versions in groups.items():
        keys={(r['season'],r['season_type'],r['game_date'],r['home_team_id'],r['away_team_id'],r.get('home_pts'),r.get('away_pts')) for b,r in versions}
        provenance=[b for b,r in versions]
        if len(keys)!=1:
            unresolved.append(dict(game_id=game_id,season=season,reason='CONFLICTING_SCHEDULE_VERSIONS',source_rows=provenance));continue
        r=versions[0][1];reasons=[]
        try:
            day=date.fromisoformat(r['game_date']).isoformat()
            if day!=r['game_date']:raise ValueError()
            if date.fromisoformat(day).year not in (season-1,season):reasons.append('SEASON_DATE_DISAGREEMENT')
        except ValueError:reasons.append('INVALID_CALENDAR_DATE');day=None
        if not r['home_team_id'] or not r['away_team_id'] or r['home_team_id']==r['away_team_id']:reasons.append('INVALID_TEAM_IDENTITIES')
        try:
            home=float(r['home_pts']);away=float(r['away_pts'])
            if not all(math.isfinite(x) and x>=0 and x==int(x) for x in (home,away)) or home==away:raise ValueError()
            outcome=int(home>away)
        except (KeyError,TypeError,ValueError):outcome=None;reasons.append('FINAL_SCORE_NOT_ESTABLISHED')
        if reasons:
            unresolved.append(dict(game_id=game_id,season=season,reason=reasons,source_rows=provenance));continue
        games.append(dict(game_id=game_id,season=season,game_date=day,home=r['home_team_id'],away=r['away_team_id'],
                          outcome=outcome,source_rows=provenance))
    return sorted(games,key=lambda g:(g['season'],g['game_date'],g['game_id'])),dict(
        unique_regular_season_source_game_ids=len(groups),eligible_scored_games=len(games),
        unresolved_regular_season_games=unresolved,other_stage_or_unidentified_rows=other,
        originals_retained=True,complete_league_census_established=False)


def fit_home_prior(games):
    training=[g for g in games if g['season'] in PROTOCOL['training_seasons']]
    if not training:raise FamilyError('Training cohort is empty.')
    wins=sum(g['outcome'] for g in training);p=(wins+1)/(len(training)+2)
    return dict(training_games=len(training),training_home_wins=wins,home_probability=p,
                smoothing='BETA_1_1_FIXED',home_elo_offset=400*math.log10(p/(1-p)))


def replay(games,fit):
    """At each date snapshot, predictions cannot see that date's outcomes."""
    days=defaultdict(list)
    for g in games:days[(g['season'],g['game_date'])].append(g)
    ratings={};current_season=None;rows=[];previous_dates={}
    for (season,day),batch in sorted(days.items()):
        if season!=current_season:ratings={};previous_dates={};current_season=season
        updates=defaultdict(float)
        for game in sorted(batch,key=lambda g:g['game_id']):
            h=ratings.get(game['home'],1500.);a=ratings.get(game['away'],1500.)
            delta=(h-a+fit['home_elo_offset'])/400
            p=1/(1+10**max(-20,min(20,-delta)))
            row={k:game[k] for k in ('season','game_date','game_id','home','away','source_rows')}
            row.update(home_rating_before_date=h,away_rating_before_date=a,
                       latest_team_result_dates={t:previous_dates.get(t) for t in (game['home'],game['away'])},
                       predictions=dict(equal_chance=.5,training_home_prior=fit['home_probability'],season_reset_elo=p))
            # Outcome is retained for retrospective scoring, not included in prediction inputs.
            row['outcome']=game['outcome'];rows.append(row)
            change=20*(game['outcome']-p);updates[game['home']]+=change;updates[game['away']]-=change
        for team,change in updates.items():ratings[team]=ratings.get(team,1500.)+change;previous_dates[team]=day
    return rows


def metrics(rows,engine):
    if not rows:return dict(games=0,brier=None,log_loss=None,accuracy=None,calibration=[])
    briers=[];logs=[];correct=0;bins=defaultdict(list)
    for r in rows:
        p=r['predictions'][engine];score=binary_scores(p,r['outcome']);briers.append(score['binary_brier']);logs.append(score['log_loss'])
        correct+=int(int(p>=.5)==r['outcome']);bins[min(9,int(p*10))].append((p,r['outcome']))
    calibration=[dict(bin=k,probability_range=[k/10,(k+1)/10],games=len(v),mean_prediction=mean(p for p,y in v),observed_home_win_rate=mean(y for p,y in v)) for k,v in sorted(bins.items())]
    return dict(games=len(rows),brier=mean(briers),log_loss=mean(logs),accuracy=correct/len(rows),calibration=calibration)


def evaluate(rows):
    reports={}
    for name,key in [('training','training_seasons'),('development','development_seasons'),('evaluation','evaluation_seasons')]:
        cohort=[r for r in rows if r['season'] in PROTOCOL[key]]
        reports[name]={e:metrics(cohort,e) for e in ('equal_chance','training_home_prior','season_reset_elo')}
    cohort=[r for r in rows if r['season'] in PROTOCOL['evaluation_seasons']]
    diffs=[(r['game_date'],(r['predictions']['training_home_prior']-r['outcome'])**2-(r['predictions']['season_reset_elo']-r['outcome'])**2) for r in cohort]
    paired=block_interval(diffs,draws=2000,seed=2101)
    base=reports['evaluation']['training_home_prior']['brier'];elo=reports['evaluation']['season_reset_elo']['brier']
    return dict(cohorts=reports,evaluation_brier_difference_home_prior_minus_elo=paired,
                evaluation_relative_brier_reduction=(base-elo)/base if base else None,
                evaluation_accuracy_difference=reports['evaluation']['season_reset_elo']['accuracy']-reports['evaluation']['training_home_prior']['accuracy'] if cohort else None,
                interpretation='RETROSPECTIVE_ALREADY_INSPECTED_SOURCE_EVALUATION_NOT_PROSPECTIVE_OR_BETTING_EDGE_PROOF',
                automatic_model_promotion=False,tonight_forecasts_issued=0,player_prop_performance_established=False)


def benchmark(repo,manifest):
    frozen=repo.get('genesis','nba-baseline-protocol:'+manifest['id'])
    if not frozen:raise FamilyError('Freeze the protocol/source cohort before running the benchmark.')
    validate_protocol(manifest['protocol'])
    if {(r['season'],r['source_id']) for r in manifest['schedule_sources']}!={(r['season'],r['source_id']) for r in frozen['source_cohort']}:
        raise FamilyError('Requested source cohort differs from the frozen protocol.')
    if frozen['implementation_sha256']!=hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
        raise FamilyError('Implementation changed after protocol freeze; version a new experiment.')
    games,audit=load_games(repo,frozen);fit=fit_home_prior(games);rows=replay(games,fit);report=evaluate(rows)
    result=dict(protocol_hash=digest(frozen),fit=fit,source_audit=audit,evaluation=report,
                prediction_rows_hash=digest(rows),recorded_at=now(),fortress='HOLD',vault='NO_PROMOTION',
                limitations=['Prior source inspection means the evaluation is not an untouched holdout.',
                             'Recovered source capture times do not establish historical pregame publication times.',
                             'Calendar-date batching prevents same-day result leakage but is not an exact timestamp replay.',
                             'Ratings reset every season; 2024 is missing and no carry-over is fabricated.',
                             'No market odds, injuries, player opportunity, postseason or preseason inputs are included.',
                             'Date-block intervals are conditional diagnostics and do not remove repeated-team dependence.',
                             'Home-win forecasts do not establish player-prop probabilities or profitable betting.'])
    repo.append('genesis','nba_baseline_benchmark','nba-baseline-benchmark:'+digest(result),result,result['recorded_at'])
    return result,rows
