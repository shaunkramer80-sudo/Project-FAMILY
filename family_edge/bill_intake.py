"""FL321: one explicit bill revision at a time, through existing SHAY checks."""
import copy
from pathlib import Path
from .domain import digest,moment
from .shay_weekly import assess,cents,STATUSES
from .exact_market_replay import write_once,read_seal


def apply_bill(intake,revision):
    """Replace one entire obligation, with optimistic identity and new evidence.
    This never marks the obligation inventory complete or touches balances.
    """
    out=copy.deepcopy(intake);p=out['packet'];row=copy.deepcopy(revision['obligation'])
    if set(row)!={'id','source_id','status','amount_cents','due_at','paid_ref'}:
        raise ValueError('Complete explicit obligation row required')
    if not isinstance(row['id'],str) or not row['id'].strip():raise ValueError('Bill ID required')
    old=next((o for o in p['obligations'] if o['id']==row['id']),None)
    if revision['expected_obligation_sha256']!=(digest(old) if old is not None else None):
        raise ValueError('Bill changed; rebase against latest record')
    if revision['operation']!=('REPLACE' if old is not None else 'ADD'):
        raise ValueError('Explicit add/replace required')
    s=copy.deepcopy(revision['source'])
    if s['id'] in {x['id'] for x in p['sources']} or row['source_id']!=s['id']:
        raise ValueError('New matching source ID required')
    if s['observed_at'] is None or moment(s['observed_at'])>moment(p['as_of']):
        raise ValueError('Dated evidence available by review clock required')
    if s['status'] not in STATUSES or row['status'] not in STATUSES:raise ValueError('Explicit status required')
    if row['amount_cents'] is not None:cents(row['amount_cents'])
    if row['due_at'] is not None:moment(row['due_at'])
    if row['status']=='VERIFIED' and s['status']!='VERIFIED':raise ValueError('No source promotion')
    if old is None:p['obligations'].append(row)
    else:p['obligations']=[row if o['id']==row['id'] else o for o in p['obligations']]
    p['sources'].append(s)
    # This also enforces exact debit linkage if a bill is declared paid.
    finance=assess(p)
    return {'intake':out,'old_obligation':old,'new_obligation':row,
            'before_sha256':digest(intake),'after_sha256':digest(out),
            'cash_result':finance,'inventory_completion_changed':False,
            'external_actions':0,'operational_release':False}


def record_bill(root,run_id,intake,revision):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run ID required')
    path=Path(root)/run_id;inputs={'intake':intake,'revision':revision}
    result=apply_bill(intake,revision)
    if path.exists():
        if read_seal(path/'INPUT.json')['body']!=inputs:raise ValueError('Run immutable; use new ID')
        if read_seal(path/'RESULT.json')['body']!=result:raise ValueError('Replay differs')
        return result
    write_once(path/'INPUT.json',inputs);write_once(path/'RESULT.json',result);return result


def bill_queue(intake):
    p=intake['packet'];now=moment(p['as_of']);rows=[]
    for o in p['obligations']:
        due=moment(o['due_at']) if o['due_at'] is not None else None
        rows.append({'bill_id':o['id'],'amount_cents':o['amount_cents'],'due_at':o['due_at'],
                     'status':o['status'],'settlement':'CLAIMED_PAID_REQUIRES_LINKED_DEBIT' if o['paid_ref'] else 'PAYMENT_NOT_RECORDED',
                     'timing':'UNKNOWN' if due is None else 'DUE_OR_OVERDUE' if due<=now else 'SCHEDULED',
                     'missing':[k for k in ['amount_cents','due_at'] if o[k] is None]})
    rows.sort(key=lambda r:(r['due_at'] is None,moment(r['due_at']).timestamp() if r['due_at'] else 0,r['bill_id']))
    return {'as_of':p['as_of'],'bills':rows,'known_deadlines_first':True,
            'unknown_deadlines_are_not_assumed_safe':True,'inventory_complete':p['obligations_complete'],
            'instruction':'Supply one bill ID, full amount, due date/time, payment status and dated source; unknown fields stay null.',
            'new_paid_commitments':'HOLD_PENDING_EXISTING_CONTROLS','external_actions':0}
