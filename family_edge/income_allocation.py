"""Dated USER_REPORTED income allocation; personal share is not extra income.
Date-only expected receipts cannot create cash postings or bank timestamps.
"""
import copy
from datetime import date
from .domain import moment
from .shay_weekly import cents
from .funding_bridge import assess_bridge

AGGREGATE='retirement_disability_combined_monthly'
OVERLAP_KEYS={AGGREGATE,'retirement_disability_personal_share','retirement_disability_family_share','personal_retirement_disability_monthly'}


def amend_income_allocation(packet,allocation,as_of):
    fields={'economic_key','reported_monthly_gross_cents','reported_personal_share_cents','reported_day_of_month',
            'amex_reported_amount_cents','amex_amount_meaning','reported_at','source_id','source_reference'}
    if type(allocation) is not dict or set(allocation)!=fields:raise ValueError('Exact allocation schema required')
    a=allocation
    if a['economic_key']!=AGGREGATE:raise ValueError('Preserve the registered aggregate economic identity')
    for field in ['reported_monthly_gross_cents','reported_personal_share_cents','amex_reported_amount_cents']:cents(a[field])
    gross=a['reported_monthly_gross_cents'];personal=a['reported_personal_share_cents']
    if personal>gross:raise ValueError('Personal allocation exceeds aggregate income')
    if type(a['reported_day_of_month']) is not int or a['reported_day_of_month']!=1:raise ValueError('This amendment records reported first-of-month only')
    if a['amex_amount_meaning']!='UNKNOWN_BALANCE_VS_SPENDING_VS_CAPACITY':raise ValueError('Ambiguous AMEX meaning cannot be promoted')
    if moment(a['reported_at'])>moment(as_of) or moment(as_of)<moment(packet['as_of']):raise ValueError('Source/assessment chronology invalid')
    if type(a['source_id']) is not str or not a['source_id'] or type(a['source_reference']) is not str or not a['source_reference']:raise ValueError('Source identity/reference required')
    p=copy.deepcopy(packet)
    claims=[r for r in p['income_claims'] if r['economic_key']==AGGREGATE]
    if len(claims)!=1:raise ValueError('Exactly one existing aggregate income claim required')
    if any(r['economic_key'] in OVERLAP_KEYS-{AGGREGATE} for r in p['income_claims']):raise ValueError('Gross and allocated personal/family shares cannot be separate additive income claims')
    if any(s['id']==a['source_id'] for s in p['sources']):raise ValueError('New source identity required; do not reapply an amendment')
    p['sources'].append({'id':a['source_id'],'status':'USER_REPORTED','observed_at':a['reported_at'],'reference':a['source_reference']})
    row=claims[0]
    row.update(amount_cents=gross,source_id=a['source_id'],status='USER_REPORTED',due_at=None,
               settlement='USER_REPORTED_FIRST_OF_MONTH_GROSS;PERSONAL_ALLOCATION_SEPARATE;NO_VERIFIED_RECEIPT')
    # The card amount has no known meaning or payment date; never add an account,
    # spending capacity, loan balance or $2,000 obligation as though verified.
    oid='AMEX_PLATINUM_PAYMENT_UNKNOWN'
    if any(o['id']==oid for o in p['obligations']):raise ValueError('AMEX obligation already registered; append a reviewed revision')
    p['obligations'].append({'id':oid,'amount_cents':None,'due_at':None,'paid_ref':None,'source_id':a['source_id'],'status':'UNKNOWN'})
    p['as_of']=as_of
    bridge=assess_bridge(p,as_of,[],income_schedule_complete=False,reserve_overlap_cents=None)
    family=gross-personal
    months=[]
    for year,month in [(2026,11),(2026,12),(2027,1),(2027,2)]:
        months.append({'month':f'{year}-{month:02d}','reported_expected_date':date(year,month,1).isoformat(),
                       'date_precision':'DATE_ONLY_USER_REPORTED_EXPECTATION','actual_posting_at':None,
                       'gross_expected_cents':gross,'family_allocation_expected_cents':family,
                       'personal_expected_before_expenses_cents':personal,'source_id':a['source_id'],
                       'status':'USER_REPORTED_EXPECTED_NOT_RECEIVED','personal_surplus_after_expenses_cents':None,
                       'counts_as_current_cash':False})
    return {'version':'SHAY_INCOME_ALLOCATION_AMENDMENT02','as_of':as_of,'reported_at':a['reported_at'],
            'amended_packet':p,'aggregate_economic_key':AGGREGATE,'new_income_claims_added':0,
            'allocation':{'gross_reported_cents':gross,'personal_reported_cents':personal,'family_derived_cents':family,
                          'status':'USER_REPORTED_APPROXIMATE_GROSS;DERIVED_FAMILY_DIFFERENCE','family_deducted_from_gross_times':1,
                          'family_deducted_again_from_personal_times':0},
            'monthly_personal_expectations':months,'four_month_personal_expected_before_expenses_cents':personal*4,
            'four_month_personal_surplus_after_expenses_cents':None,
            'amex':{'reported_amount_cents':a['amex_reported_amount_cents'],'meaning':a['amex_amount_meaning'],
                    'balance_cents':None,'monthly_spending_cents':None,'available_credit_cents':None,'payment_due_cents':None,
                    'payment_due_at':None,'counted_as_cash':False,'status':'USER_REPORTED_AMOUNT_AMBIGUOUS'},
            'illustrative_only':{'condition':'IF the ambiguous AMEX amount were total monthly personal spending',
                                 'hypothetical_spending_cents':a['amex_reported_amount_cents'],
                                 'hypothetical_personal_monthly_net_cents':personal-a['amex_reported_amount_cents'],
                                 'is_actual_spending_or_surplus':False},
            'bridge':bridge,'available_cash_cents':bridge['finance']['verified_attested_liquid_cash_cents'],
            'actual_additional_funding_needed_cents':None,'actual_receipts_added':0,'financial_actions':0,'release':False,
            'limits':['No exact bank posting date/time or received payment supplied.','Expected personal allocation is before all personal expenses.',
                      'Other family support/debt obligations remain unreconciled; do not subtract the same allocation again.',
                      'The card amount is not an asset, cash, confirmed liability or a verified monthly spend.']}
