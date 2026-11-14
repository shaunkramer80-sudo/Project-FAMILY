"""FL329: connect existing decision checks, never place/authorize a wager."""
from pathlib import Path
from .domain import digest,moment
from .shay_weekly import cents
from .weekly_decision_bridge import assess as weekly_assess
from .release_gate import ticket_check
from .exact_market_replay import write_once,read_seal

BALANCES=('outside_accessible_cents','sportsbook_settled_cents','open_stake_cost_cents','pending_withdrawals_cents','restricted_balance_cents')

def _legacy_risk_envelope(data,risk):
    if set(risk)!={'balances','new_week_cost_already_incurred_cents','incurred_by_date_cents','principal_already_funded_cents','proposed_costs','account_status','limits_current'}:raise ValueError('Complete risk envelope required')
    if set(risk['balances'])!=set(BALANCES):raise ValueError('Five separate cash locations required')
    reasons=[];totals={d['date']:0 for d in data['days']};caps={d['date']:int(round(d['daily_total_ceiling_usd']*100)) for d in data['days']};seen=set()
    for key,v in risk['balances'].items():
        if v is not None:cents(v)
        else:reasons.append('UNKNOWN_'+key.upper())
    for key in ['new_week_cost_already_incurred_cents','principal_already_funded_cents']:
        if risk[key] is None:reasons.append('UNKNOWN_'+key.upper())
        else:cents(risk[key])
    incurred_by_day=risk['incurred_by_date_cents']
    if set(incurred_by_day)!=set(totals):raise ValueError('Complete daily incurred-cost inventory required')
    for day,v in incurred_by_day.items():
        if v is None:reasons.append('UNKNOWN_INCURRED_COST_'+day)
        else:cents(v)
    if all(v is not None for v in incurred_by_day.values()) and risk['new_week_cost_already_incurred_cents'] is not None and sum(incurred_by_day.values())!=risk['new_week_cost_already_incurred_cents']:raise ValueError('Daily and weekly incurred costs disagree')
    for row in risk['proposed_costs']:
        if set(row)!={'id','date','stake_cents','fee_cents'}:raise ValueError('Explicit stake and fees required')
        if row['id'] in seen or row['date'] not in totals:raise ValueError('Unique costs on planned dates required')
        seen.add(row['id']);cents(row['stake_cents']);cents(row['fee_cents']);totals[row['date']]+=row['stake_cents']+row['fee_cents']
    if any(totals[d]+(incurred_by_day[d] or 0)>caps[d] for d in totals):reasons.append('DAILY_GROSS_CAP_EXCEEDED')
    proposed=sum(totals.values());incurred=risk['new_week_cost_already_incurred_cents'];funded=risk['principal_already_funded_cents']
    if incurred is not None and incurred+proposed>3000:reasons.append('WEEKLY_GROSS_CAP_EXCEEDED')
    if funded is not None and funded>3000:reasons.append('PRINCIPAL_FUNDING_CAP_EXCEEDED')
    if risk['balances']['outside_accessible_cents'] is not None and risk['balances']['outside_accessible_cents']<7000:reasons.append('OUTSIDE_RESERVE_BELOW_TARGET')
    book=[risk['balances'][k] for k in BALANCES if k!='outside_accessible_cents']
    book_exposure=sum(book) if all(v is not None for v in book) else None
    if book_exposure is not None and book_exposure>3000:reasons.append('BOOK_EXPOSURE_ABOVE_CAP')
    if risk['account_status']!='NORMAL' or risk['limits_current'] is not True:reasons.append('ACCOUNT_OR_LIMITS_HOLD')
    return dict(reasons=reasons,proposed_gross_cost_cents=proposed,by_day=totals,book_claims_exposure_cents=book_exposure,pending_withdrawals_are_outside_cash=False,refunds_or_wins_increase_cap=False,proposed_funding_authorized=False,actual_new_stake_cents=0,release=False)

def _legacy_rehearse(data,packet,root,evidence_root):
    if packet['lane'] not in {'RECORDED_RESEARCH','SYNTHETIC_TEST'}:raise ValueError('Explicit lane required')
    result=weekly_assess(data,packet['decision'],root,evidence_root)
    if packet['decision']['as_of']!=packet['as_of'] or packet['decision']['lane']!=packet['lane']:raise ValueError('Integrated clocks/lanes must match')
    risk=_legacy_risk_envelope(data,packet['risk'])
    for row in packet['research_inputs']:
        if set(row)!={'id','status','source_sha256','selection_adjustment'}:raise ValueError('Exact research sidecar summary required')
        if row['selection_adjustment'] is not None:raise ValueError('Unvalidated research cannot change selection')
        if row['status']!='HOLD_RESEARCH_ONLY' or not row['source_sha256']:raise ValueError('Research sidecars remain on HOLD')
    tickets=[]
    for panel in packet['ticket_panels']:
        if set(panel)!={'id','selection_ids','joint'} or len(set(panel['selection_ids']))!=len(panel['selection_ids']):raise ValueError('Distinct explicit ticket legs required')
        legs=[]
        for sid in panel['selection_ids']:
            if sid not in data['selections']:raise ValueError('Unknown leg')
            s=data['selections'][sid]
            legs.append(dict(selection_id=sid,validated_probability=s.get('calibrated_probability'),assessment={'status':'HOLD'},contract={'event_id':s['event_id'],'league':s['league'],'starts_at':s['starts_at']}))
        ticket=ticket_check(legs,panel['joint'],as_of=packet['as_of'],evidence_root=evidence_root)
        groups={}
        for sid in panel['selection_ids']:groups.setdefault(data['selections'][sid]['event_id'],[]).append(sid)
        tickets.append(dict(id=panel['id'],leg_ids=panel['selection_ids'],assessment=ticket,shared_event_groups=[v for v in groups.values() if len(v)>1],joint_probability=None,payout=None,release=False))
    reasons=list(risk['reasons'])
    if not result['outside_reserve_supported_by_supplied_attestations']:reasons.append('OUTSIDE_RESERVE_UNVERIFIED')
    if result['cash_assessment'] is None or result['cash_assessment']['decision']!='PROCEED_TO_SHAUN_REVIEW':reasons.append('CASH_ESSENTIALS_RESERVE_HOLD')
    if any(r['reasons'] for r in result['candidate_rows']):reasons.append('CANDIDATE_EVIDENCE_FORECAST_PRICE_OR_RELEASE_HOLD')
    if any(t['assessment']['status']=='HOLD' for t in tickets):reasons.append('PARLAY_HOLD')
    reasons.append('INDEPENDENT_CONTROLS_AND_SHAUN_AUTHORIZATION_PENDING')
    return dict(as_of=packet['as_of'],lane=packet['lane'],baseline_sha256=digest(data),weekly=result,risk=risk,tickets=tickets,research_inputs=packet['research_inputs'],reasons=list(dict.fromkeys(reasons)),status='HOLD_REHEARSAL_COMPLETED',current_cash_verified=False,actual_new_stake_cents=0,external_actions=0,cash_credited_cents=0,validated_improvements=0,operational_release=False,previous_full_system_failure_overturned=False)

def _legacy_record(root,run_id,data,packet,evidence_root):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run ID required')
    p=Path(root)/run_id;inputs={'data':data,'packet':packet};result=_legacy_rehearse(data,packet,root,evidence_root)
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=inputs or read_seal(p/'RESULT.json')['body']!=result:raise ValueError('Immutable integrated run changed')
        return result
    write_once(p/'INPUT.json',inputs);write_once(p/'RESULT.json',result);return result

# Canonical public entrypoints enforce the FL329.1 registered contract.
def risk_envelope(data,risk):
    from .integration_repair import risk_envelope as checked
    return checked(data,risk)

def rehearse(data,packet,root,evidence_root):
    from .integration_repair import rehearse as checked
    return checked(data,packet,root,evidence_root)

def record(root,run_id,data,packet,evidence_root):
    from .integration_repair import record as checked
    return checked(root,run_id,data,packet,evidence_root)
