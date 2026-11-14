"""FL323: source-linked bill/cash changes and seven-day impact. Planning only."""
import copy
from pathlib import Path
from .domain import digest,moment
from .exact_market_replay import read_seal,write_once
from .current_input_refresh import evaluate
from .bill_intake import apply_bill
from .cash_updates import update as cash_update


def apply_updates(intake,steps):
    current=copy.deepcopy(intake);receipts=[]
    for step in steps:
        if step['type']=='BILL':r=apply_bill(current,step['revision'])
        elif step['type']=='CASH':r=cash_update(current,step['revision'])
        else:raise ValueError('Explicit BILL or CASH update required')
        receipts.append({'type':step['type'],'before_sha256':r['before_sha256'],'after_sha256':r['after_sha256']})
        current=r['intake']
    return current,receipts


def compose(before,after,schedule,claims,evidence_root):
    a=before['packet'];b=after['packet']
    if moment(b['as_of'])<moment(a['as_of']):raise ValueError('Comparison cannot move backward')
    sources={s['id']:s for s in b['sources']}
    for s in a['sources']:
        if sources.get(s['id'])!=s:raise ValueError('Preserve every original source')
    old=evaluate(a,before,schedule,claims,evidence_root)
    new=evaluate(a,after,schedule,claims,evidence_root)
    changes=[]
    for section in ['accounts','transactions','income_claims','obligations']:
        left={x['id']:x for x in a[section]};right={x['id']:x for x in b[section]}
        for identity in sorted(set(left)|set(right)):
            x=left.get(identity);y=right.get(identity)
            if x==y:continue
            if y is None:raise ValueError('Removal needs separate reconciliation')
            source=sources[y['source_id']]
            changes.append({'section':section,'id':identity,'old':x,'new':y,
                            'changed_fields':[k for k in sorted(set(x or {})|set(y)) if (x or {}).get(k)!=y.get(k)],
                            'source':copy.deepcopy(source),'recognition':'PLANNING_INPUT_CHANGE_NOT_TRANSACTION_EXECUTION'})
    for field in ['reserve_cents','accounts_complete','obligations_complete']:
        if a[field]!=b[field]:changes.append({'section':'policy_or_inventory','id':field,'old':a[field],'new':b[field],'recognition':'PLANNING_INPUT_CHANGE_NOT_AUTHORIZATION'})
    def compare(x,y):return {'old':x,'new':y,'delta':y-x if type(x)is int and type(y)is int else None,'unknown_endpoint':x is None or y is None}
    oldf=old['cash']['finance'];newf=new['cash']['finance'];days=[]
    for x,y in zip(oldf['daily'],newf['daily']):
        if x['date']!=y['date']:raise ValueError('Daily dates must align')
        day=y['date'];events=[]
        for c in changes:
            for phase in ['old','new']:
                row=c[phase]
                if not isinstance(row,dict):continue
                at=row.get('due_at') if c['section']=='obligations' else row.get('posted_at') if c['section']=='transactions' else None
                if at:
                    from .shay_weekly import LOCAL
                    if moment(at).astimezone(LOCAL).date().isoformat()==day:events.append({'id':c['id'],'section':c['section'],'phase':phase,'at':at})
        days.append({'date':day,'qualified_due_cents':compare(x['known_due_cents'],y['known_due_cents']),
                     'cash_excluding_future_income_cents':compare(x['cash_excluding_future_income_cents'],y['cash_excluding_future_income_cents']),
                     'complete_cash_forecast':y['complete_cash_forecast'],'events':events,
                     'remaining_unknowns':new['missing_input_queue'],'new_paid_commitments':'HOLD_PENDING_EXISTING_CONTROLS'})
    gaps_before={x['gap'] for x in old['missing_input_queue']};gaps_after={x['gap'] for x in new['missing_input_queue']}
    return {'schema':'family.daily.impact.v1','before_sha256':digest(before),'after_sha256':digest(after),
            'old_review_at':a['as_of'],'new_review_at':b['as_of'],'review_clock_changed':a['as_of']!=b['as_of'],
            'financial_input_changes':changes,'change_count':len(changes),
            'cash_cents':compare(oldf['verified_attested_liquid_cash_cents'],newf['verified_attested_liquid_cash_cents']),
            'headroom_cents':compare(oldf['planning_headroom_cents'],newf['planning_headroom_cents']),
            'remaining_unknowns':new['missing_input_queue'],'new_gaps':sorted(gaps_after-gaps_before),'resolved_gaps':sorted(gaps_before-gaps_after),
            'daily':days,'weekly_views':new['weekly']['pages'],'input_readiness':new['input_readiness'],
            'source_freshness':'Existing current-input checks; review time does not refresh observations',
            'independent_reviews':0,'operational_release':False,'external_actions':0}


def record(root,run_id,before,steps,schedule,claims,evidence_root):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run ID required')
    after,receipts=apply_updates(before,steps);r=compose(before,after,schedule,claims,evidence_root);r['update_receipts']=receipts
    bundle={'before':before,'steps':steps,'schedule':schedule,'claims':claims};p=Path(root)/run_id
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=bundle:raise ValueError('Run immutable; use new ID')
        if read_seal(p/'RESULT.json')['body']!=r:raise ValueError('Replay differs')
        return r
    write_once(p/'INPUT.json',bundle);write_once(p/'RESULT.json',r);return r


def render_text(summary):
    def money(v):return 'UNKNOWN' if v is None else '$'+format(v/100,',.2f')
    labels={'ACCOUNT_INVENTORY_INCOMPLETE':'Cash locations: complete list still needed','CHECKOUT_ONWARD_STAY_INCOMPLETE':'Checkout time, onward lodging and cost still needed','CURRENT_LIQUID_BALANCE_UNKNOWN':'Current accessible cash is unknown','LIQUID_ACCOUNT_UNRECONCILED':'Cash accounts have not been reconciled','OBLIGATIONS_UNKNOWN_OR_UNVERIFIED':'Bill amounts or deadlines remain unknown or unverified','OBLIGATION_INVENTORY_INCOMPLETE':'Complete list of obligations still needed','RESERVE_UNKNOWN':'Protected reserve amount is unknown'}
    lines=['# SHAUN — Daily impact summary','','HOLD — current inputs are incomplete' if summary['remaining_unknowns'] else 'Inputs ready for independent review','',
           f"Cash: {money(summary['cash_cents']['old'])} → {money(summary['cash_cents']['new'])}",
           f"Financial-input changes: {summary['change_count']}. A review-clock change alone is not new evidence.",'','| Day | Qualified bills due | Cash excluding future income |','|---|---:|---:|']
    for d in summary['daily']:lines.append(f"| {d['date']} | {money(d['qualified_due_cents']['old'])} → {money(d['qualified_due_cents']['new'])} | {money(d['cash_excluding_future_income_cents']['old'])} → {money(d['cash_excluding_future_income_cents']['new'])} |")
    lines+=['','Qualified bills shown above exclude unknown/unverified bills; $0 does not mean no bills.','', '## What changed','']
    for c in summary['financial_input_changes']:
        lines.append(f"- {c['section']} / {c['id']}")
        if isinstance(c['new'],dict):
            for field in c['changed_fields']:
                x=(c['old'] or {}).get(field);y=c['new'].get(field)
                if field.endswith('_cents'):x=money(x);y=money(y)
                lines.append(f"  - {field}: {x} → {y}")
            source=c['source'];lines.append(f"  - Evidence: {source['status']}, observed {source['observed_at']}; {source['reference']}")
        else:lines.append(f"  - {c['old']} → {c['new']}")
    if not summary['financial_input_changes']:lines.append('No financial input changed; previous evidence retained.')
    lines+=['','## Still unknown or unresolved','']+[f"- {labels.get(x['gap'],x['gap'].replace('_',' ').capitalize())}" for x in summary['remaining_unknowns']]
    lines+=['','Continue zero-cost preparation. New paid commitments and independent release remain on HOLD. No money moved.','']
    return '\n'.join(lines)
