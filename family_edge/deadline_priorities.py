"""FL324: deadline and essential-funding triage, never payment authority."""
import copy
from datetime import timedelta
from pathlib import Path
from .domain import digest,moment
from .daily_impact import compose
from .exact_market_replay import read_seal,write_once


def prioritize(intake,summary,schedule,claims,evidence_root,classifications):
    # Bind the summary to actual input and reproduce it rather than trust fields.
    current=compose(intake,intake,schedule,claims,evidence_root)
    if summary['after_sha256']!=digest(intake):raise ValueError('Summary does not match current intake')
    for k in ['cash_cents','remaining_unknowns','weekly_views','input_readiness']:
        expected=current[k]
        # Old/new cash comparison legitimately contains a different old endpoint.
        if k=='cash_cents':
            if summary[k]['new']!=expected['new']:raise ValueError('Current cash altered')
        elif summary[k]!=expected:raise ValueError('Summary current state does not reproduce')
    p=intake['packet'];now=moment(p['as_of']);sources={x['id']:x for x in p['sources']}
    ids={o['id'] for o in p['obligations']}
    if set(classifications)-ids:raise ValueError('Classification names unknown obligation')
    deadlines=[];verify=[];essential_total=0;complete=p['obligations_complete'] is True
    for o in p['obligations']:
        c=classifications.get(o['id'],{'essential':None,'source_id':None})
        essential=c['essential']
        if essential is not None and type(essential)is not bool:raise ValueError('Explicit essential/optional/unknown required')
        if essential is not None:
            s=sources.get(c['source_id'])
            if not s or s['status']!='VERIFIED' or s['observed_at'] is None or now-moment(s['observed_at'])>timedelta(hours=24):
                raise ValueError('Classification requires current source attestation')
        if essential is None:complete=False;verify.append({'id':o['id'],'need':'Confirm whether this obligation is essential','kind':'CLASSIFICATION'})
        due=moment(o['due_at']) if o['due_at'] else None
        source=sources[o['source_id']]
        qualified=(o['status']=='VERIFIED' and o['amount_cents'] is not None and due is not None and source['status']=='VERIFIED' and source['observed_at'] is not None and now-moment(source['observed_at'])<=timedelta(hours=24))
        if not qualified:
            verify.append({'id':o['id'],'need':'Confirm amount, deadline and current source; do not assume zero or safe timing','kind':'BILL_EVIDENCE'})
            if essential is True:complete=False
        if due is None:verify.append({'id':o['id'],'need':'Deadline unknown: verify before treating it as deferrable','kind':'UNKNOWN_DEADLINE'})
        else:
            deadlines.append({'id':o['id'],'due_at':o['due_at'],'timing':'DUE_OR_OVERDUE' if due<=now else 'WITHIN_24_HOURS' if due<=now+timedelta(hours=24) else 'LATER',
                              'essential':essential,'amount_cents':o['amount_cents'],'source_status':o['status'],'qualified_current_evidence':qualified,
                              'payment_record':'LINKED_DEBIT' if o['paid_ref'] else 'NO_PAYMENT_RECORDED','action':'Review payment record and deadline; no automatic payment' if o['paid_ref'] else 'Confirm essential funding before deadline; present decision'})
        if essential is True and qualified and not o['paid_ref'] and due<=moment(p['protect_through']):essential_total+=o['amount_cents']
    deadlines.sort(key=lambda o:(o['payment_record']=='LINKED_DEBIT',moment(o['due_at']),o['essential'] is not True,o['id']))
    days=[]
    for day in current['weekly_views'][1:]:
        if min(day['time_ceiling_minutes'],day['buffer_minutes'],day['planned_minutes'])<0 or day['planned_minutes']+day['buffer_minutes']>day['time_ceiling_minutes']:raise ValueError('Existing buffer/capacity violated')
        days.append({'date':day['date'],'capacity_minutes':day['time_ceiling_minutes'],'protected_buffer_minutes':day['buffer_minutes'],'planned_minutes':day['planned_minutes'],
                     'additional_triage_minutes':0,'routing':'Use existing cash/checkout/review work blocks; no added time or claimed completion'})
    commitments=[{'id':c['id'],'title':c['title'],'start_date':c['start_date'],'end_date':c['end_date'],'time_basis':c['time_basis'],'cost_cents':c['cost_cents'],'depends_on':c['depends_on'],'status':c['status']} for c in schedule.get('commitments',[])]
    first=[f"Review {d['id']} due {d['due_at']}; confirm essential funding before its deadline" for d in deadlines if d['payment_record']!='LINKED_DEBIT'][:3]
    gaps={x['gap'] for x in current['remaining_unknowns']}
    if 'CHECKOUT_ONWARD_STAY_INCOMPLETE' in gaps:first.append('Confirm checkout time, onward stay and cost before the actual deadline')
    if gaps:first.append('Reconcile accessible cash, pending debits and essential obligations')
    if p['reserve_cents'] is None:first.append('Confirm the protected reserve before any new paid commitment')
    if not first:first=['Present the reconciled plan to existing independent controls; no automatic spending']
    return {'schema':'family.deadline.priority.v1','intake_sha256':digest(intake),'impact_sha256':digest(summary),'as_of':p['as_of'],
            'first_actions':first,'deadline_queue':deadlines,'verification_queue':verify,'commitments':commitments,
            'funding':{'available_cash_cents':current['cash_cents']['new'],'protected_reserve_cents':p['reserve_cents'],
                       'essential_total_cents':essential_total if complete else None,'qualified_known_essential_subset_cents':essential_total,'essential_inventory_complete':complete,
                       'new_spending_authorized_cents':0,'reserve_reallocated_cents':0,'classification_basis':'Explicit supplied current source attestation, not inferred from a category name'},
            'time_limits':days,'remaining_unknowns':current['remaining_unknowns'],'input_readiness':current['input_readiness'],
            'operational_release':False,'independent_reviews':0,'external_actions':0}


def record(root,run_id,intake,summary,schedule,claims,evidence_root,classifications):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run ID required')
    p=Path(root)/run_id;i={'intake':intake,'summary':summary,'schedule':schedule,'claims':claims,'classifications':classifications};r=prioritize(intake,summary,schedule,claims,evidence_root,classifications)
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=i:raise ValueError('Run immutable; use new ID')
        if read_seal(p/'RESULT.json')['body']!=r:raise ValueError('Replay differs')
        return r
    write_once(p/'INPUT.json',i);write_once(p/'RESULT.json',r);return r


def render_text(r):
    def money(v):return 'UNKNOWN' if v is None else '$'+format(v/100,',.2f')
    lines=['# SHAUN — Deadline and essential-funding priorities','','**First actions — proposed, not completed**','']+[f'{i+1}. {s}' for i,s in enumerate(r['first_actions'])]
    f=r['funding'];lines+=['',f"Accessible cash: **{money(f['available_cash_cents'])}**. Protected reserve: **{money(f['protected_reserve_cents'])}**.",f"Complete essential-funding total: **{money(f['essential_total_cents'])}**. No reserve reallocated; no new spending authorized.",'','## Known deadlines','']
    for o in r['deadline_queue']:lines.append(f"- {o['id']}: {o['due_at']} — {o['timing'].replace('_',' ').lower()}; {money(o['amount_cents'])}; essential: {o['essential'] if o['essential'] is not None else 'UNKNOWN'}; current bill evidence qualified: {o['qualified_current_evidence']}; {o['action']}")
    if not r['deadline_queue']:lines.append('No exact bill deadlines supplied. This does not mean nothing is due.')
    lines+=['','## Confirm before deferring','']
    groups={}
    for v in r['verification_queue']:groups.setdefault(v['id'],[]).append(v['need'])
    lines += [f"- **{identity.replace('_',' ').capitalize()}**: {'; '.join(needs)}" for identity,needs in groups.items()]
    lines+=['','## Travel dependencies — dates are plans, not bookings','']+[f"- {c['title']}: {c['start_date'] or 'DATE UNKNOWN'}; exact time {c['time_basis'].replace('_',' ').lower()}; cost {money(c['cost_cents'])}" for c in r['commitments']]
    lines+=['','## Protected time','', '| Day | Planned work | Protected buffer | Capacity |','|---|---:|---:|---:|']
    for d in r['time_limits']:lines.append(f"| {d['date']} | {d['planned_minutes']} min | {d['protected_buffer_minutes']} min | {d['capacity_minutes']} min |")
    lines+=['','Use existing cash/checkout/review blocks; no extra work time added. Unknown deadlines remain open. Current cash and independent review holds remain. No money moved.','']
    return '\n'.join(lines)
