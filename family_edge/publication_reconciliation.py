"""Prepublication alignment checks around existing availability/market guards.

This checks transcription and contract identity, not predictive skill. A local
PASS_ALIGNMENT_ONLY is never an approval, calibrated estimate or wager release.
"""
from collections import Counter, defaultdict
from datetime import date
import math
from zoneinfo import ZoneInfo

from .availability_guard import CONTRACT_FIELDS, digest, moment
from .exact_market_replay import ExactMarketReplay

LOCAL = ZoneInfo('America/New_York')
UNKNOWN = {'UNKNOWN', 'PENDING', 'NOT ESTIMATED', 'NOT_ESTIMATED', ''}


def contract_problem(c):
    if type(c) is not dict or set(c) != set(CONTRACT_FIELDS):
        return 'EXACT_CONTRACT_SCHEMA_MISSING'
    for k in CONTRACT_FIELDS:
        if k == 'line':
            if c[k] is not None and (type(c[k]) not in (int, float) or not math.isfinite(c[k])):
                return 'CONTRACT_LINE_INVALID'
        elif type(c[k]) is not str or c[k].strip().upper() in UNKNOWN:
            return 'CONTRACT_FIELD_UNKNOWN:' + k
    if c['family'] not in {'moneyline', 'player_prop', 'spread', 'game_total', 'team_total'}:
        return 'MARKET_FAMILY_NOT_SUPPORTED'
    if c['family'] != 'moneyline' and c['line'] is None:
        return 'NUMERIC_THRESHOLD_UNKNOWN'
    return None


def alignment_check(case, as_of, evidence_root=None):
    """Compare intended, forecast, offered and rendered exact contracts.

    Actual offer validation reuses ExactMarketReplay.inspect(EXACT_OFFER),
    which invokes assess_availability. Absent structured evidence stays HOLD.
    Caller labels or model/market agreement do not clear any gate.
    """
    reasons = []
    at = moment(as_of)
    label = case.get('case_id')
    if type(label) is not str or not label.strip():
        raise ValueError('Case identity required')
    intent = case.get('intended_contract')
    issue = contract_problem(intent)
    if issue:
        reasons.append('INTENT_' + issue)
    try:
        start = moment(case['starts_at'])
        planned = date.fromisoformat(case['event_date_et'])
        if start.astimezone(LOCAL).date() != planned:
            reasons.append('WRONG_ET_EVENT_DATE')
        if at >= start:
            reasons.append('EVENT_ALREADY_STARTED')
    except (ValueError, TypeError, KeyError):
        reasons.append('EVENT_TIME_OR_ET_DATE_UNKNOWN')
    for name in ('forecast_contract', 'rendered_contract'):
        c = case.get(name)
        why = contract_problem(c)
        if why:
            reasons.append(name.upper() + '_' + why)
        elif not issue and c != intent:
            reasons.append(name.upper() + '_MISMATCH')
    offer = case.get('offer')
    existing = None
    if offer is None:
        reasons.append('EXACT_ACCOUNT_OFFER_UNKNOWN')
    else:
        try:
            c = offer.get('contract')
            why = contract_problem(c)
            if why:
                reasons.append('OFFER_' + why)
            elif not issue and c != intent:
                reasons.append('OFFER_CONTRACT_MISMATCH')
            if moment(offer['starts_at']) != moment(case['starts_at']):
                reasons.append('OFFER_EVENT_TIME_MISMATCH')
            board = {'board_id': label, 'scope': 'ONE_EXPLICIT_CASE_NOT_FULL_SLATE',
                     'complete_universe_claim': False, 'offers': [offer]}
            existing = ExactMarketReplay('.', evidence_root).inspect(board, as_of, mode='EXACT_OFFER')
            if existing['eligible_ids'] != [offer['offer_id']]:
                reasons.append('EXISTING_MARKET_OR_AVAILABILITY_HOLD')
        except (KeyError, TypeError, ValueError, OSError, AttributeError):
            reasons.append('EXISTING_EVIDENCE_MISSING_OR_INVALID')
    return {'case_id': label, 'as_of': as_of,
            'status': 'HOLD' if reasons else 'PASS_ALIGNMENT_ONLY',
            'reasons': reasons, 'existing_market_check': existing,
            'market_agreement_establishes_independence': False,
            'accuracy_validated': False, 'release': False, 'financial_actions': 0}


def reconcile_ticket_graphics(accepted_contracts, displayed_contracts):
    """Reconcile each ticket separately; shared legs remain shared exposure.

    Contracts are supplied historical records, not account authentication.
    UNKNOWN attribution is kept separate from whether a contract matches.
    """
    if type(accepted_contracts) is not dict or type(displayed_contracts) is not dict:
        raise ValueError('Ticket mappings required')
    result = []; shared = defaultdict(set)
    for ticket in sorted(set(accepted_contracts) | set(displayed_contracts)):
        reasons = []
        if ticket not in accepted_contracts:
            reasons.append('UNSUPPORTED_DISPLAY_TICKET')
        if ticket not in displayed_contracts:
            reasons.append('DISPLAY_TICKET_MISSING')
        pair = []
        for name, mapping in [('ACCEPTED', accepted_contracts), ('DISPLAY', displayed_contracts)]:
            rows = mapping.get(ticket, [])
            if type(rows) is not list:
                raise ValueError('Ticket rows must be explicit lists')
            counts = Counter()
            if not rows:
                reasons.append(name + '_ROWS_MISSING')
            for c in rows:
                why = contract_problem(c)
                if why:
                    reasons.append(name + '_' + why)
                # Unknown settlement/IDs must not hide a second, obvious
                # missing/extra/changed display row in the same packet.
                try:
                    key = digest(c)
                except (TypeError, ValueError):
                    continue
                counts[key] += 1
                if name == 'ACCEPTED':
                    shared[key].add(ticket)
            if any(n > 1 for n in counts.values()):
                reasons.append(name + '_DUPLICATE_EXACT_LEG')
            pair.append(counts)
        if pair[0] != pair[1]:
            reasons.append('WRONG_TICKET_MISSING_EXTRA_OR_CHANGED_LEG')
        result.append({'ticket_id': ticket, 'status': 'HOLD' if reasons else 'PASS_ALIGNMENT_ONLY',
                       'reasons': list(dict.fromkeys(reasons)), 'choice_attribution': 'UNKNOWN'})
    shared_rows = [{'contract_hash': k, 'tickets': sorted(v)} for k, v in shared.items() if len(v) > 1]
    return {'tickets': result, 'shared_exact_legs': shared_rows,
            'joint_probability': None, 'account_settlement_verified': False,
            'accuracy_validated': False, 'release': False, 'financial_actions': 0}
