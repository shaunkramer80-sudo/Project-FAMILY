"""SHAY priorityone: dated funding bridge; expected money is never cash.
Uses existing weekly reconciliation. No banking, buying, selling or outreach.
"""
from datetime import datetime,date,timedelta
from zoneinfo import ZoneInfo
import copy
from .shay_weekly import assess,cents
from .domain import moment

LOCAL=ZoneInfo('America/New_York')
START=date(2026,10,19);END=date(2027,2,28)

def truck_alternative(mode,payoff_cents,net_bid_cents,carry_cents,carry_scope):
    if mode not in ('SELL','KEEP','PAYOFF_AND_KEEP'):raise ValueError('Select exactly one mutually exclusive truck alternative')
    if carry_scope not in ('INCREMENTAL_TO_OBLIGATION_LEDGER','UNKNOWN'):raise ValueError('Explicit carry/ledger scope required')
    for value in (payoff_cents,net_bid_cents,carry_cents):
        if value is not None:cents(value)
    cost=None;negative_equity=None
    if mode=='SELL' and payoff_cents is not None and net_bid_cents is not None:negative_equity=max(0,payoff_cents-net_bid_cents)
    if carry_scope=='INCREMENTAL_TO_OBLIGATION_LEDGER' and carry_cents is not None:
        if mode=='KEEP':cost=carry_cents
        elif mode=='SELL' and negative_equity is not None:cost=negative_equity+carry_cents
        elif mode=='PAYOFF_AND_KEEP' and payoff_cents is not None:cost=payoff_cents+carry_cents
    return {'alternative':mode,'incremental_horizon_cost_cents':cost,'negative_equity_cents':negative_equity,
            'mutually_exclusive':True,'carry_scope':carry_scope,'positive_sale_equity_counted_as_cash':False}


def sensitivity(gross_target_cents=2618800):
    cents(gross_target_cents)
    return {'status':'ILLUSTRATIVE_ONLY_NOT_EXPECTED_RECEIPTS','opening_scenario_cash_cents':0,'deposit_count_by_Jan31':4,
            'scenarios':[{'scenario_surplus_per_deposit_cents':s,'scenario_cumulative_four_deposits_cents':s*4,
                          'scenario_gap_cents':max(0,gross_target_cents-s*4)} for s in [0,100000,200000,300000,400000]],
            'adverse':'Zero receipts; no borrowed, wager or unsigned buyer cash.',
            'timing_warning':'Four surplus deposits byJan31 is an illustration, not actual deposit dates; cannot fund an earlier deadline before receipt.'}


def assess_bridge(packet,as_of,scheduled_receipts,*,income_schedule_complete=False,truck=None,reserve_overlap_cents=None):
    """Protect throughFeb28; monthly expected schedules remain a separate lane."""
    if type(income_schedule_complete) is not bool:raise ValueError('Schedule completeness must be explicit')
    p=copy.deepcopy(packet)
    if moment(as_of)<moment(p['as_of']):raise ValueError('Assessment cannot move backward')
    original_as_of=p['as_of'];p['as_of']=as_of;p['protect_through']='2027-02-28T23:59:59-05:00'
    finance=assess(p);sources={s['id']:s for s in p['sources']};claims={r['economic_key'] for r in p['income_claims']}
    at=moment(as_of);received_keys=set()
    for t in p['transactions']:
        key=t.get('economic_receipt_key')
        if key:
            if key in received_keys:raise ValueError('Duplicate economic receipt in cash ledger')
            received_keys.add(key)
    seen=set();schedule=[];unknown_receipts=[]
    if type(scheduled_receipts) is not list:raise ValueError('Explicit expected schedule list required')
    for r in scheduled_receipts:
        if type(r) is not dict or set(r)!={'id','economic_receipt_key','income_key','amount_cents','due_at','status','source_id'}:raise ValueError('Exact dated schedule schema required')
        if type(r['id']) is not str or not r['id'].strip() or type(r['economic_receipt_key']) is not str or not r['economic_receipt_key'].strip():raise ValueError('Named receipt and economic identity required')
        if r['economic_receipt_key'] in seen or r['economic_receipt_key'] in received_keys:raise ValueError('Duplicate economic income receipt')
        seen.add(r['economic_receipt_key'])
        if r['income_key'] not in claims or r['source_id'] not in sources:raise ValueError('Schedule needs existing income and source identity')
        if r['status'] not in ('EXPECTED','UNKNOWN'):raise ValueError('Schedule cannot declare received money')
        if r['amount_cents'] is not None:cents(r['amount_cents'])
        if r['due_at'] is not None:moment(r['due_at'])
        if r['status']!='EXPECTED' or r['amount_cents'] is None or r['due_at'] is None or sources[r['source_id']]['status']=='UNKNOWN':unknown_receipts.append(r['id']);continue
        if moment(r['due_at'])<=at:unknown_receipts.append(r['id']+':OVERDUE_NOT_RECEIVED');continue
        schedule.append(r)
    unknown_obs=[o['id'] for o in p['obligations'] if o['paid_ref'] is None and (o['status']!='VERIFIED' or o['amount_cents'] is None or o['due_at'] is None)]
    complete=(finance['verified_attested_liquid_cash_cents'] is not None and p['accounts_complete'] is True and finance['obligations_total_complete'] and finance['reserve_cents'] is not None and not finance['pending_debits_cents'] and not finance['stale_accounts'] and not any(x in finance['issues'] for x in ['LIQUID_ACCOUNT_UNRECONCILED','UNVERIFIED_POSTING']))
    # Any unverified posting blocks exact reconciled funding, including suffixed issue IDs.
    if any(x.startswith('UNVERIFIED_POSTING_') for x in finance['issues']):complete=False
    confirmed_funding=max(0,finance['planning_headroom_cents']) if complete else None
    if reserve_overlap_cents is not None:
        cents(reserve_overlap_cents)
        if finance['reserve_cents'] is None or reserve_overlap_cents>min(finance['reserve_cents'],500000):raise ValueError('Overlap cannot exceed actual protected reserve or scenario arrival reserve')
    months=[];cumulative_due=0;cumulative_expected=0
    bounds=[(date(2026,10,19),date(2026,11,1)),(date(2026,11,1),date(2026,12,1)),(date(2026,12,1),date(2027,1,1)),(date(2027,1,1),date(2027,2,1)),(date(2027,2,1),date(2027,3,1))]
    cash=finance['verified_attested_liquid_cash_cents'];reserve=finance['reserve_cents']
    overdue=sum(o['amount_cents'] for o in p['obligations'] if o['paid_ref'] is None and o['status']=='VERIFIED' and o['amount_cents'] is not None and o['due_at'] is not None and moment(o['due_at']).astimezone(LOCAL).date()<START)
    cumulative_due=overdue
    for lo,hi in bounds:
        due=sum(o['amount_cents'] for o in p['obligations'] if o['paid_ref'] is None and o['status']=='VERIFIED' and o['amount_cents'] is not None and o['due_at'] is not None and lo<=moment(o['due_at']).astimezone(LOCAL).date()<hi)
        expected=sum(r['amount_cents'] for r in schedule if lo<=moment(r['due_at']).astimezone(LOCAL).date()<hi)
        cumulative_due+=due;cumulative_expected+=expected
        no_expected=cash-cumulative_due-reserve if complete else None
        conditional=no_expected+cumulative_expected if no_expected is not None and income_schedule_complete and not unknown_receipts else None
        months.append({'month':lo.strftime('%Y-%m'),'period_start':lo.isoformat(),'period_end_exclusive':hi.isoformat(),
                       'known_unpaid_due_cents':due,'known_expected_receipts_cents':expected,
                       'cash_after_known_obligations_and_one_reserve_excluding_expected_cents':no_expected,
                       'conditional_cash_if_all_expected_receipts_arrive_cents':conditional,
                       'actual_future_cash_balance_cents':None,'unknown_obligations':unknown_obs,
                       'expected_receipts_are_current_cash':False})
    if truck is None:truck={m:{'payoff_cents':None,'net_bid_cents':None,'carry_cents':None,'carry_scope':'UNKNOWN'} for m in ['SELL','KEEP','PAYOFF_AND_KEEP']}
    if set(truck)!={'SELL','KEEP','PAYOFF_AND_KEEP'}:raise ValueError('Three separate mutually exclusive alternatives required')
    alternatives=[]
    for mode,args in truck.items():
        if set(args)!={'payoff_cents','net_bid_cents','carry_cents','carry_scope'}:raise ValueError('Exact truck alternative input required')
        alt=truck_alternative(mode,**args);cost=alt['incremental_horizon_cost_cents']
        gross=1618800+cost if cost is not None else None
        gap=max(0,gross-reserve_overlap_cents-finance['planning_headroom_cents']) if gross is not None and reserve_overlap_cents is not None and confirmed_funding is not None else None
        alternatives.append({**alt,'scenario_gross_target_cents':gross,'scenario_additional_funding_gap_cents':gap,'actual_additional_funding_gap_cents':None,'goals_status':'SCENARIO_NOT_EXECUTABLE_QUOTES'})
    return {'schema':'family.funding.bridge.v1','as_of':as_of,'retained_packet_as_of':original_as_of,'period_start':'2026-10-19','protect_through':p['protect_through'],
            'finance':finance,'confirmed_available_funding_cents':confirmed_funding,
            'existing_essential_and_reserve_shortfall_cents':max(0,-finance['planning_headroom_cents']) if complete else None,'monthly_calendar':months,
            'expected_schedule_complete':income_schedule_complete,'unknown_expected_receipts':unknown_receipts,
            'retained_income_claims_not_scheduled':[{**r,'counted_as_cash':False} for r in p['income_claims']],
            'truck_alternatives':alternatives,'alternatives_must_not_be_summed':True,
            'reserve_overlap_cents':reserve_overlap_cents,'reserve_rule':'Reserve deducted once from available cash; documented overlap subtracted once from goal before gap.',
            'working_gross_illustration':{'colorado_cents':198800,'philippines_cents':1420000,'assumed_truck_exit_cents':1000000,'total_cents':2618800,'status':'SOURCE_LABELLED_SCENARIO_NOT_ADDITIONAL_GAP','source':'INITIAL_CONVERGENCE.json / commander bulletin2026-10-18'},
            'sensitivity':sensitivity(),'actual_additional_funding_needed_cents':None,'source_refresh_promotes_status':False,
            'financial_actions':0,'named_human_execution':False,'release':False}
