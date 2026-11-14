"""Outcome reveal and error attribution. Originals stay unchanged."""
from __future__ import annotations
from dataclasses import asdict
from .domain import FamilyError, Forecast, Policy, Snapshot, now, moment
from .statistics import binary_scores
from .storage import Repository

class OutcomeReader:
    def __init__(self, repository: Repository): self.repo=repository

    def reveal(self, event_id: str, as_of: str) -> dict | None:
        rows=self.repo.rows('outcomes','outcome',event_id,before=as_of)
        if not rows: return None
        scores={(r['home_score'],r['away_score']) for r in rows}
        if len(scores)!=1: raise FamilyError('Conflicting final outcome versions: quarantine required.')
        result=rows[0]
        if result['status']!='FINAL': raise FamilyError('Result is not final.')
        return result

def diagnose(snapshot: dict, baseline: dict, outcome: dict, policy: Policy) -> dict:
    actual=outcome['home_score']-outcome['away_score']
    residual=actual-baseline['home_margin']
    spread=snapshot['values'].get('home_spread')
    cover_margin=actual+spread if spread is not None else None
    predicted_favorite='home' if baseline['home_margin']>0 else 'away' if baseline['home_margin']<0 else 'none'
    favorite_actual=actual if predicted_favorite=='home' else -actual if predicted_favorite=='away' else None
    close_expected=abs(baseline['home_margin'])<=7
    major=abs(residual)>=policy.miss_points
    return {'actual_margin':actual,'expected_margin':baseline['home_margin'],'margin_residual':residual,
            'major_miss':major,'close_expected':close_expected,'predicted_favorite':predicted_favorite,
            'favorite_beaten_badly':bool(favorite_actual is not None and favorite_actual<=-policy.miss_points),
            'home_cover_result':None if cover_margin is None else 'PUSH' if cover_margin==0 else 'COVER' if cover_margin>0 else 'NO_COVER',
            'kind':'HOME_UNDERESTIMATED' if residual>=policy.miss_points else 'HOME_OVERESTIMATED' if residual<=-policy.miss_points else 'WITHIN_MISS_THRESHOLD',
            'attribution':'UNRESOLVED: inspect film, input omissions, execution, random swings, and model misspecification',
            'expected_close_but_not_close':close_expected and abs(actual)>=policy.miss_points}

def record_case(repo: Repository, run_id: str, sealed: dict, outcome: dict, policy: Policy) -> dict:
    snap=sealed['snapshot']; base=sealed['forecasts'][0]
    if moment(outcome['available_at'])<=moment(snap['cutoff']): raise FamilyError('Invalid outcome chronology.')
    metrics={}
    actual=outcome['home_score']-outcome['away_score']
    for forecast in sealed['forecasts']:
        score={'absolute_margin_error':abs(actual-forecast['home_margin']),
               'margin_residual':actual-forecast['home_margin']}
        if actual!=0: score.update(binary_scores(forecast['home_win_probability'],int(actual>0)))
        else: score['binary_exclusion']='actual tie not forced into a binary winner label'
        if forecast['expected_total'] is not None:
            score['absolute_total_error']=abs(outcome['home_score']+outcome['away_score']-forecast['expected_total'])
        metrics[forecast['engine']]=score
    case={'id':f'{run_id}:{snap["event"]["id"]}','run_id':run_id,'event':snap['event'],
          'snapshot_hash':sealed['snapshot_hash'],'schema_hash':snap['schema_hash'],
          'features':snap['values'],'feature_evidence':snap['evidence'],'cutoff':snap['cutoff'],
          'known_at':outcome['available_at'],'observed_at':now(),'mode':snap['mode'],
          'baseline_engine':base['engine'],'baseline':base,'forecasts':sealed['forecasts'],
          'outcome':outcome,'metrics':metrics,'diagnosis':diagnose(snap,base,outcome,policy)}
    # recorded operational time is retained, but a repeated id is returned rather than rewritten.
    old=repo.get('cases',case['id'])
    if old:
        if old['snapshot_hash']!=case['snapshot_hash'] or old['outcome']['source_hashes']!=outcome['source_hashes']:
            raise FamilyError('Already-scored case differs from its frozen source.')
        return old
    repo.append('cases','case',case['id'],case,case['known_at'],snap['event']['id'])
    repo.log('CASE_REVEALED',{'case_id':case['id'],'metrics':metrics,'diagnosis':case['diagnosis']},case['known_at'])
    return case
