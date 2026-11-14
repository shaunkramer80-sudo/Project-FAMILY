"""FL329.3 V05/V06: one frozen development-only interval comparison.
No live forecasts, holdout use, branch independence claim or financial release.
"""
from datetime import datetime
from pathlib import Path
import hashlib,json,math,random,statistics
from .availability_guard import digest
from .exact_market_replay import write_once,read_seal

RECIPE = {'id':'FL3293_ROLLING128_INTERVAL_V1','candidate':'LAST128_PRIOR_SETTLED_SIGNED_RESIDUALS',
          'baseline':'EXPANDING_PRIOR_SETTLED_SIGNED_RESIDUALS','minimum_prior_residuals':64,
          'window':128,'lower_rank':'floor(.1*(n+1)) clamped1..n',
          'upper_rank':'ceil(.9*(n+1)) clamped1..n','lower_bound_floor':0,
          'point_forecast':'UNCHANGED_RETAINED_RECIPE','alpha':0.2,
          'settled_filter':'outcome_available_at <= target.starts_at and prior.starts_at < target.starts_at',
          'window_order':['outcome_available_at','starts_at','game_id'],
          'eligible_seasons':[2016,2017,2018],'lane':'CHRONOLOGICAL_RECONSTRUCTION_ALREADY_INSPECTED_DEVELOPMENT',
          'bootstrap':{'repetitions':2000,'seed':3293,'unit':'SEASON_WEEK','stratify':'SEASON','paired':True},
          'retuning':False,'protected_labels_opened':False,'live_forecast':False,'release':False}


def clock(value):
    if type(value) is not str:raise ValueError('Timestamp text required')
    x=datetime.fromisoformat(value.replace('Z','+00:00'))
    if x.tzinfo is None or x.utcoffset() is None:raise ValueError('Offset timestamp required')
    return x


def number(value):
    if type(value) not in (float,int) or not math.isfinite(value):raise ValueError('Finite numeric value required')
    return value


def interval_score(actual,low,high,alpha=0.2):
    for x in [actual,low,high,alpha]:number(x)
    if not 0<alpha<1 or low>high:raise ValueError('Ordered interval and alpha in(0,1) required')
    return high-low+(2/alpha)*(low-actual if actual<low else actual-high if actual>high else 0)


def forecast(target, history, branch):
    """Target schema excludes outcomes; eligible settled residuals only."""
    if type(target) is not dict or set(target)!={'game_id','season','starts_at','prediction'}:raise ValueError('Outcome-free exact target schema required')
    if branch not in ('baseline','candidate'):raise ValueError('Explicit frozen branch required')
    if type(target['game_id']) is not str or not target['game_id']:raise ValueError('Game identity required')
    if type(target['season']) is not int or target['season'] not in RECIPE['eligible_seasons']:raise ValueError('Development seasons only')
    at=clock(target['starts_at']);point=number(target['prediction']);seen=set();eligible=[]
    if type(history) is not list:raise ValueError('History list required')
    for r in history:
        if type(r) is not dict or set(r)!={'game_id','starts_at','outcome_available_at','residual'}:raise ValueError('Exact residual history schema required')
        if type(r['game_id']) is not str or not r['game_id'] or r['game_id'] in seen:raise ValueError('Unique residual identities required')
        seen.add(r['game_id']);starts=clock(r['starts_at']);available=clock(r['outcome_available_at']);number(r['residual'])
        if available<starts:raise ValueError('Outcome availability before game start')
        if r['game_id']!=target['game_id'] and starts<at and available<=at:eligible.append(r)
    eligible.sort(key=lambda x:(clock(x['outcome_available_at']),clock(x['starts_at']),x['game_id']))
    total=len(eligible);training=eligible[-128:] if branch=='candidate' else eligible
    low=high=None;ranks=None
    if len(training)>=64:
        vals=sorted(r['residual'] for r in training);n=len(vals)
        lr=max(1,min(n,math.floor(.1*(n+1))));ur=max(1,min(n,math.ceil(.9*(n+1))))
        low=max(0,point+vals[lr-1]);high=max(0,point+vals[ur-1]);ranks=[lr,ur]
    return {**target,'branch':branch,'interval_low':low,'interval_high':high,'training_n':len(training),
            'available_prior_n':total,'training_ids':[r['game_id'] for r in training],
            'training_inputs_sha256':digest(training),'latest_residual_available_at':max((r['outcome_available_at'] for r in training),key=clock) if training else None,
            'ranks':ranks,'lane':RECIPE['lane'],'release':False}


def seal_same(path,body):
    path=Path(path)
    if path.exists():
        old=read_seal(path)
        if old['body']!=body:raise ValueError('Append-only semantic replay conflict')
        return old
    return write_once(path,body)


def summarize(rows,branch):
    rs=[r for r in rows if r[branch]['interval_low'] is not None]
    if not rs:return {'n':0,'coverage':None,'mean_width':None,'mean_interval_score':None,'covered':0,'above_upper':0,'below_lower':0}
    below=sum(r['actual_total']<r[branch]['interval_low'] for r in rs);above=sum(r['actual_total']>r[branch]['interval_high'] for r in rs)
    return {'n':len(rs),'covered':len(rs)-below-above,'coverage':(len(rs)-below-above)/len(rs),
            'above_upper':above,'below_lower':below,
            'mean_width':statistics.mean(r[branch]['interval_high']-r[branch]['interval_low'] for r in rs),
            'mean_interval_score':statistics.mean(interval_score(r['actual_total'],r[branch]['interval_low'],r[branch]['interval_high']) for r in rs)}


def paired_week_bootstrap(rows):
    if not rows:raise ValueError('Matched rows required')
    groups={}
    for r in rows:
        week=r['game_id'].split('_')[1];groups.setdefault(r['season'],{}).setdefault(week,[]).append(r)
    rng=random.Random(RECIPE['bootstrap']['seed']);samples={k:[] for k in ('coverage_delta','width_delta','interval_score_delta')}
    for _ in range(RECIPE['bootstrap']['repetitions']):
        chosen=[]
        for season,weeks in sorted(groups.items()):
            keys=sorted(weeks)
            for _ in keys:chosen.extend(weeks[rng.choice(keys)])
        a=summarize(chosen,'baseline');b=summarize(chosen,'candidate')
        for key,field in [('coverage_delta','coverage'),('width_delta','mean_width'),('interval_score_delta','mean_interval_score')]:samples[key].append(b[field]-a[field])
    intervals={}
    for k,v in samples.items():
        v.sort();n=len(v);intervals[k]=[v[math.floor(.025*(n-1))],v[math.ceil(.975*(n-1))]]
    return {'method':'PAIRED_SEASON_STRATIFIED_WEEK_BLOCK_PERCENTILE_BOOTSTRAP','repetitions':RECIPE['bootstrap']['repetitions'],
            'seed':RECIPE['bootstrap']['seed'],'blocks':sum(len(x) for x in groups.values()),'interval_level':0.95,'candidate_minus_baseline':intervals,
            'limitations':['Conditional descriptive uncertainty on already inspected development data.','Does not remove experiment-selection bias or prove future coverage.']}
