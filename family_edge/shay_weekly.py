"""FL25: source-labelled cash-flow decision support; never controls money.

Balances are snapshots, postings after each snapshot are deltas. Pending receipts,
recurring-income claims and business estimates never become available cash.
Existing append-only seals, revenue and command interfaces remain authoritative.
"""
import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from .domain import moment
from .exact_market_replay import write_once, read_seal

STATUSES = {'VERIFIED', 'USER_REPORTED', 'ASSUMED', 'UNKNOWN'}
LOCAL = ZoneInfo('America/New_York')

def cents(value, signed=False):
    if type(value) is not int or (not signed and value < 0):
        raise ValueError('Integer USD cents required')
    return value

def assess(packet):
    """Pure planning result. VERIFIED is a supplied attestation, not bank auth."""
    if packet['schema'] != 'family.shay.weekly.v1':
        raise ValueError('Weekly schema required')
    cutoff = moment(packet['as_of'])
    start = moment(packet['week_start']).astimezone(LOCAL)
    end = moment(packet['week_end']).astimezone(LOCAL)
    if (end.date()-start.date() != timedelta(days=7) or start.weekday() != 0
            or start.hour or start.minute or start.second or start.microsecond
            or end.hour or end.minute or end.second or end.microsecond):
        raise ValueError('Explicit ordered local week required')
    if moment(packet['protect_through']) < end:
        raise ValueError('Protection horizon cannot omit the week')
    sources = {s['id']: s for s in packet['sources']}
    if len(sources) != len(packet['sources']):
        raise ValueError('Duplicate source identity')
    for s in sources.values():
        if not s['reference'] or s['status'] not in STATUSES:
            raise ValueError('Source reference and status required')
        if s['observed_at'] is not None and moment(s['observed_at']) > cutoff:
            raise ValueError('Future evidence')
        if s['status'] == 'VERIFIED' and s['observed_at'] is None:
            raise ValueError('Verified evidence needs observation date')
    def source(row):
        s = sources[row['source_id']]
        if row['status'] not in STATUSES:
            raise ValueError('Explicit evidence status required')
        if row['status'] == 'VERIFIED' and s['status'] != 'VERIFIED':
            raise ValueError('Source status cannot be promoted')
        return s
    accounts = {}
    issues = []
    for a in packet['accounts']:
        source(a)
        if a['id'] in accounts:
            raise ValueError('Duplicate account snapshot')
        if type(a['liquid']) is not bool:
            raise ValueError('Explicit liquidity required')
        if a['balance_cents'] is not None:
            cents(a['balance_cents'], signed=True)
        if a['balance_at'] is not None and moment(a['balance_at']) > cutoff:
            raise ValueError('Future balance')
        accounts[a['id']] = a
    all_refs = set()
    transactions = []
    for t in packet['transactions']:
        source(t); cents(t['amount_cents'], signed=True)
        if t['id'] in {x['id'] for x in transactions} or t['external_ref'] in all_refs:
            raise ValueError('Duplicate transaction or income receipt')
        if not t['external_ref'] or t['account_id'] not in accounts:
            raise ValueError('Account and economic receipt reference required')
        all_refs.add(t['external_ref']); transactions.append(t)
        if t['posted_at'] is not None and moment(t['posted_at']) > cutoff:
            raise ValueError('Future posting is not settled cash')
        if t['settled'] is True and t['posted_at'] is None:
            raise ValueError('Settled receipt needs posting clock')
        if type(t['settled']) is not bool:
            raise ValueError('Explicit settlement required')
    cash = 0; eligible = 0; balances = {}; stale = []
    for a in accounts.values():
        valid = (a['status'] == 'VERIFIED' and a['liquid'] and
                 a['balance_cents'] is not None and a['balance_at'] is not None)
        if valid and cutoff - moment(a['balance_at']) > timedelta(hours=24):
            stale.append(a['id']); valid = False
        if not valid:
            continue
        balance = a['balance_cents']
        for t in transactions:
            if t['account_id'] != a['id'] or not t['settled']:
                continue
            if moment(t['posted_at']) <= moment(a['balance_at']):
                continue  # Already reflected in snapshot, never add twice.
            if t['status'] != 'VERIFIED':
                issues.append('UNVERIFIED_POSTING_' + t['id']); continue
            balance += t['amount_cents']
        balances[a['id']] = balance; cash += balance; eligible += 1
    if not eligible:
        issues.append('CURRENT_LIQUID_BALANCE_UNKNOWN')
    if packet['accounts_complete'] is not True:
        issues.append('ACCOUNT_INVENTORY_INCOMPLETE')
    if any(a['liquid'] and a['id'] not in balances for a in accounts.values()):
        issues.append('LIQUID_ACCOUNT_UNRECONCILED')
    if stale:
        issues.append('STALE_BALANCES')
    pending_debits = sum(-t['amount_cents'] for t in transactions
                         if not t['settled'] and t['amount_cents'] < 0)
    if pending_debits:
        issues.append('PENDING_DEBITS_REQUIRE_RECONCILIATION')
    economic = set()
    for r in packet['income_claims']:
        source(r)
        if r['economic_key'] in economic:
            raise ValueError('Duplicate recurring-income component')
        economic.add(r['economic_key'])
        if r['amount_cents'] is not None:
            cents(r['amount_cents'])
        # A recurring schedule or receivable is disclosure, not a cash posting.
    obligation_ids = set(); paid_refs = set(); due = []; unknowns = []
    for o in packet['obligations']:
        source(o)
        if o['id'] in obligation_ids:
            raise ValueError('Duplicate obligation')
        obligation_ids.add(o['id'])
        if o['amount_cents'] is not None:
            cents(o['amount_cents'])
        if o['paid_ref'] is not None:
            if o['paid_ref'] in paid_refs:
                raise ValueError('One debit cannot discharge multiple obligations')
            paid_refs.add(o['paid_ref'])
            linked = next((t for t in transactions if t['external_ref'] == o['paid_ref']), None)
            if (not linked or not linked['settled'] or linked['status'] != 'VERIFIED'
                    or linked['amount_cents'] != -o['amount_cents']):
                raise ValueError('Paid obligation needs matching verified debit')
            continue
        if o['due_at'] is None or o['amount_cents'] is None or o['status'] != 'VERIFIED':
            unknowns.append(o['id']); continue
        if moment(o['due_at']) <= moment(packet['protect_through']):
            due.append(o)
    if unknowns:
        issues.append('OBLIGATIONS_UNKNOWN_OR_UNVERIFIED')
    if packet['obligations_complete'] is not True:
        issues.append('OBLIGATION_INVENTORY_INCOMPLETE')
    reserve = packet['reserve_cents']
    if reserve is None:
        issues.append('RESERVE_UNKNOWN')
    else:
        cents(reserve)
    committed = sum(o['amount_cents'] for o in due)
    headroom = None if not eligible or reserve is None else cash - committed - reserve
    if headroom is not None and headroom < 0:
        issues.append('ESSENTIAL_OR_RESERVE_SHORTFALL')
    free = max(0, headroom) if headroom is not None and not issues else 0
    overdue = sum(o['amount_cents'] for o in due if moment(o['due_at']) < start)
    daily = []; projected = cash-overdue if eligible else None
    for i in range(7):
        day = start + timedelta(days=i)
        day_due = sum(o['amount_cents'] for o in due
                      if moment(o['due_at']).astimezone(LOCAL).date() == day.date())
        if projected is not None:
            projected -= day_due
        daily.append({'date':day.date().isoformat(), 'known_due_cents':day_due,
                      'cash_excluding_future_income_cents':projected,
                      'complete_cash_forecast':not issues,
                      'new_discretionary_spend_limit_cents':0})
    return {'schema':'family.shay.weekly.result.v1', 'as_of':packet['as_of'],
            'verified_attested_liquid_cash_cents':cash if eligible else None,
            'account_reconciliation':balances, 'cash_authentication':'SUPPLIED_SOURCE_ATTESTATION_NOT_BANK_AUTH',
            'known_unpaid_obligations_cents':committed, 'obligations_total_complete':not unknowns and packet['obligations_complete'] is True,
            'pending_debits_cents':pending_debits,
            'reserve_cents':reserve, 'all_confirmed_cash_protected':bool(issues),
            'planning_headroom_cents':headroom, 'unallocated_planning_cash_cents':free,
            'new_discretionary_spend_limit_cents':0, 'wager_limit_cents':0,
            'money_action':'NO_AUTHORIZATION_BY_THIS_WORKFLOW',
            'decision':'PAUSE_PAID_ACTIONS' if issues else 'PROCEED_TO_SHAUN_REVIEW',
            'zero_cost_preparation':'PROCEED', 'issues':sorted(set(issues)),
            'stale_accounts':stale, 'daily':daily, 'future_income_added_to_cash':False,
            'independent_validation':'PENDING', 'operational_release':False}

def record(root, run_id, packet):
    if not isinstance(run_id, str) or not run_id or not run_id.replace('_','').isalnum():
        raise ValueError('Simple run identity required')
    path = Path(root) / run_id
    if path.exists():
        old = read_seal(path/'INPUT.json')['body']
        if old != packet:
            raise ValueError('Existing run is immutable; use a new run id')
        return read_seal(path/'RESULT.json')
    result = assess(packet)
    write_once(path/'INPUT.json',packet)
    return write_once(path/'RESULT.json',result)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',required=True);parser.add_argument('--output',required=True)
    parser.add_argument('--run-id',required=True)
    args=parser.parse_args()
    if not args.run_id.replace('_','').isalnum():
        raise ValueError('Simple run identity required')
    print(json.dumps(record(args.output,args.run_id,json.loads(Path(args.input).read_text())),indent=2))

if __name__ == '__main__':main()
