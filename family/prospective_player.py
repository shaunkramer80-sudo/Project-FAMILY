"""Apply an already frozen player model; never fit or grant release approval."""
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import numpy as np

EXPECTED = {'NBA':'997b6be14b2cf047af080ccaa0661399285a3d51b34e1b8b50698bfa6facabc6',
            'NHL':'9327a456b32e4a91554bbc6ad601dfdf1ced176e4c6ca56e971ff9a0920c35a3'}

def probability(prior, target_date, model_path, sport):
    raw=Path(model_path).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=EXPECTED[sport]:
        raise ValueError('Frozen model bytes differ')
    m=json.loads(raw); cutoff=dt.date.fromisoformat(target_date)-dt.timedelta(days=2)
    if len({str(r['event_id']) for r in prior})!=len(prior):
        raise ValueError('Duplicate prior event')
    ordered=sorted(prior,key=lambda r:(r['date'],str(r['event_id'])))
    if len(ordered)>20 or len(ordered)<10:
        raise ValueError('Require 10 to 20 declared prior appearances')
    if any(dt.date.fromisoformat(r['date'])>cutoff for r in ordered):
        raise ValueError('Prior exceeds frozen completion buffer')
    s=np.asarray([r['stat'] for r in ordered],dtype=float)
    v=np.asarray([r['minutes'] for r in ordered],dtype=float)
    if not np.all(np.isfinite(s)) or not np.all(np.isfinite(v)) or np.any(s<0) or np.any(v<=0):
        raise ValueError('Invalid prior statistics')
    f=[float(s.mean()),float(s.std()),float(s[-5:].mean()),float(v.mean()),float(v[-5:].mean()),
       float(s.sum()/v.sum()),min(30,(dt.date.fromisoformat(target_date)-dt.date.fromisoformat(ordered[-1]['date'])).days),len(ordered)]
    z=(np.asarray(f)-np.asarray(m['scaler_mean']))/np.asarray(m['scaler_scale'])
    logit=float(z@np.asarray(m['logistic_coefficients'][0])+m['logistic_intercept'][0])
    p=1/(1+math.exp(-logit)) if logit>=0 else math.exp(logit)/(1+math.exp(logit))
    thresholds=[10,15,20] if sport=='NBA' else [1,2,3]
    tiers=[{'tier':name,'threshold':n,'observed_hits':int(sum(s>=n)),'sample':len(s),
            'beta1_1_rate':float((sum(s>=n)+1)/(len(s)+2))}
           for name,n in zip(['SILVER','GOLD','PLATINUM'],thresholds)]
    return {'features':f,'probability':p,'target':thresholds[-1],'tiers':tiers,
            'prior_mean':float(s.mean()),'model_sha256':EXPECTED[sport],
            'scope':'CONDITIONAL_ON_PLAYING_RESEARCH_ONLY','release':'HOLD'}
