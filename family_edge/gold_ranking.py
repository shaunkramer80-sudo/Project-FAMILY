"""Gold objective: top ten exact selections by supported win probability.

No moneyline-only filter, no odds/payout tie-break, no outcome input. Market
benchmarks and raw research estimates remain distinct from calibrated forecasts.
The average of selected probabilities estimates selection hit rate; dependence
is irrelevant to this expectation, but essential to a whole-ticket probability.
"""
from math import isfinite
from datetime import datetime, timedelta
from .availability_guard import assess_availability


def _p(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x) and 0 <= x <= 1


def _time(x):
    d=datetime.fromisoformat(x.replace('Z','+00:00'))
    if d.tzinfo is None:raise ValueError('Timezone required')
    return d


def identity(r):
    return tuple(r.get(k) for k in ('event_id','family','participant','stat','period','settlement','side','line'))


def rank_gold(rows, as_of, count=10, *, evidence_root=None):
    if isinstance(count,bool) or not isinstance(count,int) or not 1 <= count <= 10:
        raise ValueError('Gold capacity is 1 through 10')
    cutoff=_time(as_of); eligible=[];pending=[]; seen={}
    for original in rows:
        r=dict(original);reasons=[];f=r.get('forecast') or {};v=r.get('validation') or {}
        injury_check=assess_availability(r, as_of, evidence_root)
        r['injury_check']=injury_check
        reasons.extend(injury_check['reasons'])
        if r.get('book')!='Hard Rock Bet' or not r.get('quote_ref') or r.get('offered') is not True:
            reasons.append('EXACT_HARD_ROCK_OFFER_MISSING')
        if r.get('league')=='CFB' and r.get('family')=='player_prop':
            reasons.append('COLLEGE_PLAYER_PROPS_EXCLUDED')
        if not all(r.get(k) is not None for k in ('event_id','family','participant','stat','period','settlement','side')):
            reasons.append('CONTRACT_IDENTITY_INCOMPLETE')
        if r.get('family')!='moneyline' and r.get('line') is None:
            reasons.append('THRESHOLD_UNKNOWN')
        try:
            if not _time(r['quoted_at']) <= cutoff < _time(r['starts_at']) or cutoff-_time(r['quoted_at']) > timedelta(minutes=60):reasons.append('QUOTE_CHRONOLOGY_INVALID')
            if not _time(f['issued_at']) <= cutoff:reasons.append('FORECAST_NOT_AVAILABLE_AT_CUTOFF')
        except (ValueError,TypeError,KeyError,AttributeError):reasons.append('CHRONOLOGY_UNKNOWN')
        if not _p(f.get('probability')) or f.get('kind')!='calibrated_model':
            reasons.append('SUPPORTED_MODEL_PROBABILITY_MISSING')
        if identity(f)!=identity(r):reasons.append('FORECAST_CONTRACT_MISMATCH')
        if any(not r.get(k) or f.get(k)!=r.get(k) for k in ('league','season_type')):
            reasons.append('FORECAST_SCOPE_MISMATCH_OR_MISSING')
        # Validation must already exist when the forecast is issued. A later
        # retrospective report cannot certify an earlier selection.
        try:
            if not _time(v['evaluated_through']) <= _time(v['issued_at']) <= _time(f['issued_at']) <= cutoff:
                reasons.append('VALIDATION_NOT_AVAILABLE_AT_FORECAST')
        except (ValueError,TypeError,KeyError,AttributeError):
            reasons.append('VALIDATION_CHRONOLOGY_UNKNOWN')
        if (not v.get('report_ref') or v.get('out_of_sample') is not True
            or v.get('passed') is not True or not f.get('model_hash')
            or v.get('model_hash')!=f.get('model_hash')
            or v.get('season_type')!=r.get('season_type')
            or v.get('league')!=r.get('league') or v.get('family')!=r.get('family')):
            reasons.append('VALIDATION_SCOPE_MISMATCH_OR_MISSING')
        if reasons:
            pending.append({'selection':r,'reasons':reasons});continue
        key=identity(r)
        if key in seen:
            # Identical bets cannot count as separate Gold successes. A changed
            # model for the same cutoff must be reconciled, not max-picked.
            prev=seen[key]
            if prev['forecast']!=r['forecast']:raise ValueError('Conflicting forecasts for one contract')
            continue
        seen[key]=r;eligible.append(r)
    ranked=sorted(eligible,key=lambda r:(-r['forecast']['probability'],str(identity(r))))[:count]
    probs=[r['forecast']['probability'] for r in ranked]
    return dict(objective='TOP_TEN_SELECTION_HIT_RATE',target=.90,requested=count,
                ranked=ranked,pending=pending,coverage_complete=False,
                unique_event_count=len({r['event_id'] for r in ranked}),
                event_exposure={e:sum(r['event_id']==e for r in ranked) for e in sorted({r['event_id'] for r in ranked})},
                coverage_note='Caller must reconcile the complete available market universe.',
                expected_wins=sum(probs) if probs else None,
                expected_selection_hit_rate=sum(probs)/len(probs) if probs else None,
                target_supported_for_selected_rows=bool(probs) and sum(probs)/len(probs)>=.90,
                whole_ticket_probability=None,global_top_ten_certified=False,
                status='RANKING_ONLY_NOT_RELEASE')


def score_gold(rows):
    """One declared list; missing finals stay in denominator coverage, not losses."""
    if len({identity(r) for r in rows})!=len(rows):raise ValueError('Duplicate exact selections')
    allowed={'WIN','LOSS','VOID','PENDING','DISPUTED'}
    if any(r.get('result') not in allowed for r in rows):raise ValueError('Unknown result state')
    wins=sum(r['result']=='WIN' for r in rows);losses=sum(r['result']=='LOSS' for r in rows)
    return dict(listed=len(rows),wins=wins,losses=losses,voids=sum(r['result']=='VOID' for r in rows),
                pending=sum(r['result']=='PENDING' for r in rows),disputed=sum(r['result']=='DISPUTED' for r in rows),
                settled_accuracy=wins/(wins+losses) if wins+losses else None,
                scope='SELECTION_ACCURACY_NOT_TICKET_SUCCESS_OR_ROI')
