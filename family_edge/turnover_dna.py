"""TURNOVER-DNA-001: chronological research baseline, not a wagering signal."""
import csv,math
from datetime import datetime,timedelta,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from .domain import digest,moment
from .statistics import binary_scores,wilson,block_interval
from .exact_market_replay import write_once,read_seal

PROTOCOL={'id':'TURNOVER_DNA_001_R1','lane':'CHRONOLOGICAL_RECONSTRUCTION','seasons':[2016,2017,2018],'unopened_future_validation_season':2019,'minimum_team_games':4,'lookback':8,'league_pseudo_games':8,'offense_opponent_mix':0.5,'classification_threshold':0.7,'availability_proxy':'Game calendar date plus two days at12:00UTC, conservative assumed publication delay; not archived capture proof','research_only':True}

def count(x):
    if type(x) is bool:raise ValueError('Boolean is not a turnover count')
    try:v=float(x)
    except (TypeError,ValueError):raise ValueError('Missing count is UNKNOWN, not zero')
    if not math.isfinite(v) or v<0 or v!=int(v):raise ValueError('Nonnegative integer count required')
    return int(v)

def validate(rows):
    seen=set()
    for r in rows:
        key=(r['game_id'],r['entity_id'])
        if key in seen:raise ValueError('Duplicate game/entity')
        seen.add(key)
        if r['season'] not in PROTOCOL['seasons']:raise ValueError('Undeclared/protected season excluded')
        if moment(r['available_at'])<=moment(r['starts_at']):raise ValueError('Postgame observations cannot predate game')
        for f in ['interceptions','fumbles','fumbles_lost']:count(r[f])
        if r['fumbles_lost']>r['fumbles']:raise ValueError('Fumbles lost exceed fumbles')
        if r['turnovers']!=r['interceptions']+r['fumbles_lost']:raise ValueError('Turnovers are interceptions plus fumbles LOST')
    return rows

def load_dataset(team_paths,player_paths,schedule_path):
    # Only declared regular-season schedule rows enter this research dataset.
    schedule={}
    for s in csv.DictReader(Path(schedule_path).open()):
        if int(s['season']) in PROTOCOL['seasons'] and s['game_type']=='REG':schedule[s['game_id']]=s
    def timing(r):
        s=schedule[r['game_id']]
        start=datetime.fromisoformat(s['gameday']+'T'+s['gametime']).replace(tzinfo=ZoneInfo('America/New_York'))
        available=datetime.fromisoformat(s['gameday']).replace(tzinfo=timezone.utc)+timedelta(days=2,hours=12)
        return start.isoformat(),available.isoformat()
    teams=[];players=[]
    for paths,output,kind in [(team_paths,teams,'TEAM'),(player_paths,players,'PLAYER')]:
        for path in paths:
            for r in csv.DictReader(Path(path).open()):
                if r['season_type']!='REG':continue
                season=int(r['season'])
                if season not in PROTOCOL['seasons']:raise ValueError('Season outside protocol')
                start,available=timing(r)
                fields=['passing_interceptions','fumbles_total','fumbles_lost_total']
                values=[count(r[k]) for k in fields]
                item=dict(game_id=r['game_id'],season=season,week=int(r['week']),team=r['team'],opponent=r['opponent_team'],entity_id=r['team'] if kind=='TEAM' else r['player_id'],entity_name=r['team'] if kind=='TEAM' else r['player_name'],position=kind if kind=='TEAM' else r['position'],starts_at=start,available_at=available,interceptions=values[0],fumbles=values[1],fumbles_lost=values[2],turnovers=values[0]+values[2],source_file=Path(path).name,kind=kind)
                if kind=='PLAYER':
                    item.update(pass_attempts=count(r['attempts']),ball_touches=count(r['carries'])+count(r['receptions']),ballcarrier_fumbles=count(r['rushing_fumbles'])+count(r['receiving_fumbles']),ballcarrier_fumbles_lost=count(r['rushing_fumbles_lost'])+count(r['receiving_fumbles_lost']),offensive_fumbles=count(r['rushing_fumbles'])+count(r['receiving_fumbles'])+count(r['sack_fumbles']),offensive_fumbles_lost=count(r['rushing_fumbles_lost'])+count(r['receiving_fumbles_lost'])+count(r['sack_fumbles_lost']))
                output.append(item)
    validate(teams);validate(players)
    pairs={}
    for r in teams:pairs.setdefault(r['game_id'],[]).append(r)
    for pair in pairs.values():
        if len(pair)!=2 or pair[0]['opponent']!=pair[1]['team'] or pair[1]['opponent']!=pair[0]['team']:raise ValueError('Complete matching team pair required')
        for r,o in [(pair[0],pair[1]),(pair[1],pair[0])]:r['takeaways']=o['turnovers']
    return teams,players

def prior(rows,cutoff,game_id):
    at=moment(cutoff)
    return [r for r in rows if r['game_id']!=game_id and moment(r['starts_at'])<at and moment(r['available_at'])<=at]

def entity_forecast(rows,request):
    if set(request)!={'game_id','entity_id','team','cutoff_at','target_starts_at','role'}:raise ValueError('Pregame identity-only request required; outcomes prohibited')
    if moment(request['cutoff_at'])>moment(request['target_starts_at']):raise ValueError('Pregame cutoff required')
    if request['role'] not in {'QB','BALL_CARRIER'}:raise ValueError('Explicit QB or BALL_CARRIER role required')
    eligible=prior(rows,request['cutoff_at'],request['game_id'])
    if request['role']=='QB':eligible=[r for r in eligible if r.get('position')=='QB' and r.get('pass_attempts',0)>0]
    else:eligible=[r for r in eligible if r.get('position') in {'RB','FB','WR','TE','QB'} and r.get('ball_touches',0)>0]
    hist=sorted([r for r in eligible if r['entity_id']==request['entity_id'] and r['team']==request['team']],key=lambda r:moment(r['starts_at']))[-8:]
    if not hist:return {'status':'UNKNOWN_NO_ELIGIBLE_HISTORY','samples':0,'interception_probability':None,'fumble_probability':None,'release':False}
    hist=[dict(r,fumbles=r['offensive_fumbles'] if request['role']=='QB' else r['ballcarrier_fumbles'],fumbles_lost=r['offensive_fumbles_lost'] if request['role']=='QB' else r['ballcarrier_fumbles_lost']) for r in hist]
    out={'status':'CONDITIONAL_RESEARCH_BASELINE','samples':len(hist),'history_ids':[r['game_id'] for r in hist],'lane':PROTOCOL['lane'],'conditional_on_participation_and_comparable_role':True,'release':False}
    for f,name in [('interceptions','interception'),('fumbles','fumble'),('fumbles_lost','fumble_lost')]:
        hits=sum(r[f]>0 for r in hist);n=len(hist)
        out[name+'_probability']=(hits+1)/(n+2) if name!='interception' or request['role']=='QB' else None;out[name+'_observed_rate_wilson95']=wilson(hits,n) if name!='interception' or request['role']=='QB' else None;out[name+'_expected_count']=(sum(r[f] for r in hist)+1)/(n+1) if name!='interception' or request['role']=='QB' else None
    out['interval_limit']='Wilson intervals describe past event frequency, not full forecast uncertainty; roles/opponent/source revision not covered'
    return out

def team_forecast(rows,request):
    if set(request)!={'game_id','team','opponent','cutoff_at','target_starts_at'}:raise ValueError('Identity-only pregame request required')
    if moment(request['cutoff_at'])>moment(request['target_starts_at']):raise ValueError('Pregame cutoff required')
    history=prior(rows,request['cutoff_at'],request['game_id'])
    own=sorted([r for r in history if r['team']==request['team']],key=lambda r:moment(r['starts_at']))[-8:]
    opp=sorted([r for r in history if r['team']==request['opponent']],key=lambda r:moment(r['starts_at']))[-8:]
    if min(len(own),len(opp))<4:return {'status':'UNKNOWN_SHORT_HISTORY','release':False}
    p0=(sum(r['turnovers']>0 for r in history)+1)/(len(history)+2);mu0=(sum(r['turnovers'] for r in history)+1)/(len(history)+1)
    def sm(rs,f,event=False):return (sum((r[f]>0) if event else r[f] for r in rs)+8*(p0 if event else mu0))/(len(rs)+8)
    p=.5*(sm(own,'turnovers',True)+sm(opp,'takeaways',True));mu=.5*(sm(own,'turnovers')+sm(opp,'takeaways'))
    return dict(status='UNCALIBRATED_RESEARCH_PROTOTYPE',probability_at_least_one=p,expected_turnover_count=mu,league_baseline_p=p0,league_baseline_count=mu0,own_samples=len(own),opponent_samples=len(opp),history_game_ids=sorted({r['game_id'] for r in own+opp}),historical_own_rate_wilson95=wilson(sum(r['turnovers']>0 for r in own),len(own)),forecast_probability_interval=None,joint_game_probability=None,risk_class='HIGH_RESEARCH_BAND' if p>=.8 else 'MID_RESEARCH_BAND' if p>=.6 else 'LOW_RESEARCH_BAND',risk_class_scope='Lab bands only, not approved selection categories',release=False)

def summarize(rows):
    if not rows:return dict(n=0,brier=None,log_loss=None)
    result={}
    for model in ['candidate','baseline']:
        scores=[binary_scores(r[model],r['outcome']) for r in rows]
        errors=[r[model+'_count']-r['actual_count'] for r in rows]
        result[model]=dict(n=len(rows),brier=sum(s['binary_brier'] for s in scores)/len(rows),log_loss=sum(s['log_loss'] for s in scores)/len(rows),count_mae=sum(abs(x) for x in errors)/len(errors),count_rmse=math.sqrt(sum(x*x for x in errors)/len(errors)))
    bins=[]
    for low,high in [(0,.6),(.6,.7),(.7,.8),(.8,1.0000001)]:
        rs=[r for r in rows if low<=r['candidate']<high]
        bins.append(dict(lower=low,upper=high,n=len(rs),mean_prediction=sum(r['candidate'] for r in rs)/len(rs) if rs else None,observed_rate=sum(r['outcome'] for r in rs)/len(rs) if rs else None))
    tp=sum(r['candidate']>=.7 and r['outcome']==1 for r in rows);fp=sum(r['candidate']>=.7 and r['outcome']==0 for r in rows);fn=sum(r['candidate']<.7 and r['outcome']==1 for r in rows)
    result.update(calibration=bins,classification_threshold=.7,true_positives=tp,false_positives=fp,false_negatives=fn,precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,paired_brier_difference=block_interval([(f"{r['season']}_{r['week']}",(r['candidate']-r['outcome'])**2-(r['baseline']-r['outcome'])**2) for r in rows],draws=500,seed=32801))
    return result

def backtest(rows):
    validate(rows);predictions=[];skipped=0
    for r in sorted(rows,key=lambda r:(moment(r['starts_at']),r['game_id'],r['team'])):
        request=dict(game_id=r['game_id'],team=r['team'],opponent=r['opponent'],cutoff_at=r['starts_at'],target_starts_at=r['starts_at'])
        f=team_forecast(rows,request)
        if f['status']=='UNKNOWN_SHORT_HISTORY':skipped+=1;continue
        predictions.append(dict(game_id=r['game_id'],team=r['team'],season=r['season'],week=r['week'],candidate=f['probability_at_least_one'],baseline=f['league_baseline_p'],candidate_count=f['expected_turnover_count'],baseline_count=f['league_baseline_count'],actual_count=r['turnovers'],outcome=int(r['turnovers']>0),history_game_ids=f['history_game_ids']))
    return dict(protocol=PROTOCOL,predictions=predictions,metrics=summarize(predictions),by_season={str(y):summarize([r for r in predictions if r['season']==y]) for y in PROTOCOL['seasons']},skipped_short_history=skipped,unique_evaluated_games=len({r['game_id'] for r in predictions}),prediction_lane='CHRONOLOGICAL_RECONSTRUCTION_NOT_ARCHIVED_PREGAME',market_turnover_baseline='UNKNOWN_NOT_ACQUIRED',current_family_prediction_comparison='UNKNOWN_NO_MATCHED_TURNOVER_FORECASTS',independent_validation=False,validated_improvement=False,release=False)

def record(root,run_id,inputs,result):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run ID required')
    p=Path(root)/run_id
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=inputs or read_seal(p/'RESULT.json')['body']!=result:raise ValueError('Immutable research run conflict')
        return result
    write_once(p/'INPUT.json',inputs);write_once(p/'RESULT.json',result);return result

def matchup_forecast(rows,request):
    if set(request)!={'game_id','away','home','cutoff_at','target_starts_at'} or request['away']==request['home']:raise ValueError('Distinct source-bound matchup required')
    parts={}
    for team,opp in [(request['away'],request['home']),(request['home'],request['away'])]:
        parts[team]=team_forecast(rows,dict(game_id=request['game_id'],team=team,opponent=opp,cutoff_at=request['cutoff_at'],target_starts_at=request['target_starts_at']))
    means=[parts[t].get('expected_turnover_count') for t in [request['away'],request['home']]]
    return dict(teams=parts,expected_away_minus_home_turnovers=means[0]-means[1] if None not in means else None,differential_definition='Turnovers COMMITTED by away minus committed by home',joint_probability=None,differential_interval=None,dependence='Shared conditions and game-state coupling not estimated; do not multiply team marginals',release=False)

def diamond_input(research,source_ids):
    return dict(input_type='INDEPENDENT_TURNOVER_RISK',status='HOLD_RESEARCH_ONLY',source_ids=list(source_ids),research=research,selection_adjustment=None,approved_lock=False,independent_validation='PENDING',operational_release=False,automatic_wagering=False)
