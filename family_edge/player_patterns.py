"""B23 retrospective player-pattern laboratory, never a live pick publisher.

Features are emitted for every source-listed regular-season player row before
that date's observations update state. DNP/unknown outcomes remain unscored,
not fabricated zeros. Source-listed membership itself has hindsight bias.
"""
from collections import Counter, defaultdict, deque
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3

import numpy as np

from .domain import FamilyError
from .prop_dates import read_rows


STAT_LINES = {
    'points': [9.5, 14.5, 19.5, 24.5, 29.5],
    'rebounds_total': [1.5, 3.5, 5.5, 7.5, 9.5],
    'assists': [1.5, 3.5, 5.5, 7.5],
    'three_pointers_made': [.5, 1.5, 2.5, 3.5],
}
STATS = tuple(STAT_LINES)
MARKETS = tuple((s, line) for s, lines in STAT_LINES.items() for line in lines)
CONTEXTS = (
    'ALL_WARMED', 'HIGH_ROLE', 'STABLE_HIGH_ROLE', 'ROLE_UP', 'ROLE_DOWN',
    'HIGH_ROLE_UP', 'HIGH_ROLE_HOME', 'HIGH_ROLE_AWAY', 'HIGH_ROLE_TEAM_B2B',
    'HIGH_ROLE_TEAM_REST_2PLUS', 'HIGH_ROLE_SOFT_OPP', 'HIGH_ROLE_HARD_OPP',
    'HIGH_ROLE_HIT80', 'HIGH_ROLE_HIT90', 'STABLE_HIGH_ROLE_HIT90',
    'HIGH_ROLE_SOFT_OPP_HIT80', 'HIGH_ROLE_UP_HIT80',
)
FEATURE_NAMES = ('history_count', 'minutes_recent3', 'minutes_previous7',
                 'minutes_range3', 'is_home', 'team_days_since_game',
                 'opponent_allowed_ratio_points', 'opponent_allowed_ratio_rebounds_total',
                 'opponent_allowed_ratio_assists', 'opponent_allowed_ratio_three_pointers_made')
PROTOCOL = dict(
    version='B23_PLAYER_PATTERNS_V1', league='NBA', stage='regular-season',
    training_seasons=list(range(1997, 2019)),
    development_seasons=[2019, 2020, 2021, 2022, 2023, 2025],
    evaluation_seasons=[2026], known_missing_seasons=[2024],
    stats_and_research_over_lines=STAT_LINES, contexts=list(CONTEXTS),
    hypotheses=len(MARKETS)*len(CONTEXTS),
    history='10 prior-date complete measured appearances, same season and team',
    role='recent3 versus previous7 minutes; high>=28; up>=4; down<=-4; stable range<=6 and abs(change)<=3',
    opponent='last10 complete opponent concessions / league cumulative prior-date mean; soft>=1.05; hard<=.95; >=100 league team-games',
    complete_team_total='all measured rows valid, summed minutes 235..360; totals are a proxy, not adjusted defensive strength',
    update_order='EMIT_ALL_ROWS_FOR_DATE_BEFORE_UPDATING_ANY_STATE',
    same_date_duplicate_player='retain outside feature denominator; no arbitrary ordering',
    baseline='(last10 threshold hits+1)/12, plus per-market training-only global residual calibration, clipped .01..99',
    challenger='baseline plus per-market/context mean training residual, clipped .01..99',
    minimum_training_measured=500, minimum_development_measured=200,
    development_gate='positive paired Brier improvement; positive in >=4 development seasons with >=30 measured cases each',
    strategy='for each player/research-line choose first matching development-ranked eligible context; otherwise baseline',
    ranking='development Brier improvement descending, then sample size descending, then candidate ID',
    interval='paired calendar-date block bootstrap 2000 draws seed2301, selected strategy evaluation only',
    high_hit_flag='training and development observed hit rates both >=.90; never a future probability or grade',
    missing_targets='retain DNP and unknown separately; conditional appearance metrics plus unknown sensitivity bounds',
    current_markets_verified=False, historical_market_availability_verified=False,
    historical_pregame_publication_times_verified=False,
    evaluation_previously_inspected=True, untouched_holdout_claim=False,
    multiple_testing='306 fixed correlated hypotheses; development selects, later evaluation diagnoses; no independent confirmation claimed',
    production_release=False, automatic_promotion=False, fortress='HOLD', vault='NO_PROMOTION',
)


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def partition(season):
    for name in ('training','development','evaluation'):
        if int(season) in PROTOCOL[name+'_seasons']:return name
    raise FamilyError('Season outside B23 protocol; no protected data permitted.')


def minutes(text):
    match=re.fullmatch(r'(\d+):([0-5]\d)',text or '')
    return int(match[1])+int(match[2])/60 if match else None


def schedule_map(rows, season):
    groups=defaultdict(list)
    for r in rows:
        if r['season']!=str(season):raise FamilyError('Mixed schedule seasons.')
        if r['season_type']=='regular-season':groups[r['game_id']].append(r)
    good={};bad=[]
    for gid,versions in groups.items():
        identities={(r['game_date'],r['home_team_id'],r['away_team_id']) for r in versions}
        if len(identities)!=1:bad.append(dict(game_id=gid,reason='CONFLICTING_SCHEDULE_IDENTITY'));continue
        day,home,away=next(iter(identities))
        try:
            parsed=date.fromisoformat(day)
            if parsed.isoformat()!=day or parsed.year not in (int(season)-1,int(season)) or not home or not away or home==away:raise ValueError()
        except ValueError:bad.append(dict(game_id=gid,reason='INVALID_SCHEDULE_IDENTITY'));continue
        good[gid]=dict(game_id=gid,game_date=day,home=home,away=away)
    return good,bad


def measured(row):
    """Full four-stat history observation; missing values never become zero."""
    if row['participation']!='MEASURED_APPEARANCE':return None
    m=minutes(row['minutes']);stats=json.loads(row['stats']);issues=json.loads(row['stat_issues'])
    values=[stats.get(s) for s in STATS]
    if m is None or m<=0 or issues.get('all') or any(s in issues for s in STATS):return None
    if any(v is None or not math.isfinite(v) or v<0 or v!=int(v) for v in values):return None
    return m,values


def target(row):
    vals=np.full(len(STATS),-1,dtype=np.int16)
    if row['participation']=='REPORTED_NON_PARTICIPATION':return vals,1
    if row['participation']!='MEASURED_APPEARANCE':return vals,2
    stats=json.loads(row['stats']);issues=json.loads(row['stat_issues'])
    for j,s in enumerate(STATS):
        v=stats.get(s)
        if not issues.get('all') and s not in issues and v is not None and math.isfinite(v) and v>=0 and v==int(v):vals[j]=v
    return vals,0 if np.all(vals>=0) else 2


def build_season(rows, games, season):
    """Returns feature and outcome arrays separately, plus auditable identities.

    Input rows are a season's source-listed records. Current participation,
    minutes and stats affect only targets and subsequent dates' state.
    """
    partition(season)
    days=defaultdict(list);game_days=defaultdict(list);audit=Counter();unresolved=[]
    for gid,g in games.items():game_days[g['game_date']].append(g)
    for r in rows:
        audit['source_rows']+=1
        if r['stage_code']!='2' or r['schedule_stage']!='regular-season':audit['other_stage_retained']+=1;continue
        g=games.get(r['game_id'])
        if (r['date_status']!='SOURCE_IDENTITY_DATE_AGREEMENT' or not g or r['game_date']!=g['game_date'] or r['team_id'] not in (g['home'],g['away'])):
            audit['unresolved_identity_date_rows']+=1
            unresolved.append(dict(game_id=r['game_id'],person_id=r['person_id'],reason=r['date_status']))
            continue
        days[r['game_date']].append(r)
    history={};teamlast={};allowed=defaultdict(lambda:deque(maxlen=10));league_sum=np.zeros(4);league_n=0
    ids=[];features=[];hits=[];targets=[];statuses=[];latest=[]
    for day in sorted(set(days)|set(game_days)):
        batch=sorted(days[day],key=lambda r:(r['game_id'],r['person_id']))
        occurrence=Counter(r['person_id'] for r in batch)
        current_day=date.fromisoformat(day).toordinal()
        for r in batch:
            pid=r['person_id'];team=r['team_id'];g=games[r['game_id']]
            opp=g['away'] if team==g['home'] else g['home']
            prior=history.get(pid);observations=list(prior['observations']) if prior and prior['team']==team else []
            if occurrence[pid]>1:observations=[];audit['same_date_duplicate_player_rows']+=1
            n=len(observations);f=np.full(len(FEATURE_NAMES),np.nan);f[0]=n;h=np.full(len(MARKETS),-1,dtype=np.int8)
            if n==10:
                mm=np.array([x[1] for x in observations]);vv=np.array([x[2] for x in observations])
                f[1:4]=[mm[-3:].mean(),mm[:-3].mean(),np.ptp(mm[-3:])]
                for j,(s,line) in enumerate(MARKETS):h[j]=np.sum(vv[:,STATS.index(s)]>line)
                audit['warmed_rows']+=1
            else:audit['history_warmup_rows']+=1
            f[4]=int(team==g['home'])
            if team in teamlast:f[5]=current_day-teamlast[team]
            if len(allowed[opp])==10 and league_n>=100:
                av=np.mean(allowed[opp],axis=0);den=league_sum/league_n
                f[6:]=np.divide(av,den,out=np.full(4,np.nan),where=den>0)
            ids.append((str(season),day,r['game_id'],pid,team,opp))
            features.append(f);hits.append(h)
            vals,status=target(r);targets.append(vals);statuses.append(status)
            latest.append(observations[-1][0] if observations else '')
            audit['target_'+{0:'measured_all_four',1:'reported_DNP',2:'unknown_or_partial'}[status]]+=1
        # Only now may this date's results enter any future predictor state.
        totals=defaultdict(list)
        for r in batch:
            obs=measured(r)
            if r['participation']=='MEASURED_APPEARANCE':totals[(r['game_id'],r['team_id'])].append(obs)
            if occurrence[r['person_id']]>1:continue
            pid=r['person_id'];team=r['team_id']
            if pid not in history or history[pid]['team']!=team:history[pid]=dict(team=team,observations=deque(maxlen=10))
            if obs:history[pid]['observations'].append((day,obs[0],obs[1]))
            elif r['participation']=='MEASURED_APPEARANCE':audit['incomplete_history_observations_retained']+=1
        for g in game_days[day]:
            for team,opp in ((g['home'],g['away']),(g['away'],g['home'])):
                teamlast[team]=current_day
                observed=totals.get((g['game_id'],team),[])
                if observed and all(x is not None for x in observed) and 235<=sum(x[0] for x in observed)<=360:
                    total=np.sum([x[1] for x in observed],axis=0)
                    allowed[opp].append(total);league_sum+=total;league_n+=1;audit['complete_team_total_proxies']+=1
                else:audit['unresolved_team_total_proxies']+=1
    n=len(ids)
    if any(len(value)>16 for row in ids for value in row):raise FamilyError('Identity exceeds explicit storage width.')
    return (dict(ids=np.array(ids,dtype='U16').reshape(n,6),features=np.array(features,dtype=np.float32).reshape(n,len(FEATURE_NAMES)),
                hits=np.array(hits,dtype=np.int8).reshape(n,len(MARKETS)),latest_prior_date=np.array(latest,dtype='U10')),
            dict(values=np.array(targets,dtype=np.int16).reshape(n,4),status=np.array(statuses,dtype=np.int8)),dict(audit=audit,unresolved_rows=unresolved))


def context_masks(features, hits, stat):
    warm=features[:,0]==10;m3=features[:,1];delta=m3-features[:,2]
    high=warm&(m3>=28);stable=high&(features[:,3]<=6)&(np.abs(delta)<=3)
    up=warm&(delta>=4);down=warm&(delta<=-4)
    ratio=features[:,6+STATS.index(stat)];soft=ratio>=1.05;hard=ratio<=.95
    masks=(warm,high,stable,up,down,high&up,high&(features[:,4]==1),high&(features[:,4]==0),
           high&(features[:,5]==1),high&(features[:,5]>=2),high&soft,high&hard,
           high&(hits>=8),high&(hits>=9),stable&(hits>=9),high&soft&(hits>=8),high&up&(hits>=8))
    return dict(zip(CONTEXTS,masks))


def summary(mask, values, dnp, y, baseline, prediction, dates):
    scored=mask&(values>=0);unknown=mask&(values<0)&~dnp
    n=int(scored.sum());wins=int(y[scored].sum());u=int(unknown.sum())
    if not n:return dict(measured=0,hits=0,hit_rate=None,brier=None,baseline_brier=None,brier_improvement=None,
                         listed_candidates=int(mask.sum()),reported_DNP=int((mask&dnp).sum()),unknown=u,unknown_sensitivity_bounds=None)
    difference=(baseline[scored]-y[scored])**2-(prediction[scored]-y[scored])**2
    return dict(measured=n,hits=wins,misses=n-wins,hit_rate=wins/n,
                mean_model_estimate=float(prediction[scored].mean()),baseline_brier=float(np.mean((baseline[scored]-y[scored])**2)),
                brier=float(np.mean((prediction[scored]-y[scored])**2)),brier_improvement=float(difference.mean()),
                listed_candidates=int(mask.sum()),reported_DNP=int((mask&dnp).sum()),unknown=u,
                unknown_sensitivity_bounds=[wins/(n+u),(wins+u)/(n+u)] if n+u else None,
                sensitivity_scope='source-listed candidates only; DNP excluded; absent source players not bounded')


def read_partition(out, name):
    with np.load(Path(out)/(name+'_features.npz'),allow_pickle=False) as z:f={k:z[k] for k in z.files}
    with np.load(Path(out)/(name+'_outcomes.npz'),allow_pickle=False) as z:y={k:z[k] for k in z.files}
    if len(f['ids'])!=len(y['values']):raise FamilyError('Feature/target row count disagrees.')
    return f,y


def learn(train, development):
    """Fits on training; ranks solely on development. Evaluation not accepted."""
    tf,ty=train;df,dy=development;models={};candidates=[]
    for mi,(stat,line) in enumerate(MARKETS):
        si=STATS.index(stat);tv=ty['values'][:,si];dv=dy['values'][:,si]
        tlabel=tv>line;dlabel=dv>line
        tw=(tf['features'][:,0]==10)&(tv>=0);dw=(df['features'][:,0]==10)&(dv>=0)
        rawt=(tf['hits'][:,mi].astype(float)+1)/12;rawd=(df['hits'][:,mi].astype(float)+1)/12
        if not tw.any():raise FamilyError('Empty training market denominator.')
        global_shift=float(np.mean(tlabel[tw]-rawt[tw]))
        tb=np.clip(rawt+global_shift,.01,.99);db=np.clip(rawd+global_shift,.01,.99)
        models[str(mi)]=dict(stat=stat,line=line,global_shift=global_shift)
        tm=context_masks(tf['features'],tf['hits'][:,mi],stat);dm=context_masks(df['features'],df['hits'][:,mi],stat)
        for context in CONTEXTS:
            tid=f'{mi:02d}_{context}';ts=tm[context]&(tv>=0)
            adj=float(np.mean(tlabel[ts]-tb[ts])) if ts.any() else 0.
            tp=np.clip(tb+adj,.01,.99);dp=np.clip(db+adj,.01,.99)
            tr=summary(tm[context],tv,ty['status']==1,tlabel,tb,tp,tf['ids'][:,1])
            dev=summary(dm[context],dv,dy['status']==1,dlabel,db,dp,df['ids'][:,1])
            per_season={}
            for season in PROTOCOL['development_seasons']:
                mm=dm[context]&(df['ids'][:,0]==str(season))
                per_season[str(season)]=summary(mm,dv,dy['status']==1,dlabel,db,dp,df['ids'][:,1])
            positive=sum(r['measured']>=30 and r['brier_improvement']>0 for r in per_season.values())
            reasons=[]
            if tr['measured']<PROTOCOL['minimum_training_measured']:reasons.append('TRAINING_SAMPLE_LIMIT')
            if dev['measured']<PROTOCOL['minimum_development_measured']:reasons.append('DEVELOPMENT_SAMPLE_LIMIT')
            if not dev['measured'] or dev['brier_improvement']<=0:reasons.append('NO_DEVELOPMENT_BRIER_IMPROVEMENT')
            if positive<4:reasons.append('FEWER_THAN_FOUR_POSITIVE_DEVELOPMENT_SEASONS')
            candidates.append(dict(id=tid,market_index=mi,stat=stat,line=line,side='over',context=context,training_adjustment=adj,
                                   training=tr,development=dev,development_seasons=per_season,
                                   eligible_for_research_strategy=not reasons,investigation_reasons=reasons,
                                   historical_90_flag=bool(tr['measured'] and dev['measured'] and tr['hit_rate']>=.9 and dev['hit_rate']>=.9),
                                   future_probability=None,grade=None,current_market_verified=False,candidate_retained=True))
    ranked=sorted([r for r in candidates if r['eligible_for_research_strategy']],
                  key=lambda r:(-r['development']['brier_improvement'],-r['development']['measured'],r['id']))
    return dict(markets=models,candidates=candidates,strategy_order=[r['id'] for r in ranked],
                ranking_used_evaluation=False,automatic_promotion=False)


def date_block_interval(dates, differences, draws=2000, seed=2301):
    unique,inverse=np.unique(dates,return_inverse=True)
    sums=np.bincount(inverse,weights=differences);counts=np.bincount(inverse)
    if not len(unique):return None
    rng=np.random.default_rng(seed);sample=rng.integers(0,len(unique),size=(draws,len(unique)))
    vals=sums[sample].sum(axis=1)/counts[sample].sum(axis=1)
    return dict(mean=float(np.mean(differences)),lower=float(np.quantile(vals,.025)),upper=float(np.quantile(vals,.975)),
                dates=len(unique),draws=draws,method='paired_date_block_bootstrap',
                limitation='Conditional diagnostic; repeated players/teams across dates and prior inspection remain.')


def evaluate(data, model, *, bootstrap=True, prediction_path=None):
    f,t=data;records=[];candidate_results=[];diffs=[];days=[];selected_diffs=[];selected_days=[]
    candidates={r['id']:r for r in model['candidates']};selected_counts=Counter();pooled={k:[] for k in ('y','baseline','raw','prediction')}
    prediction_columns=[];chosen_columns=[]
    for mi,(stat,line) in enumerate(MARKETS):
        si=STATS.index(stat);v=t['values'][:,si];label=v>line
        masks=context_masks(f['features'],f['hits'][:,mi],stat);warm=masks['ALL_WARMED']
        raw=(f['hits'][:,mi].astype(float)+1)/12
        base=np.clip(raw+model['markets'][str(mi)]['global_shift'],.01,.99)
        pred=base.copy();chosen=np.full(len(v),'',dtype='U50')
        for cid in model['strategy_order']:
            r=candidates[cid]
            if r['market_index']!=mi:continue
            use=masks[r['context']]&(chosen=='')
            pred[use]=np.clip(base[use]+r['training_adjustment'],.01,.99);chosen[use]=cid
        scored=warm&(v>=0);selected=scored&(chosen!='')
        prediction_columns.append(np.where(warm,pred,np.nan).astype(np.float32));chosen_columns.append(chosen)
        for cid,n in zip(*np.unique(chosen[selected],return_counts=True)):selected_counts[str(cid)]+=int(n)
        sm=summary(warm,v,t['status']==1,label,base,pred,f['ids'][:,1]);sm.update(stat=stat,line=line)
        sm['rolling_only_brier']=float(np.mean((raw[scored]-label[scored])**2)) if scored.any() else None
        sm['context_selected_measured']=int(selected.sum());records.append(sm)
        diff=(base[scored]-label[scored])**2-(pred[scored]-label[scored])**2
        diffs.append(diff);days.append(f['ids'][scored,1])
        selected_diffs.append((base[selected]-label[selected])**2-(pred[selected]-label[selected])**2);selected_days.append(f['ids'][selected,1])
        for key,vals in [('y',label[scored]),('baseline',base[scored]),('raw',raw[scored]),('prediction',pred[scored])]:pooled[key].append(vals)
        for r in model['candidates']:
            if r['market_index']!=mi:continue
            cp=np.clip(base+r['training_adjustment'],.01,.99)
            candidate_results.append(dict(id=r['id'],**summary(masks[r['context']],v,t['status']==1,label,base,cp,f['ids'][:,1])))
    pooled={k:np.concatenate(v) for k,v in pooled.items()};y=pooled['y'];p=pooled['prediction'];b=pooled['baseline']
    cal=[]
    for low,high in ((0,.5),(.5,.7),(.7,.8),(.8,.9),(.9,.95),(.95,1.0001)):
        use=(p>=low)&(p<high);n=int(use.sum())
        cal.append(dict(range=[low,min(high,1)],cases=n,mean_estimate=float(p[use].mean()) if n else None,
                        observed_hit_rate=float(y[use].mean()) if n else None))
    aggregate=dict(market_cells=len(y),baseline_brier=float(np.mean((b-y)**2)),
                   rolling_only_brier=float(np.mean((pooled['raw']-y)**2)),strategy_brier=float(np.mean((p-y)**2)),
                   brier_improvement=float(np.mean((b-y)**2-(p-y)**2)),
                   directional_accuracy=float(np.mean((p>=.5)==y)),baseline_directional_accuracy=float(np.mean((b>=.5)==y)),
                   context_selected_market_cells=sum(selected_counts.values()),calibration=cal,
                   counting_unit='overlapping player/research-threshold cells; NOT independent picks, games, or a daily COA',
                   paired_date_interval=date_block_interval(np.concatenate(days),np.concatenate(diffs)) if bootstrap else None,
                   selected_paired_date_interval=date_block_interval(np.concatenate(selected_days),np.concatenate(selected_diffs)) if bootstrap else None)
    if prediction_path:
        np.savez_compressed(prediction_path,ids=f['ids'],probability_estimates=np.column_stack(prediction_columns),chosen_context=np.column_stack(chosen_columns))
    return dict(aggregate=aggregate,markets=records,candidates=candidate_results,selected_counts=dict(selected_counts))
