"""Posthoc descriptive date-cluster uncertainty; no candidate selection."""
import collections, json
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parent
by=collections.defaultdict(lambda:collections.defaultdict(list))
for line in (root/'PLAYER_CASES.jsonl').open():
    r=json.loads(line)
    if r['split']=='test': by[r['league']][r['date']].append(r)
out={'scope':'POSTHOC_DESCRIPTIVE_UNCERTAINTY_ONLY; not candidate selection or recalibration',
     'method':'2000 resamples of UTC date blocks with replacement; counts weighted by appearances, same day all player rows retained together',
     'draws':2000,'seed':72,
     'limitations':['Conditional on captured source games/players; not source authenticity or prospective validity.',
                    'Date clustering does not establish independence across teams, players, seasons or all dates.']}
for league,dates in by.items():
    arr=[]
    for d,rows in sorted(dates.items()):
        ps=[r[r['selected_model']] for r in rows];ys=[r['outcome'] for r in rows]
        arr.append([len(rows),sum((p-y)**2 for p,y in zip(ps,ys)),sum((p>=.5)==y for p,y in zip(ps,ys))])
    arr=np.asarray(arr);rng=np.random.default_rng(72)
    sample=arr[rng.integers(0,len(arr),size=(2000,len(arr)))].sum(axis=1)
    out[league]={'date_blocks':len(arr),
                 'brier_percentile95':np.quantile(sample[:,1]/sample[:,0],[.025,.975]).tolist(),
                 'accuracy_percentile95':np.quantile(sample[:,2]/sample[:,0],[.025,.975]).tolist()}
(root/'PLAYER_UNCERTAINTY_POSTHOC.json').write_text(json.dumps(out,indent=2)+'\n')
