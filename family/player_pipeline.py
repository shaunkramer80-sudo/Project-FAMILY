"""Retrospective player-stat experiment; never a release authorization.

Run python -m family.player_pipeline --database PATH --output DIRECTORY.
Requires numpy/scipy/scikit-learn. Source SQLite is opened read-only.
"""
from __future__ import annotations
import argparse, collections, datetime as dt, hashlib, json, math, sqlite3
from pathlib import Path
import numpy as np
from scipy.stats import poisson
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

MODELS = ('frequency', 'opportunity_poisson', 'logistic')

def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def load_rows(database):
    con = sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    nba_events = {r[0] for r in con.execute('SELECT DISTINCT event_id FROM boxscore_observations')}
    rows, excluded, seen = [], [], set()
    for raw in con.execute("SELECT * FROM game_observations WHERE league IN ('NBA','NHL')"):
        r = dict(raw)
        identity = (r['league'], r['player_id'], r['event_id'])
        if identity in seen:
            raise ValueError('Duplicate league/player/event identity: ' + repr(identity))
        seen.add(identity)
        reason = None
        try:
            s = json.loads(r['stats_json'])
            date = dt.date.fromisoformat(r['event_date'][:10])
            if r['league'] == 'NBA':
                if r['event_id'] not in nba_events:
                    reason = 'NBA_NOT_IN_REGULAR_GAME_CENSUS'
                stat, minutes = float(s['PTS']), float(s['MIN'])
                threshold = 20
            else:
                if str(r['event_id'])[4:6] != '02':
                    reason = 'NHL_NOT_REGULAR_GAME_TYPE02'
                if 'shots' not in s:
                    reason = 'NHL_NOT_SKATER_SHOTS_SCHEMA'
                    raise KeyError('shots')
                stat = float(s['shots'])
                mm, ss = s['toi'].split(':')
                minutes = float(mm) + float(ss) / 60
                threshold = 3
            if not math.isfinite(stat) or stat < 0 or not stat.is_integer():
                reason = 'INVALID_STAT'
            if not math.isfinite(minutes) or minutes <= 0:
                reason = 'NONPOSITIVE_OR_INVALID_MINUTES'
            if not r['historical_team']:
                reason = 'MISSING_HISTORICAL_TEAM'
        except (KeyError, ValueError, TypeError):
            reason = reason or 'MISSING_OR_INVALID_CRITICAL_FIELD'
        if reason:
            excluded.append({'league':r['league'], 'player_id':r['player_id'], 'event_id':r['event_id'], 'reason':reason})
            continue
        rows.append({'league':r['league'], 'player_id':r['player_id'], 'event_id':r['event_id'],
                     'team':r['historical_team'], 'opponent':r['opponent'], 'date':date.isoformat(),
                     'stat':stat, 'minutes':minutes, 'threshold':threshold, 'source_capture':r['capture_key']})
    con.close()
    return sorted(rows, key=lambda r:(r['date'],r['league'],r['player_id'],r['event_id'])), excluded

def split_dates(rows):
    dates = sorted({r['date'] for r in rows})
    a, b = int(len(dates)*.6), int(len(dates)*.8)
    if a < 1 or b <= a or b >= len(dates):
        raise ValueError('Insufficient dates for chronological split')
    return {d: ('train' if i<a else 'validation' if i<b else 'test') for i,d in enumerate(dates)}

def make_features(rows):
    histories = collections.defaultdict(list)
    output, rejected = [], []
    for r in sorted(rows,key=lambda x:(x['date'],x['league'],x['player_id'],x['event_id'])):
        key = (r['league'],r['player_id'],r['team'])
        cutoff = dt.date.fromisoformat(r['date']) - dt.timedelta(days=2)
        prior = [p for p in histories[key] if dt.date.fromisoformat(p['date']) <= cutoff][-20:]
        if len(prior) >= 10:
            stats = np.array([p['stat'] for p in prior]); minutes=np.array([p['minutes'] for p in prior])
            rate = float(stats.sum()/minutes.sum())
            recent_minutes = float(minutes[-5:].mean())
            features = [float(stats.mean()),float(stats.std()),float(stats[-5:].mean()),
                        float(minutes.mean()),recent_minutes,rate,
                        min(30,(dt.date.fromisoformat(r['date'])-dt.date.fromisoformat(prior[-1]['date'])).days),len(prior)]
            output.append(dict(r, features=features, prior_last_date=prior[-1]['date'],
                               prior_refs=[{'event_id':p['event_id'],'date':p['date'],'source_capture':p['source_capture']} for p in prior],
                               frequency=(sum(p['stat']>=r['threshold'] for p in prior)+1)/(len(prior)+2),
                               opportunity_poisson=float(poisson.sf(r['threshold']-1,recent_minutes*rate)),
                               outcome=int(r['stat']>=r['threshold'])))
        else:
            rejected.append({'league':r['league'],'player_id':r['player_id'],'event_id':r['event_id'],
                             'date':r['date'],'reason':'FEWER_THAN_10_BUFFERED_SAME_TEAM_PRIORS','prior_n':len(prior)})
        histories[key].append(r)
    return output,rejected

def metrics(y,p):
    y,p=np.asarray(y),np.asarray(p,dtype=float)
    if not len(y): return {'n':0}
    bins=[]
    for i in range(10):
        mask=(p>=i/10)&((p<(i+1)/10) if i<9 else (p<=1))
        if mask.any(): bins.append({'lower':i/10,'upper':(i+1)/10,'n':int(mask.sum()),'mean_probability':float(p[mask].mean()),'observed_rate':float(y[mask].mean())})
    confident=np.maximum(p,1-p)>=.9
    q=np.clip(p,1e-15,1-1e-15)
    return {'n':len(y),'brier':float(np.mean((p-y)**2)),
            'logloss':float(np.mean(-y*np.log(q)-(1-y)*np.log(1-q))),
            'accuracy':float(np.mean((p>=.5)==y)), 'observed_positive_rate':float(y.mean()),
            'calibration_bins':bins,'ece':sum(b['n']*abs(b['mean_probability']-b['observed_rate']) for b in bins)/len(y),
            'confidence90_n':int(confident.sum()),'confidence90_coverage':float(confident.mean()),
            'confidence90_accuracy':float(np.mean((p[confident]>=.5)==y[confident])) if confident.any() else None}

def dump(path,value):
    Path(path).write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n')

def run(database,output):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    prereg=output/'PLAYER_PIPELINE_PREREGISTRATION.json'
    if not prereg.exists(): raise ValueError('Freeze PLAYER_PIPELINE_PREREGISTRATION.json before execution')
    original_hash=sha256(database)
    rows,excluded=load_rows(database)
    features,rejected=make_features(rows)
    all_results={'scope':'RETROSPECTIVE_CHRONOLOGICAL_RECONSTRUCTION_ONLY','release':'HOLD',
                 'source_sha256':original_hash,'preregistration_sha256':sha256(prereg),'sports':{},
                 'limitations':['All captures retrospective; no authenticated historical feature publication clock.',
                               'Coverage is conditional on captured played appearances, not scheduled players/DNPs.',
                               'Two-day buffer ensures date separation, not independently verified publication availability.',
                               'Rolling prior observed outcomes allowed; logistic parameters trained once on train partition only.',
                               'No independent people, current injury/news, opponent-strength features, sportsbook odds, or prospective forecast.']}
    cases=[]
    for sport in ('NBA','NHL'):
        source=[r for r in rows if r['league']==sport]
        dates=split_dates(source)
        f=[dict(r,split=dates[r['date']]) for r in features if r['league']==sport]
        train=[r for r in f if r['split']=='train']
        model=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),LogisticRegression(C=1,max_iter=2000,random_state=72))
        model.fit([r['features'] for r in train],[r['outcome'] for r in train])
        probabilities=model.predict_proba([r['features'] for r in f])[:,1]
        for r,p in zip(f,probabilities): r['logistic']=float(p)
        valid=[r for r in f if r['split']=='validation']
        validation={name:metrics([r['outcome'] for r in valid],[r[name] for r in valid]) for name in MODELS}
        winner=min(MODELS,key=lambda name:validation[name]['brier'])
        freeze={'sport':sport,'selected_model':winner,'selection_rule':'minimum validation Brier, fixed MODELS order tie break',
                'frozen_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
                'validation':validation,'source_sha256':original_hash,'preregistration_sha256':sha256(prereg),
                'train_date_max':max(d for d,s in dates.items() if s=='train'),
                'validation_date_max':max(d for d,s in dates.items() if s=='validation'),
                'logistic_coefficients':model[-1].coef_.tolist(),'logistic_intercept':model[-1].intercept_.tolist(),
                'scaler_mean':model[-2].mean_.tolist(),'scaler_scale':model[-2].scale_.tolist(),
                'imputer_statistics':model[0].statistics_.tolist()}
        dump(output/(sport+'_MODEL_FREEZE.json'),freeze)
        result={'selected_model':winner,'threshold':20 if sport=='NBA' else 3,'source_eligible_appearances':len(source),
                'modeled_appearances':len(f),'overall_coverage':len(f)/len(source), 'splits':{}}
        for split in ('train','validation','test'):
            part=[r for r in f if r['split']==split]
            denominator=sum(dates[r['date']]==split for r in source)
            result['splits'][split]={'source_eligible_appearances':denominator,'modeled_appearances':len(part),
                                    'coverage':len(part)/denominator,'date_min':min(d for d,s in dates.items() if s==split),
                                    'date_max':max(d for d,s in dates.items() if s==split),
                                    'models':{name:metrics([r['outcome'] for r in part],[r[name] for r in part]) for name in MODELS}}
        all_results['sports'][sport]=result
        for r in f:
            cases.append(dict(r,selected_model=winner,predicted_side=int(r[winner]>=.5),
                              model_misses={name:int((r[name]>=.5)!=r['outcome']) for name in MODELS},
                              selected_miss=int((r[winner]>=.5)!=r['outcome'])))
    for filename,items in [('PLAYER_CASES.jsonl',cases),('SOURCE_EXCLUSIONS.jsonl',excluded),('HISTORY_ABSTENTIONS.jsonl',rejected)]:
        with (output/filename).open('w') as handle:
            for item in items: handle.write(json.dumps(item,sort_keys=True,allow_nan=False)+'\n')
    all_results['excluded_by_reason']=dict(collections.Counter(r['reason'] for r in excluded))
    all_results['abstentions']=len(rejected)
    all_results['source_unchanged']=original_hash==sha256(database)
    dump(output/'PLAYER_PIPELINE_RESULTS.json',all_results)
    return all_results

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args(); result=run(args.database,args.output)
    print(json.dumps({sport:{'winner':v['selected_model'],'test':v['splits']['test']['models'][v['selected_model']]} for sport,v in result['sports'].items()},indent=2))

if __name__=='__main__': main()
