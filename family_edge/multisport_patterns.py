"""B24 fixed multi-sport research patterns; no live release or wager interface."""
from collections import Counter,defaultdict,deque
from datetime import date,datetime
import math
import numpy as np
from zoneinfo import ZoneInfo

from .domain import FamilyError

NFL_STATS=('passing_yards','rushing_yards','receiving_yards','receptions','passing_tds')
NFL_LINES=([149.5,199.5,249.5,299.5],[24.5,39.5,59.5,79.5],[24.5,39.5,59.5,79.5],[1.5,2.5,3.5,4.5],[.5,1.5,2.5])
NFL_MARKETS=[dict(stat=s,line=l) for s,lines in zip(NFL_STATS,NFL_LINES) for l in lines]
NFL_CONTEXTS=('ROLE_QUALIFIED','HIGH_VOLUME','STABLE_VOLUME','VOLUME_UP','VOLUME_DOWN','HIT_5_OF_6',
 'HIT_6_OF_6','HIGH_VOLUME_HIT5','STABLE_VOLUME_HIT5','VOLUME_UP_HIT5','SOFT_OPP',
 'HARD_OPP','HIGH_VOLUME_SOFT_OPP','STABLE_VOLUME_HARD_OPP','AFTER_WEEK_GAP','VOLUME_UP_SOFT_OPP')
NBA_CONTEXTS=('HIGH_ROLE_UP_SOFT_OPP','HIGH_ROLE_UP_HIT90','STABLE_HIGH_ROLE_SOFT_OPP',
 'STABLE_HIGH_ROLE_HARD_OPP','STABLE_HIGH_ROLE_HOME','STABLE_HIGH_ROLE_AWAY','STABLE_HIGH_ROLE_B2B',
 'HIGH_ROLE_DOWN_HIT90','HIGH_ROLE_HIT90_REST2PLUS','HIGH_ROLE_HIT90_HARD_OPP',
 'ROLE_UP_SOFT_OPP_HIT80','ROLE_DOWN_HARD_OPP','LONG_BREAK_HIGH_ROLE','HIGH_ROLE_RECENCY_DIP','ROLE_UP_HOME','ROLE_UP_AWAY')
TEAM_CONTEXTS=('ALL_WARMED','HOME_ELO_PLUS100','HOME_ELO_PLUS200','HOME_ELO_MINUS100',
 'HOME_FORM_UP','AWAY_FORM_DOWN','HOME_ATTACK_ADVANTAGE','HOME_DEFENSE_ADVANTAGE',
 'HOME_REST_ADVANTAGE','HOME_SHORT_REST','BOTH_ATTACKS_STRONG','BOTH_DEFENSES_WEAK',
 'ELO_PLUS100_FORM_UP','ELO_PLUS100_REST_ADVANTAGE','HOME_ATTACK_VS_WEAK_DEFENSE','HOME_FORM_DOWN')
NHL_EXTRA=('HOME_XG_ADVANTAGE','HOME_XG_FORM_UP','HOME_GOALS_BELOW_XG','XG_ADVANTAGE_ELO_PLUS100')


def team_markets(sport):
    if sport=='NHL':return [dict(stat='total',line=l) for l in [3.5,4.5,5.5,6.5,7.5]]+[dict(stat='home_score',line=l) for l in [1.5,2.5,3.5]]
    if sport=='MLB':return [dict(stat='home_win',line=.5)]+[dict(stat='total',line=l) for l in [6.5,7.5,8.5,9.5,10.5]]+[dict(stat='home_score',line=l) for l in [2.5,3.5,4.5]]
    if sport=='CFB':return [dict(stat='home_win',line=.5)]+[dict(stat='total',line=l) for l in [35.5,45.5,55.5,65.5,75.5]]+[dict(stat='home_score',line=l) for l in [13.5,20.5,27.5,34.5]]
    raise FamilyError('Unsupported team sport.')


def config():
    from .player_patterns import MARKETS
    return dict(
      NBA=dict(train=list(range(1997,2019)),dev=[2019,2020,2021,2022,2023,2025],evaluation=[2026],
               markets=[dict(stat=s,line=l) for s,l in MARKETS],contexts=list(NBA_CONTEXTS),positive_dev_seasons=4),
      NFL=dict(train=list(range(1999,2014)),dev=[2014,2015,2016],evaluation=[2017,2018,2019],markets=NFL_MARKETS,contexts=list(NFL_CONTEXTS),positive_dev_seasons=2),
      NHL=dict(train=list(range(2008,2018)),dev=[2018,2019,2020,2021],evaluation=[2022,2023,2024,2025],markets=team_markets('NHL'),contexts=list(TEAM_CONTEXTS+NHL_EXTRA),positive_dev_seasons=2),
      MLB=dict(train=[2023],dev=[2024],evaluation=[2025],markets=team_markets('MLB'),contexts=list(TEAM_CONTEXTS),positive_dev_seasons=1),
      CFB=dict(train=list(range(2004,2017)),dev=[2017,2018,2019],evaluation=list(range(2020,2026)),markets=team_markets('CFB'),contexts=list(TEAM_CONTEXTS),positive_dev_seasons=2))


PROTOCOL=dict(version='B24_MULTISPORT_PATTERN_LAB_V1_1',sports=config(),
 minimum_train=200,minimum_dev=60,minimum_per_dev_season=20,
 selection='positive development paired Brier gain and specified number of positive development seasons; development order only',
 training='per-market global residual calibration of lagged baseline; per-context training residual adjustment; estimates clipped .01..99',
 strategy='first matching rule in frozen development ranking per candidate/threshold, otherwise baseline',
 feature_timing='All rows in a calendar date (NFL: source week) predicted before observations update histories.',
 team_history='Last6 scored games, season reset; threshold baseline uses union of both teams last6 game IDs, Beta(1,1).',
 team_win_baseline='Season-reset Elo K20 scale400 home offset50 (zero at reported neutral venues); not optimized.',
 nfl_history='Last6 numeric source-recorded regular-season player games, same season/team; all NFL 2020 and 2025+ excluded at source selection.',
 nfl_opportunity='Prior3 mean attempts>=10 for passing, carries>=4 for rushing, targets>=3 for receiving/receptions; high=25/12/7; up/down=25% prior3 vs preceding3.',
 nba='16 additional conjunctions of existing strictly lagged B23 features; no B23 rule or evaluation overwritten.',
 nhl='MoneyPuck.com noncommercial research only; no commercial betting deployment; no redistribution of raw original in B24 package; prior held sources untouched.',
 nhl_winner='No moneyline test: source goal totals do not establish shootout winners. Goal ties are .5 only for an explicit goal-result Elo proxy.',
 cfb='Team/game patterns only; source college player files not opened; 2026 excluded to preserve sealed game.',
 mlb_suspended_games='Retain source final scores and completion dates in audit, but exclude from scored labels and chronological state until completion-aware replay is implemented. Never apply resumed finals on original game date.',
 research_lines='Chosen thresholds, not verified Hard Rock prices, availability, or settlement scope.',
 prior_inspection='All source histories recovered retrospectively; previously inspected eras are not untouched holdouts.',
 population='NFL/NBA source-listed player rows have hindsight selection bias; conditional frequencies are not verified appearance probabilities.',
 multiple_testing='All fixed, correlated hypotheses retained; no independent confirmatory discoveries or whole-sheet accuracy claim.',
 automatic_promotion=False,fortress='HOLD',vault='NO_PROMOTION')


def part(sport,season):
    if sport=='NFL' and (int(season)==2020 or int(season)>=2025):raise FamilyError('Protected NFL season.')
    for p in ('train','dev','evaluation'):
        if int(season) in PROTOCOL['sports'][sport][p]:return p
    raise FamilyError('Season outside frozen B24 scope.')


def num(x,*,nonnegative=False):
    try:
        n=float(x)
        if not math.isfinite(n) or (nonnegative and n<0):return None
        return n
    except (ValueError,TypeError):return None


def bits(masks):
    out=np.zeros(len(masks[0]),dtype=np.uint32)
    for j,m in enumerate(masks):out|=np.asarray(m,dtype=np.uint32)<<j
    return out


def nba_data(f,t):
    from .player_patterns import MARKETS,STATS
    n=len(f['ids']);raw=np.full((n,len(MARKETS)),np.nan,dtype=np.float32);bm=np.zeros_like(raw,dtype=np.uint32);y=np.full_like(raw,np.nan)
    a=f['features'];warm=a[:,0]==10;high=warm&(a[:,1]>=28);delta=a[:,1]-a[:,2]
    stable=high&(a[:,3]<=6)&(np.abs(delta)<=3);up=warm&(delta>=4);down=warm&(delta<=-4)
    for mi,(stat,line) in enumerate(MARKETS):
        hit=f['hits'][:,mi];ratio=a[:,6+STATS.index(stat)];soft=ratio>=1.05;hard=ratio<=.95
        masks=[high&up&soft,high&up&(hit>=9),stable&soft,stable&hard,stable&(a[:,4]==1),stable&(a[:,4]==0),stable&(a[:,5]==1),
               high&down&(hit>=9),high&(hit>=9)&(a[:,5]>=2),high&(hit>=9)&hard,up&soft&(hit>=8),down&hard,
               high&(a[:,5]>=5),high&(hit<=4),up&(a[:,4]==1),up&(a[:,4]==0)]
        bm[:,mi]=bits(masks);raw[warm,mi]=(hit[warm].astype(float)+1)/12
        val=t['values'][:,STATS.index(stat)];known=val>=0;y[known,mi]=val[known]>line
    return dict(ids=f['ids'].astype('U24'),raw=raw,bits=bm,y=y)


def nfl_data(rows,season):
    part('NFL',season);audit=Counter();groups=defaultdict(list);quarantine=[]
    for index,r in enumerate(rows,2):
        audit['source_rows']+=1
        if r['season']!=str(season):raise FamilyError('Mixed NFL seasons.')
        if r['season_type']!='REG':audit['other_stage_retained']+=1;continue
        if r['player_id'] in ('','0','NA') or not r['game_id'] or not r['team'] or not r['opponent_team']:
            audit['invalid_player_or_game_identity']+=1;quarantine.append(dict(source_row=index,reason='NON_PERSON_OR_MISSING_ID'));continue
        try:
            week=int(r['week'])
            if not 1<=week<=18:raise ValueError()
        except ValueError:audit['invalid_week']+=1;quarantine.append(dict(source_row=index,reason='INVALID_WEEK'));continue
        groups[(week,r['game_id'],r['player_id'])].append((index,r))
    weeks=defaultdict(list)
    for (week,gid,pid),vs in groups.items():
        unique={tuple(sorted(r.items())) for i,r in vs}
        if len(unique)!=1:
            audit['conflicting_versions']+=1;quarantine.append(dict(game_id=gid,player_id=pid,source_rows=[i for i,r in vs],reason='CONFLICTING_VERSIONS'));continue
        weeks[week].append(vs[0][1]);audit['identical_duplicate_rows']+=len(vs)-1
    hist={};allowed=defaultdict(lambda:deque(maxlen=6));league_sum=np.zeros(5);league_n=0
    ids=[];raws=[];bitrows=[];targets=[];latest=[]
    for week,batch in sorted(weeks.items()):
        occurrence=Counter(r['player_id'] for r in batch)
        for r in sorted(batch,key=lambda r:(r['game_id'],r['player_id'])):
            pid=r['player_id'];team=r['team'];opp=r['opponent_team'];old=hist.get(pid)
            history=list(old['rows']) if old and old['team']==team and occurrence[pid]==1 else []
            raw=np.full(len(NFL_MARKETS),np.nan);bm=np.zeros(len(NFL_MARKETS),dtype=np.uint32);y=np.full(len(NFL_MARKETS),np.nan)
            if len(history)==6:
                vals=np.array([x[1] for x in history]);opps=np.array([x[2] for x in history]);gap=week-history[-1][0]
                ratios=np.full(5,np.nan)
                if len(allowed[opp])==6 and league_n>=20:
                    den=league_sum/league_n;ratios=np.divide(np.mean(allowed[opp],axis=0),den,out=ratios,where=den>0)
                for mi,market in enumerate(NFL_MARKETS):
                    si=NFL_STATS.index(market['stat']);oi=0 if si in (0,4) else 1 if si==1 else 2
                    recent=opps[-3:,oi].mean();previous=opps[:3,oi].mean();minimum=[10,4,3][oi];highlevel=[25,12,7][oi]
                    qualified=recent>=minimum
                    if not qualified:continue
                    high=recent>=highlevel;up=recent>=max(minimum,previous*1.25);down=recent<=previous*.75
                    stable=np.ptp(opps[-3:,oi])<=max(2,recent*.35)
                    hits=int(np.sum(vals[:,si]>market['line']));soft=ratios[si]>=1.05;hard=ratios[si]<=.95
                    flags=[True,high,stable,up,down,hits>=5,hits==6,high and hits>=5,stable and hits>=5,up and hits>=5,
                           soft,hard,high and soft,stable and hard,gap>=2,up and soft]
                    bm[mi]=sum(int(v)<<j for j,v in enumerate(flags));raw[mi]=(hits+1)/8
                audit['six_prior_source_rows']+=1
            for mi,market in enumerate(NFL_MARKETS):
                v=num(r.get(market['stat']))
                if v is not None:y[mi]=v>market['line']
            ids.append((str(season),f'{season}-W{week:02d}',r['game_id'],pid,team,opp));raws.append(raw);bitrows.append(bm);targets.append(y);latest.append(f'{season}-W{history[-1][0]:02d}' if history else '')
        totals=defaultdict(list)
        for r in batch:
            values=[num(r.get(s)) for s in NFL_STATS];opportunities=[num(r.get(s),nonnegative=True) for s in ('attempts','carries','targets')]
            totals[(r['game_id'],r['team'],r['opponent_team'])].append(values)
            pid=r['player_id'];team=r['team']
            if occurrence[pid]!=1:audit['same_week_multiple_player_rows']+=1;continue
            if pid not in hist or hist[pid]['team']!=team:hist[pid]=dict(team=team,rows=deque(maxlen=6))
            if all(v is not None for v in values+opportunities):hist[pid]['rows'].append((week,values,opportunities))
            else:audit['incomplete_history_rows_retained']+=1
        for (gid,team,opp),vs in totals.items():
            if all(v is not None for values in vs for v in values):
                total=np.sum(vs,axis=0);allowed[opp].append(total);league_sum+=total;league_n+=1
            else:audit['unresolved_team_total_proxy']+=1
    n=len(ids);data=dict(ids=np.array(ids,dtype='U24').reshape(n,6),raw=np.array(raws,dtype=np.float32).reshape(n,len(NFL_MARKETS)),
        bits=np.array(bitrows,dtype=np.uint32).reshape(n,len(NFL_MARKETS)),y=np.array(targets,dtype=np.float32).reshape(n,len(NFL_MARKETS)),latest=np.array(latest,dtype='U24'))
    return data,dict(counts=dict(audit),quarantine=quarantine)


def team_data(games,sport):
    """Strict date batches; all target-derived updates occur after feature emission."""
    cfg=PROTOCOL['sports'][sport];markets=cfg['markets'];contexts=cfg['contexts'];days=defaultdict(list)
    for g in games:
        part(sport,g['season']);days[(g['season'],g['day'])].append(g)
    ids=[];raws=[];bitrows=[];targets=[];latest=[];state={};ratings={};current=None;audit=Counter()
    scale={'NHL':.5,'MLB':1,'CFB':7}[sport];short={'NHL':1,'MLB':1,'CFB':6}[sport]
    for (season,day),batch in sorted(days.items()):
        if current!=season:state={};ratings={};current=season
        updates=defaultdict(float);ordinal=date.fromisoformat(day).toordinal()
        for g in sorted(batch,key=lambda g:g['id']):
            home=g['home'];away=g['away'];hh=list(state.get(home,[]));ah=list(state.get(away,[]))
            elo=ratings.get(home,1500)-ratings.get(away,1500)
            elo_p=1/(1+10**(-(elo+(0 if g.get('neutral') else 50))/400))
            raw=np.full(len(markets),np.nan);bm=np.zeros(len(markets),dtype=np.uint32);y=np.full(len(markets),np.nan)
            if len(hh)==6 and len(ah)==6:
                h=np.array([x['scores'] for x in hh]);a=np.array([x['scores'] for x in ah])
                hm=h[:,0].mean();am=a[:,0].mean();hc=h[:,1].mean();ac=a[:,1].mean()
                hf=(h[-3:,0]-h[-3:,1]).mean()-(h[:3,0]-h[:3,1]).mean();af=(a[-3:,0]-a[-3:,1]).mean()-(a[:3,0]-a[:3,1]).mean()
                hr=ordinal-date.fromisoformat(hh[-1]['day']).toordinal();ar=ordinal-date.fromisoformat(ah[-1]['day']).toordinal()
                flags=[True,elo>=100,elo>=200,elo<=-100,hf>=scale,af<=-scale,hm-am>=scale,ac-hc>=scale,
                       hr-ar>=2,hr<=short,hm-am>=0 and am>=hc+scale,hc>=am+scale and ac>=hm+scale,
                       elo>=100 and hf>=scale,elo>=100 and hr-ar>=2,hm>=am+scale and ac>=hc+scale,hf<=-scale]
                if sport=='NHL':
                    hx=np.array([x['quality'] for x in hh]);ax=np.array([x['quality'] for x in ah])
                    qadv=np.mean(hx[:,0]-hx[:,1])-np.mean(ax[:,0]-ax[:,1]);qup=np.mean(hx[-3:,0]-hx[-3:,1])-np.mean(hx[:3,0]-hx[:3,1])
                    flags += [qadv>=.5,qup>=.5,hm<=hx[:,0].mean()-.5,qadv>=.5 and elo>=100]
                bit=sum(int(v)<<j for j,v in enumerate(flags));union={x['id']:x for x in hh+ah}
                for mi,m in enumerate(markets):
                    if m['stat']=='home_win':raw[mi]=elo_p
                    else:
                        prior=[sum(x['scores']) if m['stat']=='total' else x['scores'][0] for x in (union.values() if m['stat']=='total' else hh)]
                        raw[mi]=(sum(v>m['line'] for v in prior)+1)/(len(prior)+2)
                    bm[mi]=bit
                audit['warmed_games']+=1
            else:audit['history_warmup_games']+=1
            hs=g['hs'];avs=g['as'];known=hs is not None and avs is not None
            for mi,m in enumerate(markets):
                if known:
                    value=int(hs>avs) if m['stat']=='home_win' and hs!=avs else hs+avs if m['stat']=='total' else hs if m['stat']=='home_score' else None
                    if value is not None:y[mi]=value>m['line']
            ids.append((str(season),day,g['id'],home+'_'+away,home,away));raws.append(raw);bitrows.append(bm);targets.append(y);latest.append(max(hh[-1]['day'] if hh else '',ah[-1]['day'] if ah else ''))
            if known:
                result=1 if hs>avs else 0 if hs<avs else .5
                if hs==avs:audit['recorded_score_ties']+=1
                change=20*(result-elo_p);updates[home]+=change;updates[away]-=change
        for g in batch:
            if g['hs'] is None or g['as'] is None:audit['unresolved_outcomes_retained']+=1;continue
            for team,score,against,q in ((g['home'],g['hs'],g['as'],g.get('hq')),(g['away'],g['as'],g['hs'],g.get('aq'))):
                state.setdefault(team,deque(maxlen=6)).append(dict(id=g['id'],day=day,scores=[score,against],quality=q or [float('nan'),float('nan')]))
        for team,change in updates.items():ratings[team]=ratings.get(team,1500)+change
    n=len(ids);return dict(ids=np.array(ids,dtype='U24').reshape(n,6),raw=np.array(raws,dtype=np.float32).reshape(n,len(markets)),bits=np.array(bitrows,dtype=np.uint32).reshape(n,len(markets)),
        y=np.array(targets,dtype=np.float32).reshape(n,len(markets)),latest=np.array(latest,dtype='U24')),dict(audit)


def mask(data,mi,ci):return np.isfinite(data['raw'][:,mi])&((data['bits'][:,mi]&(1<<ci))!=0)


def metrics(use,y,base,p):
    known=use&np.isfinite(y);n=int(known.sum());unknown=int((use&~np.isfinite(y)).sum());hits=int(y[known].sum())
    return dict(n=n,hits=hits,misses=n-hits,hit_rate=hits/n if n else None,unknown=unknown,
      missing_sensitivity=[hits/(n+unknown),(hits+unknown)/(n+unknown)] if n+unknown else None,
      brier_gain=float(np.mean((base[known]-y[known])**2-(p[known]-y[known])**2)) if n else None)


def fit(data_train,data_dev,sport):
    cfg=PROTOCOL['sports'][sport];rows=[];global_shifts=[]
    for dataset,scope in ((data_train,'train'),(data_dev,'dev')):
        if set(dataset['ids'][:,0])-set(str(s) for s in cfg[scope]):raise FamilyError('Wrong temporal partition passed to model fitting.')
    for mi,market in enumerate(cfg['markets']):
        tr=data_train;dv=data_dev;ty=tr['y'][:,mi];dy=dv['y'][:,mi];warm=np.isfinite(tr['raw'][:,mi])&np.isfinite(ty)
        if not warm.any():global_shifts.append(0.);continue
        gs=float(np.mean(ty[warm]-tr['raw'][warm,mi]));global_shifts.append(gs)
        tb=np.clip(tr['raw'][:,mi]+gs,.01,.99);db=np.clip(dv['raw'][:,mi]+gs,.01,.99)
        for ci,context in enumerate(cfg['contexts']):
            tm=mask(tr,mi,ci);dm=mask(dv,mi,ci);known=tm&np.isfinite(ty)
            shift=float(np.mean(ty[known]-tb[known])) if known.any() else 0.
            train=metrics(tm,ty,tb,np.clip(tb+shift,.01,.99));dev=metrics(dm,dy,db,np.clip(db+shift,.01,.99))
            season_reports={}
            for season in cfg['dev']:season_reports[str(season)]=metrics(dm&(dv['ids'][:,0]==str(season)),dy,db,np.clip(db+shift,.01,.99))
            pos=sum(r['n']>=PROTOCOL['minimum_per_dev_season'] and r['brier_gain']>0 for r in season_reports.values());reasons=[]
            if train['n']<PROTOCOL['minimum_train']:reasons.append('TRAINING_SAMPLE_LIMIT')
            if dev['n']<PROTOCOL['minimum_dev']:reasons.append('DEVELOPMENT_SAMPLE_LIMIT')
            if not dev['n'] or dev['brier_gain']<=0:reasons.append('NO_DEVELOPMENT_IMPROVEMENT')
            if pos<cfg['positive_dev_seasons']:reasons.append('DEVELOPMENT_SEASON_STABILITY_LIMIT')
            rows.append(dict(id=f'{sport}_{mi:02d}_{ci:02d}',sport=sport,mi=mi,ci=ci,market=market,context=context,shift=shift,train=train,dev=dev,dev_seasons=season_reports,
              research_eligible=not reasons,reasons=reasons,candidate_retained=True,historical_90_flag=bool(train['n']>=200 and dev['n']>=60 and train['hit_rate']>=.9 and dev['hit_rate']>=.9),future_probability=None,grade=None))
    rank=sorted([r for r in rows if r['research_eligible']],key=lambda r:(-r['dev']['brier_gain'],-r['dev']['n'],r['id']))
    return dict(sport=sport,candidates=rows,global_shifts=global_shifts,order=[r['id'] for r in rank],evaluation_used_for_selection=False)


def predict(data,model):
    raw=data['raw'];base=np.clip(raw+np.array(model['global_shifts']),.01,.99);p=base.copy();chosen=np.zeros_like(data['bits'],dtype=np.int16)
    byid={r['id']:r for r in model['candidates']}
    for rank,cid in enumerate(model['order'],1):
        r=byid[cid];mi=r['mi'];use=mask(data,mi,r['ci'])&(chosen[:,mi]==0)
        p[use,mi]=np.clip(base[use,mi]+r['shift'],.01,.99);chosen[use,mi]=rank
    return base,p,chosen


def score(data,model):
    base,p,chosen=predict(data,model);y=data['y'];valid=np.isfinite(base)&np.isfinite(y);dif=(base-y)**2-(p-y)**2
    allrows=[]
    for r in model['candidates']:
        mi=r['mi'];cp=np.clip(base[:,mi]+r['shift'],.01,.99)
        allrows.append(dict(id=r['id'],**metrics(mask(data,mi,r['ci']),y[:,mi],base[:,mi],cp)))
    per_season={}
    for season in np.unique(data['ids'][:,0]):
        use=valid&(data['ids'][:,0]==season)[:,None]
        per_season[str(season)]=dict(cells=int(use.sum()),brier_gain=float(dif[use].mean()) if use.any() else None)
    from .player_patterns import date_block_interval
    times=np.broadcast_to(data['ids'][:,1,None],y.shape)[valid]
    interval=date_block_interval(times,dif[valid]) if valid.any() else None
    if interval:
        interval['unit']='source_week' if model['sport']=='NFL' else 'calendar_date'
        if model['sport']=='NFL':interval['method']='paired_source_week_block_bootstrap'
    report=dict(sport=model['sport'],candidates=allrows,by_season=per_season,
        aggregate=dict(cells=int(valid.sum()),context_cells=int((valid&(chosen>0)).sum()),baseline_brier=float(((base-y)**2)[valid].mean()) if valid.any() else None,
        strategy_brier=float(((p-y)**2)[valid].mean()) if valid.any() else None,brier_gain=float(dif[valid].mean()) if valid.any() else None,
        directional_accuracy=float(((p>=.5)==y)[valid].mean()) if valid.any() else None,
        baseline_directional_accuracy=float(((base>=.5)==y)[valid].mean()) if valid.any() else None,
        paired_time_block_interval=interval,
        counting_unit='Overlapping research threshold cells; not independent picks, sheet accuracy, betting returns, or verified future probabilities.'))
    return report,dict(ids=data['ids'],baseline=base.astype(np.float32),estimates=p.astype(np.float32),chosen_rank=chosen)
