"""RED TEAM executable objections. These are programmatic roles, not human approval."""
from __future__ import annotations
from .domain import moment

def challenge(snapshot: dict, signals: list[dict]) -> list[dict]:
    objections=[]
    for s in signals:
        pid=s['pattern_id']
        def add(code,message,severity='BLOCK'):
            objections.append({'pattern_id':pid,'code':code,'severity':severity,'message':message})
        if snapshot['event']['id'] in s['training_ids']:
            add('SELF_REFERENCE','Pattern discovery already used this game.')
        if moment(s['usable_after'])>=moment(snapshot['cutoff']):
            add('FUTURE_LESSON','The pattern did not exist at this replay cutoff.')
        if not s['forward_eligible']:
            add('UNCONFIRMED','Discovery alone cannot adjust the forecast; later comparison is insufficient.')
        if not s.get('counterexample_ids'):
            add('NO_COUNTEREXAMPLES','Perfect discovery sample may reflect selection or small-sample bias.','WARN')
        if s.get('q_exploratory',1)>.1:
            add('WEAK_ASSOCIATION','Broad discovery association did not survive the declared exploratory FDR screen.','WARN')
        if not s.get('all_prospective'):
            add('RETROSPECTIVE_CUSTODY','Replay timing is not proof of witnessed pregame prediction.','WARN')
        add('NOT_CAUSAL','A correlated signature is not an explanation by itself.','WARN')
        add('MULTIPLE_SCREENING','Forward selection across many patterns still requires a separately frozen confirmation cohort.','WARN')
    if snapshot.get('missing'):
        objections.append({'pattern_id':None,'code':'MISSING_FEATURES','severity':'WARN',
                           'message':'Missing features remain missing: '+', '.join(snapshot['missing'])})
    return objections
