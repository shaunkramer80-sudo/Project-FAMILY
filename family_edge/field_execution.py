"""FL311/313: explicit cash-location and evidence-strength decision packets.
Reuses the existing SHAY cash assessment/ranking; no inferred deposits or sales.
"""
from .shay_weekly import assess,cents
from .shay_weekly_portfolio import rank_opportunities
from .availability_guard import _bytes
from .domain import moment,digest

def reconcile_cash(packet,claims,evidence_root,as_of):
 if packet['as_of']!=as_of:raise ValueError('Exact cash review clock required')
 finance=assess(packet);seen=set();stakes=potential=0;rows=[]
 for c in claims:
  if c['id'] in seen:raise ValueError('Duplicate ticket claim')
  seen.add(c['id']);_bytes(evidence_root,c['source']['path'],c['source']['sha256'])
  if moment(c['source']['captured_at'])>moment(as_of):raise ValueError('Ticket evidence unavailable')
  if c['evidence_status']!='RETAINED_EXTRACTION_UNAUTHENTICATED' or c['current_settlement']!='UNKNOWN':raise ValueError('Old screenshot cannot establish current ticket state')
  cents(c['stake_cents']);cents(c['potential_return_cents']);stakes+=c['stake_cents'];potential+=c['potential_return_cents'];rows.append(c)
 return {'as_of':as_of,'finance':finance,'outside_accessible_cash_cents':finance['verified_attested_liquid_cash_cents'],'sportsbook_settled_cash_cents':None,'current_open_stake_cost_cents':None,'pending_withdrawals_cents':None,'restricted_balance_cents':None,'historical_ticket_claims':rows,'historical_claimed_stakes_cents':stakes,'historical_contingent_returns_cents':potential,'ticket_claims_added_to_cash_cents':0,'reported_book_balance_observation_at':None,'derived_remainder_from_3097_minus_stakes_cents':None,'cash_reconciled':finance['decision']=='PROCEED_TO_SHAUN_REVIEW','missing':['Current account/location snapshots','Pending postings and received deposit','Actual ticket acceptance/settlement/debits','Essential amounts/dates/reserve'],'external_actions':0}

def compare_routes(rows,source_ids,market_checks):
 ranked=rank_opportunities(rows,source_ids)
 for r in ranked:
  evidence=market_checks.get(r['id'],{'status':'NO_CURRENT_PUBLIC_MARKET_EVIDENCE'})
  r.update(market_check=evidence,current_open_paid_opportunity_verified=False,margin=None,price_fit_verified=False)
 return {'routes':ranked,'ranking_basis':'Qualitative existing evidence/time/cost/downside/fit; no expected-profit score','qualified_buyers':0,'receipts_booked_cents':0,'external_actions':0}
