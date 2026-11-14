"""Evidence eligibility, separate from research ranking and human release.

This module does not establish calibration, confer approval, or authenticate a
book. Missing evidence fails closed. It never turns a raw model grade into a
betting grade. Every season type requires validation matched to that season scope. Do not modify sealed historical forecasts to satisfy this API.
"""
from datetime import datetime, timedelta, timezone
from math import isfinite
from .availability_guard import assess_availability

POLICY_VERSION = 'FAMILY_RELEASE_REPAIR_20261017_V1'
IDENTITY = ('event_id', 'league', 'family', 'stat', 'side', 'line')


def probability(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) and 0 <= value <= 1


def timestamp(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Timezone required')
    return result


def assess(row, as_of, *, evidence_root=None):
    reasons = []
    now = timestamp(as_of)
    injury_check = assess_availability(row, as_of, evidence_root)
    reasons.extend(injury_check['reasons'])
    if row.get('season_type') not in ('regular-season', 'preseason', 'postseason'):
        reasons.append('SEASON_SCOPE_UNSUPPORTED_OR_UNKNOWN')
    if row.get('book') != 'Hard Rock Bet':
        reasons.append('HARD_ROCK_CONTRACT_NOT_VERIFIED')
    if row.get('executable_quote_verified') is not True or not row.get('quote_evidence_ref'):
        reasons.append('EXECUTABLE_QUOTE_EVIDENCE_MISSING')
    if row.get('settlement_verified') is not True or not row.get('settlement_evidence_ref'):
        reasons.append('SETTLEMENT_UNVERIFIED')
    try:
        start, observed = timestamp(row['starts_at']), timestamp(row['observed_at'])
        if not observed <= now < start or now - observed > timedelta(minutes=60):
            reasons.append('QUOTE_STALE_FUTURE_OR_EVENT_STARTED')
    except (KeyError, TypeError, ValueError, AttributeError):
        reasons.append('QUOTE_CHRONOLOGY_UNKNOWN')
    for field in ('price', 'opposing_price'):
        value = row.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or abs(value) < 100:
            reasons.append('INVALID_' + field.upper())
    forecast = row.get('validated_forecast') or {}
    if any(key not in row or key not in forecast or row[key] != forecast[key] for key in IDENTITY):
        reasons.append('FORECAST_CONTRACT_UNBOUND')
    if not probability(forecast.get('probability')):
        reasons.append('VALIDATED_PROBABILITY_MISSING')
    if not forecast.get('model_sha256') or not forecast.get('seal'):
        reasons.append('MODEL_PROVENANCE_MISSING')
    try:
        if not timestamp(forecast['issued_at']) <= now < timestamp(row['starts_at']):
            reasons.append('FORECAST_CHRONOLOGY_INVALID')
    except (KeyError, TypeError, ValueError, AttributeError):
        reasons.append('FORECAST_CHRONOLOGY_UNKNOWN')
    evidence = row.get('validation_evidence') or {}
    if (evidence.get('passed') is not True or not evidence.get('report_ref')
        or evidence.get('model_sha256') != forecast.get('model_sha256')
        or evidence.get('league') != row.get('league')
        or evidence.get('family') != row.get('family')
        or evidence.get('season_type') != row.get('season_type')
        or evidence.get('out_of_sample') is not True
        or evidence.get('complete_cohort') is not True):
        reasons.append('MATCHED_OUT_OF_SAMPLE_VALIDATION_MISSING')
    if row.get('context_verified') is not True or not row.get('context_evidence_ref'):
        reasons.append('ROLE_ROTATION_OR_GOALIE_CONTEXT_UNVERIFIED')
    if row.get('workload_conflict') is not False:
        reasons.append('WORKLOAD_CONFLICT_OR_UNKNOWN')
    if row.get('family') == 'player_prop' and row.get('league') == 'CFB':
        reasons.append('COLLEGE_PLAYER_PROPS_EXCLUDED')
    return {'policy_version': POLICY_VERSION,
            'status': 'HOLD' if reasons else 'REVIEW_READY_NOT_RELEASED',
            'reasons': reasons, 'injury_check': injury_check, 'grade': None, 'actionable': False,
            'automatic_release': False}


def ticket_check(legs, joint, target=.90, *, as_of=None, evidence_root=None):
    """Reject multiplied marginals and unsupported joint-confidence claims."""
    if not probability(target):
        raise ValueError('Invalid target')
    reasons = []
    cutoff = as_of or datetime.now(timezone.utc).isoformat()
    if any(assess_availability(x.get('contract', x), cutoff, evidence_root)['status'] != 'PASS_AVAILABILITY_ONLY' for x in legs):
        reasons.append('LEG_AVAILABILITY_NOT_CURRENT')
    ids = [x.get('selection_id') for x in legs]
    if not ids or any(not x for x in ids) or len(set(ids)) != len(ids):
        reasons.append('MISSING_OR_DUPLICATED_LEGS')
    if any(x.get('assessment', {}).get('status') != 'REVIEW_READY_NOT_RELEASED' for x in legs):
        reasons.append('LEG_EVIDENCE_NOT_READY')
    joint = joint or {}
    if (set(joint.get('selection_ids', [])) != set(ids)
        or len(joint.get('selection_ids', [])) != len(ids)
        or joint.get('dependence_validated') is not True
        or joint.get('out_of_sample') is not True
        or not joint.get('report_ref')
        or not joint.get('forecast_seal')):
        reasons.append('VALIDATED_JOINT_FORECAST_MISSING')
    p = joint.get('probability')
    marginal = [x.get('validated_probability') for x in legs]
    if not probability(p) or any(not probability(x) for x in marginal):
        reasons.append('PROBABILITY_MISSING_OR_INVALID')
    else:
        # Frechet bounds apply to any dependence; a ticket cannot exceed its weakest leg.
        if p > min(marginal) + 1e-12 or p < max(0, sum(marginal) - len(marginal) + 1) - 1e-12:
            reasons.append('JOINT_PROBABILITY_IMPOSSIBLE')
        if p < target:
            reasons.append('BELOW_WHOLE_TICKET_TARGET')
    return {'status': 'HOLD' if reasons else 'REVIEW_READY_NOT_RELEASED',
            'reasons': reasons, 'target': target, 'actionable': False}


def build_release_view(sheet, as_of, *, evidence_root=None):
    """Zero occupied slots is valid. Never read rankings as approved picks."""
    rows = []
    for q in sheet.get('quotes', []):
        rows.append({'contract': {k: q.get(k) for k in IDENTITY},
                     'assessment': assess(q, as_of, evidence_root=evidence_root)})
    return {'policy_version': POLICY_VERSION, 'source_version': sheet.get('version'),
            'as_of': as_of, 'status': 'HOLD', 'actionable': False,
            'locks': [], 'gems': [], 'diamond': None, 'player_props': [],
            'ticket_recommendations': [], 'assessments': rows,
            'review_ready_count': sum(x['assessment']['status'] == 'REVIEW_READY_NOT_RELEASED' for x in rows),
            'note': 'Research remains archived. No slot quota and no automatic promotion.'}
