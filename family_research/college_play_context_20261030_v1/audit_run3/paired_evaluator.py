"""Paired scoring. Timestamp validation is separate from retrospective histories."""
import collections
import datetime as dt
import math
import statistics
from college_history import timestamp


def numeric(v):
    if v is None: return None
    if isinstance(v, bool) or not isinstance(v, (int,float)) or not math.isfinite(v):
        raise ValueError('finite number required')
    return float(v)


def aggregate(cases):
    return {'count':len(cases),
            'model_mae':statistics.mean(c['model_error'] for c in cases) if cases else None,
            'baseline_mae':statistics.mean(c['baseline_error'] for c in cases) if cases else None,
            'wins':sum(c['difference']<0 for c in cases),
            'ties':sum(c['difference']==0 for c in cases),
            'losses':sum(c['difference']>0 for c in cases)}


def score(rows, mode='prospective'):
    if mode not in ('prospective','retrospective'): raise ValueError('unknown mode')
    seen, cases, excluded = set(), [], []
    for r in rows:
        identity=r.get('case_id')
        if not isinstance(identity,str) or not identity or identity in seen:
            raise ValueError('missing/duplicate identity')
        seen.add(identity)
        start=timestamp(r['event_start'])
        if mode=='prospective':
            created=timestamp(r['forecast_created_at'])
            known=timestamp(r['actual_known_at'])
            reason='late_forecast' if created>=start else ('premature_outcome' if known<start else None)
        else:
            latest=timestamp(r['history_latest_event'])
            reason='history_not_strictly_earlier' if latest>=start else None
        values=[numeric(r.get(k)) for k in ('predicted_yards','baseline_yards','actual_yards')]
        if reason is None and any(v is None for v in values): reason='missing_paired_value'
        if reason:
            excluded.append({'case_id':identity,'reason':reason}); continue
        pred,base,actual=values
        a,b=abs(pred-actual),abs(base-actual)
        cases.append({**r,'model_error':a,'baseline_error':b,'difference':a-b})
    cases.sort(key=lambda r:(timestamp(r['event_start']),r['case_id']))
    return {'mode':mode,'input_count':len(rows),'excluded':excluded,
            'summary':aggregate(cases),'cases':cases}


def chronological_split(rows, cutoff):
    cut=dt.date.fromisoformat(cutoff)
    earlier,later=[],[]
    for r in rows:
        (earlier if timestamp(r['event_start']).date()<cut else later).append(r)
    key=lambda r:(timestamp(r['event_start']),r['case_id'])
    return sorted(earlier,key=key),sorted(later,key=key)


def probability_metrics(rows):
    bins=[{'n':0,'probabilities':[],'outcomes':[]} for _ in range(10)]
    errors=[]
    for r in rows:
        p=numeric(r['probability']); y=r['binary_actual']
        if p is None or not 0<=p<=1 or type(y) is not int or y not in (0,1):
            raise ValueError('invalid probability/outcome')
        b=bins[min(9,int(p*10))]; b['n']+=1; b['probabilities'].append(p);b['outcomes'].append(y)
        errors.append((p-y)**2)
    return {'n':len(errors),'brier':statistics.mean(errors) if errors else None,
            'bins':[{'lower':i/10,'upper':(i+1)/10,'n':b['n'],
                     'mean_probability':statistics.mean(b['probabilities']) if b['n'] else None,
                     'observed_rate':statistics.mean(b['outcomes']) if b['n'] else None}
                    for i,b in enumerate(bins)],
            'warning':'Descriptive bins; no calibration claim.'}
