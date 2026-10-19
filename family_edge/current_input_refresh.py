"""FL320: dated intake -> existing SHAY cash/weekly decision. No money control.
Complete replacement snapshots avoid patching an unknown account into false cash.
Source attestation is not account authentication. Never refresh evidence clocks.
"""
import argparse
import copy
import json
from datetime import timedelta
from pathlib import Path
from .domain import digest, moment
from .shay_weekly import assess
from .field_execution import reconcile_cash
from .field_closeout import adaptive_brief
from .exact_market_replay import read_seal, write_once


def evaluate(base, intake, schedule, claims, evidence_root):
    p = copy.deepcopy(intake['packet'])
    now = moment(p['as_of'])
    if now < moment(base['as_of']):
        raise ValueError('Refresh cannot precede parent review')
    if (p['week_start'], p['week_end'], p['protect_through']) != (base['week_start'], base['week_end'], base['protect_through']):
        raise ValueError('Use a separate plan revision for horizon changes')
    # Reuse the authoritative arithmetic and duplicate/settlement checks first.
    assess(p)
    sources = {s['id']: s for s in p['sources']}
    for old in base['sources']:
        if old['id'] in sources and sources[old['id']] != old:
            raise ValueError('Original source immutable; new observations need new source IDs')
    gaps = []
    def dated(source_id, maximum_hours, label):
        s = sources[source_id]
        clock = s['observed_at']
        if s['status'] != 'VERIFIED' or clock is None:
            gaps.append(label + '_UNVERIFIED'); return False
        if now - moment(clock) > timedelta(hours=maximum_hours):
            gaps.append(label + '_STALE'); return False
        return True
    for a in p['accounts']:
        if a['status'] == 'VERIFIED':
            s = sources[a['source_id']]
            if a['balance_at'] is None or s['observed_at'] is None or moment(a['balance_at']) > moment(s['observed_at']):
                raise ValueError('Balance observation cannot exceed source observation')
            dated(a['source_id'], 24, 'CASH_SOURCE_' + a['id'])
    for t in p['transactions']:
        if t['status'] == 'VERIFIED':
            s = sources[t['source_id']]
            if s['observed_at'] is None or (t['posted_at'] and moment(t['posted_at']) > moment(s['observed_at'])):
                raise ValueError('Posting cannot exceed source observation')
            dated(t['source_id'], 24, 'POSTING_SOURCE_' + t['id'])
    for key, flag in [('account_inventory_source_id', 'accounts_complete'), ('obligation_inventory_source_id', 'obligations_complete')]:
        if p[flag]:
            ref = intake.get(key)
            if ref not in sources or not dated(ref, 24, flag.upper()):
                gaps.append(flag.upper() + '_ATTESTATION_REQUIRED')
    if p['reserve_cents'] is not None:
        ref = intake.get('reserve_source_id')
        if ref not in sources or not dated(ref, 24, 'RESERVE'):
            gaps.append('RESERVE_ATTESTATION_REQUIRED')
    travel = intake.get('travel', {})
    required = ['checkout_at', 'onward_stay', 'onward_cost_cents', 'source_id']
    if any(travel.get(k) is None for k in required):
        gaps.append('CHECKOUT_ONWARD_STAY_INCOMPLETE')
    else:
        from .shay_weekly import cents
        cents(travel['onward_cost_cents'])
        moment(travel['checkout_at'])
        if not travel['onward_stay'].strip(): gaps.append('ONWARD_STAY_UNKNOWN')
        if travel['source_id'] not in sources or not dated(travel['source_id'], 24, 'TRAVEL'):
            gaps.append('TRAVEL_ATTESTATION_REQUIRED')
        if moment(travel['checkout_at']) <= now: gaps.append('CHECKOUT_DEADLINE_PASSED_REVIEW_REQUIRED')
        linked = next((o for o in p['obligations'] if o['id'] == travel.get('obligation_id')), None)
        if (not linked or linked['amount_cents'] != travel['onward_cost_cents'] or linked['status'] != 'VERIFIED'):
            gaps.append('ONWARD_COST_NOT_RECONCILED_TO_OBLIGATION')
    cash = reconcile_cash(p, claims, evidence_root, p['as_of'])
    gaps += cash['finance']['issues']
    changes = [{'section': k, 'old_sha256': digest(base.get(k)), 'new_sha256': digest(p.get(k))}
               for k in sorted(set(base) | set(p)) if base.get(k) != p.get(k)]
    queue = [{'priority': i+1, 'gap': g, 'action': 'Supply or reconcile dated evidence; retain old record'}
             for i, g in enumerate(sorted(set(gaps)))]
    return {'schema': 'family.current.input.refresh.v1', 'as_of': p['as_of'],
            'parent_packet_sha256': digest(base), 'intake_sha256': digest(intake),
            'cash': cash, 'weekly': adaptive_brief(schedule, cash), 'changes': changes,
            'missing_input_queue': queue,
            'input_readiness': 'HOLD_MISSING_OR_UNRECONCILED_INPUTS' if gaps else 'READY_FOR_INDEPENDENT_REVIEW',
            'zero_cost_preparation': 'PROCEED', 'new_paid_commitments': 'HOLD_PENDING_EXISTING_CONTROLS',
            'independent_reviews_completed': 0, 'operational_release': False, 'external_actions': 0,
            'cash_authentication': 'SUPPLIED_ATTESTATION_NOT_BANK_AUTHENTICATION'}


def record(root, run_id, base, intake, schedule, claims, evidence_root):
    if not run_id or not run_id.replace('_', '').isalnum(): raise ValueError('Simple run ID required')
    path = Path(root)/run_id
    bundle = {'base': base, 'intake': intake, 'schedule': schedule, 'claims': claims}
    result = evaluate(base, intake, schedule, claims, evidence_root)
    if path.exists():
        if read_seal(path/'INPUT.json')['body'] != bundle: raise ValueError('Run immutable; use new ID')
        if read_seal(path/'RESULT.json')['body'] != result: raise ValueError('Recorded result no longer reproduces')
        return result
    write_once(path/'INPUT.json', bundle); write_once(path/'RESULT.json', result)
    return result


def main():
    a=argparse.ArgumentParser(description=__doc__)
    for name in ['baseline', 'intake', 'output', 'run-id']: a.add_argument('--'+name, required=True)
    args=a.parse_args(); b=Path(args.baseline)
    base=read_seal(b/'run/CASH_INPUT.json')['body']
    claims=read_seal(b/'FL311_CASH_RECONCILIATION.json')['body']['historical_ticket_claims']
    result=record(args.output,args.run_id,base,json.loads(Path(args.intake).read_text()),
                  read_seal(b/'FL312_TIME_AND_COMMITMENTS.json')['body'],claims,b/'evidence')
    print(json.dumps({'input_readiness':result['input_readiness'], 'gaps':result['missing_input_queue'],
                      'external_actions':0}, indent=2))

if __name__=='__main__':main()
