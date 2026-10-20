"""Bounded cash-out decision support; no execution or automatic financial actions.
Inputs are explicit attestations. Local hashes prove byte consistency, not truth.
"""
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import json
import hashlib
from .availability_guard import digest, _bytes
from .exact_market_replay import write_once, read_seal


def _schema(value, fields, name):
    if type(value) is not dict or set(value) != set(fields):
        raise ValueError(name + ': exact schema required')


def _money(value, name, unknown=False):
    if unknown and value is None:
        return
    if type(value) is not int or value < 0:
        raise ValueError(name + ': nonnegative integer cents required')


def _text(value, name):
    if type(value) is not str or not value.strip():
        raise ValueError(name + ': nonempty text required')


def _clock(value):
    if type(value) is not str:
        raise ValueError('Offset timestamp required')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError('Offset timestamp required')
    return parsed


def _ref(ref, root, at, assertion_type, ticket, assertion):
    _schema(ref, ['source_id', 'published_at', 'retrieved_at', 'raw_path', 'raw_sha256'], 'source')
    _text(ref['source_id'], 'source id')
    if not _clock(ref['published_at']) <= _clock(ref['retrieved_at']) <= at:
        raise ValueError('Source chronology invalid')
    if root is None:
        raise ValueError('Evidence root required')
    raw = _bytes(root, ref['raw_path'], ref['raw_sha256'])
    try:
        bound = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError('Semantic JSON evidence required') from exc
    expected = {'kind': 'LOCAL_ASSERTION_V1', 'assertion_type': assertion_type,
                'ticket_id': ticket['id'], 'ticket_hash': digest(ticket),
                'assertion': {k:v for k,v in assertion.items() if k != 'source'}}
    if type(bound) is not dict or digest(bound) != digest(expected):
        raise ValueError('Evidence assertion does not bind exact ticket and declared fields')


def assess(packet, evidence_root=None):
    """Assess a single entire ticket. Missing inputs HOLD; costs are already sunk.

    No assertion of independence, remaining chance or best action is inferred
    from game scores, marginal estimates or the amount originally staked.
    """
    _schema(packet, ['mode', 'assessed_at', 'max_quote_age_seconds', 'ticket', 'quote',
                     'terms', 'conditional_probability', 'cash', 'receipt'], 'packet')
    if packet['mode'] not in {'ACTUAL_RESEARCH', 'SYNTHETIC_CONTRACT'}:
        raise ValueError('Explicit mode required')
    now = _clock(packet['assessed_at'])
    age_limit = packet['max_quote_age_seconds']
    if type(age_limit) is not int or not 1 <= age_limit <= 300:
        raise ValueError('Quote freshness must be 1 through 300 seconds')
    t = packet['ticket']
    _schema(t, ['id', 'stake_cents', 'displayed_gross_cents', 'source_status', 'state',
                'remaining_leg_ids', 'shared_leg_ids', 'correlation_groups'], 'ticket')
    _text(t['id'], 'ticket id')
    _money(t['stake_cents'], 'stake')
    _money(t['displayed_gross_cents'], 'displayed gross', True)
    if t['source_status'] not in {'RETAINED_TRANSCRIPTION', 'VERIFIED_CURRENT', 'CONFLICTING'}:
        raise ValueError('Explicit ticket source status required')
    if t['state'] not in {'OPEN', 'SETTLED_WIN', 'SETTLED_LOSS', 'VOID', 'UNKNOWN'}:
        raise ValueError('Explicit ticket state required')
    for key in ['remaining_leg_ids', 'shared_leg_ids']:
        vals = t[key]
        if type(vals) is not list or any(type(v) is not str or not v.strip() for v in vals) or len(set(vals)) != len(vals):
            raise ValueError('Unique nonempty leg identifiers required')
    if not set(t['shared_leg_ids']) <= set(t['remaining_leg_ids']):
        raise ValueError('Shared remaining legs must belong to this ticket')
    if type(t['correlation_groups']) is not list:
        raise ValueError('Correlation groups required')
    for group in t['correlation_groups']:
        if type(group) is not list or len(group) < 2 or len(set(group)) != len(group) or not set(group) <= set(t['remaining_leg_ids']):
            raise ValueError('Correlation groups must contain distinct remaining legs')
    if t['state'] == 'OPEN' and not t['remaining_leg_ids']:
        raise ValueError('An open remaining ticket requires at least one leg')
    q = packet['quote']
    _schema(q, ['status', 'amount_cents', 'fee_cents', 'quoted_at', 'expires_at', 'ticket_hash', 'source'], 'quote')
    if q['status'] not in {'UNKNOWN', 'NO_OFFER', 'AVAILABLE', 'SUSPENDED', 'REJECTED'}:
        raise ValueError('Explicit quote status required')
    _money(q['amount_cents'], 'quote amount', True)
    _money(q['fee_cents'], 'quote fee', True)
    if q['amount_cents'] is not None and q['fee_cents'] is not None and q['fee_cents'] > q['amount_cents']:
        raise ValueError('Quote fee exceeds quote')
    for k in ['quoted_at', 'expires_at']:
        if q[k] is not None:
            _clock(q[k])
    terms = packet['terms']
    _schema(terms, ['status', 'gross_win_cents', 'gross_loss_cents', 'settlement_fee_cents', 'ticket_hash', 'source'], 'terms')
    if terms['status'] not in {'UNKNOWN', 'UNVERIFIED', 'VERIFIED_BINARY'}:
        raise ValueError('Explicit terms status required')
    for k in ['gross_win_cents', 'gross_loss_cents', 'settlement_fee_cents']:
        _money(terms[k], k, True)
    p = packet['conditional_probability']
    if p is not None:
        _schema(p, ['lower', 'upper', 'scope', 'remaining_leg_ids', 'model_id', 'calibration_id',
                    'issued_at', 'expires_at', 'source'], 'probability')
        for k in ['lower', 'upper']:
            if type(p[k]) not in {int, float} or not 0 <= p[k] <= 1:
                raise ValueError('Finite probability bounds in [0,1] required')
        if p['lower'] > p['upper']:
            raise ValueError('Probability bounds reversed')
        for k in ['model_id', 'calibration_id']:
            _text(p[k], k)
        _clock(p['issued_at']); _clock(p['expires_at'])
    cash = packet['cash']
    _schema(cash, ['outside_accessible_cents', 'essential_shortfall_cents', 'can_lose_offer', 'verified_at'], 'cash')
    _money(cash['outside_accessible_cents'], 'outside accessible', True)
    _money(cash['essential_shortfall_cents'], 'essential shortfall', True)
    if cash['can_lose_offer'] is not None and type(cash['can_lose_offer']) is not bool:
        raise ValueError('Can lose offer must be true, false or unknown')
    if cash['verified_at'] is not None:
        _clock(cash['verified_at'])
    receipt = packet['receipt']
    _schema(receipt, ['status', 'received_cents', 'received_at', 'source'], 'receipt')
    if receipt['status'] not in {'NONE', 'PENDING', 'RECEIVED_OUTSIDE'}:
        raise ValueError('Explicit receipt status required')
    _money(receipt['received_cents'], 'received amount', True)
    if receipt['received_at'] is not None:
        _clock(receipt['received_at'])
    if receipt['status'] != 'RECEIVED_OUTSIDE' and any(receipt[k] is not None for k in ['received_cents', 'received_at', 'source']):
        raise ValueError('Pending or absent receipt cannot declare received cash')
    reasons = []
    if packet['mode'] == 'ACTUAL_RESEARCH':
        reasons.append('INDEPENDENT_LIVE_CALIBRATION_NOT_ESTABLISHED')
    warnings = ['NO_AUTOMATIC_ACTION', 'OFFERS_CAN_DISAPPEAR', 'LOCAL_EVIDENCE_IS_NOT_EXTERNAL_AUTHENTICATION',
                'ORIGINAL_STAKE_IS_SUNK_DO_NOT_SUBTRACT_IT_TWICE', 'DISPLAYED_PAYOUT_IS_NOT_RECEIVED_CASH']
    if t['shared_leg_ids']:
        warnings.append('TWO_TICKETS_SHARE_FAILURE_RISK_DO_NOT_TREAT_AS_DIVERSIFIED')
    if t['correlation_groups']:
        warnings.append('DEPENDENT_LEGS_NO_MULTIPLICATION_OF_MARGINALS')
    th = digest(t)
    for assertion_type, value in [('quote',q),('terms',terms),('probability',p),('receipt',receipt)]:
        if value is not None and value.get('source') is not None:
            _ref(value['source'], evidence_root, now, assertion_type, t, value)
    if t['source_status'] != 'VERIFIED_CURRENT':
        reasons.append('TICKET_CONFLICT' if t['source_status'] == 'CONFLICTING' else 'CURRENT_TICKET_NOT_VERIFIED')
    if t['state'] != 'OPEN':
        reasons.append('TICKET_NOT_CONFIRMED_OPEN')
    net_offer = None
    quote_usable = False
    if q['status'] != 'AVAILABLE':
        reasons.append('QUOTE_' + q['status'])
    else:
        if any(q[k] is None for k in ['amount_cents', 'fee_cents', 'quoted_at', 'expires_at', 'source']):
            reasons.append('QUOTE_INPUTS_MISSING')
        else:
            _ref(q['source'], evidence_root, now, 'quote', t, q)
            qt = _clock(q['quoted_at']); exp = _clock(q['expires_at'])
            if not qt <= now < exp or (now - qt).total_seconds() > age_limit:
                reasons.append('QUOTE_STALE_FUTURE_OR_EXPIRED')
            if not qt <= _clock(q['source']['retrieved_at']):
                reasons.append('QUOTE_AFTER_CAPTURE')
            if q['ticket_hash'] != th:
                reasons.append('QUOTE_TICKET_CONFLICT')
            net_offer = q['amount_cents'] - q['fee_cents']
            quote_usable = not any(x in reasons for x in ['QUOTE_STALE_FUTURE_OR_EXPIRED','QUOTE_AFTER_CAPTURE','QUOTE_TICKET_CONFLICT','TICKET_CONFLICT','CURRENT_TICKET_NOT_VERIFIED','TICKET_NOT_CONFIRMED_OPEN'])
    binary = False
    if terms['status'] == 'VERIFIED_BINARY' and all(terms[k] is not None for k in ['gross_win_cents', 'gross_loss_cents', 'settlement_fee_cents', 'source']):
        _ref(terms['source'], evidence_root, now, 'terms', t, terms)
        if terms['ticket_hash'] != th:
            reasons.append('TERMS_TICKET_CONFLICT')
        elif terms['gross_loss_cents'] != 0 or terms['gross_win_cents'] <= terms['settlement_fee_cents']:
            reasons.append('NON_BINARY_OR_NONPOSITIVE_NET_TERMS')
        elif t['displayed_gross_cents'] != terms['gross_win_cents']:
            reasons.append('DISPLAYED_AND_VERIFIED_PAYOUT_CONFLICT')
        else:
            binary = True
    else:
        reasons.append('BINARY_SETTLEMENT_TERMS_UNKNOWN')
    valid_p = False
    if p is None:
        reasons.append('CONDITIONAL_JOINT_PROBABILITY_UNKNOWN')
    else:
        if p['scope'] != 'CALIBRATED_LIVE_ENTIRE_REMAINING_TICKET' or type(p['remaining_leg_ids']) is not list or sorted(p['remaining_leg_ids']) != sorted(t['remaining_leg_ids']):
            reasons.append('PROBABILITY_SCOPE_OR_COVERAGE_INVALID')
        elif not _clock(p['issued_at']) <= now < _clock(p['expires_at']):
            reasons.append('PROBABILITY_STALE_FUTURE_OR_EXPIRED')
        elif p['source'] is None:
            reasons.append('PROBABILITY_EVIDENCE_MISSING')
        else:
            _ref(p['source'], evidence_root, now, 'probability', t, p)
            if _clock(p['source']['retrieved_at']) > _clock(p['issued_at']):
                reasons.append('PROBABILITY_INPUT_AFTER_ISSUE')
            else:
                valid_p = True
    received = None
    if receipt['status'] == 'RECEIVED_OUTSIDE':
        if receipt['received_cents'] is None or receipt['received_at'] is None or receipt['source'] is None:
            reasons.append('RECEIPT_EVIDENCE_MISSING')
        else:
            _ref(receipt['source'], evidence_root, now, 'receipt', t, receipt)
            if _clock(receipt['received_at']) > now:
                raise ValueError('Future cash receipt')
            received = receipt['received_cents']
    if cash['outside_accessible_cents'] is None or cash['essential_shortfall_cents'] is None or cash['can_lose_offer'] is None or cash['verified_at'] is None:
        reasons.append('LIQUIDITY_OR_LOSS_TOLERANCE_UNKNOWN')
    elif not 0 <= (now - _clock(cash['verified_at'])).total_seconds() <= 300:
        reasons.append('CASH_FACTS_STALE_OR_FUTURE')
    threshold = None
    indicative = None
    interval = None
    comparison = 'UNKNOWN'
    if net_offer is not None and binary and quote_usable:
        win_net = terms['gross_win_cents'] - terms['settlement_fee_cents']
        threshold = str(Decimal(net_offer) / Decimal(win_net))
        if valid_p:
            interval = [str(Decimal(str(p[k])) * Decimal(win_net)) for k in ['lower', 'upper']]
            if Decimal(net_offer) > Decimal(interval[1]):
                comparison = 'OFFER_ABOVE_CONTINUATION_INTERVAL'
            elif Decimal(net_offer) < Decimal(interval[0]):
                comparison = 'OFFER_BELOW_CONTINUATION_INTERVAL'
            else:
                comparison = 'OVERLAP_OR_EXACT_BOUNDARY'
    elif net_offer is not None and t['displayed_gross_cents']:
        indicative = str(Decimal(net_offer) / Decimal(t['displayed_gross_cents']))
    liquidity_branch = 'LIQUIDITY_UNKNOWN_REVIEW_BEFORE_DECISION'
    if cash['can_lose_offer'] is False or (cash['essential_shortfall_cents'] is not None and cash['essential_shortfall_cents'] > 0):
        liquidity_branch = 'DO_NOT_PLAN_ON_RISKING_NEEDED_VALUE_REVIEW_REAL_OFFER'
    elif cash['can_lose_offer'] is True and cash['essential_shortfall_cents'] == 0:
        liquidity_branch = 'LOSS_TOLERANCE_REPORTED_NOT_A_VALUE_ESTIMATE'
    if reasons:
        branch = 'HOLD_RECONCILE_MISSING_OR_CONFLICTING_INPUTS'
    elif cash['can_lose_offer'] is False or cash['essential_shortfall_cents'] > 0:
        branch = 'PROTECT_AVAILABLE_VALUE_REVIEW_CASHOUT_MANUALLY'
    elif comparison == 'OFFER_ABOVE_CONTINUATION_INTERVAL':
        branch = 'REVIEW_CASHOUT_MANUALLY'
    elif comparison == 'OFFER_BELOW_CONTINUATION_INTERVAL':
        branch = 'REVIEW_CONTINUATION_DOWNSIDE_MANUALLY'
    else:
        branch = 'NO_CLEAR_ADVANTAGE_MANUAL_CHOICE'
    return {'version': 'LIVE_CASHOUT_SUPPORT_01', 'mode': packet['mode'], 'assessed_at': packet['assessed_at'],
            'ticket_id': t['id'], 'status': 'HOLD' if reasons else 'COMPARISON_READY_SYNTHETIC',
            'branch': branch, 'liquidity_branch': liquidity_branch, 'reasons': reasons, 'warnings': warnings, 'net_displayed_offer_cents': net_offer,
            'verified_binary_break_even_probability': threshold,
            'indicative_offer_over_unverified_displayed_gross': indicative,
            'conditional_continuation_value_interval_cents': interval,
            'comparison': comparison if packet['mode']=='SYNTHETIC_CONTRACT' else 'UNKNOWN',
            'scenario_comparison': comparison, 'scenario_math_is_live_recommendation': False,
            'received_outside_cash_cents': received, 'shared_leg_ids': t['shared_leg_ids'],
            'probability_input_locally_eligible': valid_p,
            'actual_probability_established': False,
            'evidence_status': 'LOCAL_CALLER_ATTESTATIONS_NOT_INDEPENDENT_AUTHENTICATION',
            'financial_actions_executed': 0, 'release_authorized': False}


def record(packet, directory, run_id, evidence_root=None):
    _text(run_id, 'run id')
    if not all(c.isalnum() or c in '_-' for c in run_id):
        raise ValueError('Safe run id required')
    result = assess(packet, evidence_root)
    path = Path(directory) / (run_id + '.json')
    implementation = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if path.exists():
        old = read_seal(path)
        body = old['body']
        if body.get('input') != packet or body.get('result') != result or body.get('implementation_sha256') != implementation:
            raise ValueError('Immutable replay conflict: input, implementation or result changed')
        return old
    return write_once(path, {'input': packet, 'result': result,
                       'implementation_sha256': implementation,
                       'recorded_at': datetime.now(timezone.utc).isoformat()})
