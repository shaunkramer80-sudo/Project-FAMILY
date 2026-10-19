"""Source-bound weekly research -> exact-board and cash checks -> named next actions.
No price retrieval, forecasts, approvals or money control. Supplied attestations
remain attestations. Existing exact-market and cash engines own their checks.
"""
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from datetime import timedelta,date
from zoneinfo import ZoneInfo
import argparse,json,re,hashlib
from .domain import digest,moment,identifier
from .shay_weekly import assess as assess_cash,cents
from .exact_market_replay import ExactMarketReplay,write_once,read_seal

ACTIONS={
 'AVAILABILITY_NOT_SCREENED':'Complete the event-specific both-team and player-role review; do not publish this candidate as a primary.',
 'MATERIAL_CONTEXT_REVIEW_REQUIRED':'Review the source-backed availability finding and rerun the affected model; preserve the old forecast.',
 'EXACT_QUOTE_MISSING':'Find the exact named market in the book; retain price, quote time, terms and source bytes.',
 'MARKET_BINDING_MISSING':'Bind the exact offered contract to this frozen candidate; do not silently replace the line.',
 'MODEL_REFRESH_REQUIRED':'Run and retain a fresh eligible forecast; old form is an assumption.',
 'CASH_UNKNOWN':'Reconcile settled account balances, obligations and reserve in the existing SHAY ledger.',
 'OUTSIDE_RESERVE_UNVERIFIED':'Verify the $70 outside reserve without counting pending withdrawals.',
 'ACCOUNT_REVIEW_REQUIRED':'Check account access, current limits, existing tickets, debits and withdrawals.',
 'INDEPENDENT_RELEASE_PENDING':'Submit the evidence packet for the existing independent release process.',
}
def amount(v):
 if type(v) not in (int,float,str):raise ValueError('Numeric USD amount required')
 q=Decimal(str(v))*100
 if not q.is_finite() or q<0 or q!=q.to_integral_value():raise ValueError('Nonnegative exact USD cents required')
 return int(q)
def plan_rows(data):
 out=[]
 days=data['days']
 if len(days)!=7 or any(date.fromisoformat(b['date'])-date.fromisoformat(a['date'])!=timedelta(days=1) for a,b in zip(days,days[1:])):raise ValueError('Seven consecutive dates required')
 if sum(amount(d['daily_total_ceiling_usd']) for d in days)!=3000:raise ValueError('Preserve 30 USD weekly ceiling')
 for day in data['days']:
  alloc={a['selection']:a for a in day['allocations']}
  if len(alloc)!=len(day['allocations']):raise ValueError('Duplicate daily allocation')
  total=sum(amount(a['stake_ceiling_usd']) for a in day['allocations'])+amount((day.get('seven_leg_panel') or {}).get('stake_ceiling_usd',0))
  if total>amount(day['daily_total_ceiling_usd']):raise ValueError('Daily allocations exceed cap')
  ids=list(alloc)+day.get('additional_watch_ids',[])
  if day.get('seven_leg_panel'):ids+=day['seven_leg_panel']['legs']
  for i in dict.fromkeys(ids):
   s=data['selections'][i]
   if moment(s['starts_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()!=day['date']:raise ValueError('Candidate not on local day')
   out.append({'day':day['day'],'date':day['date'],'candidate_id':i,'event':s['event'],'selection':s['selection'],'starts_at':s['starts_at'],'league':s['league'],'candidate_sha256':digest(s),'research_probability':s.get('p_research'),'historical_hits':s.get('historical_hits'),'historical_n':s.get('historical_n'),'conditional_single_ceiling_cents':amount(alloc[i]['stake_ceiling_usd']) if i in alloc else 0,'role':'CONDITIONAL_SINGLE' if i in alloc else 'WATCH_OR_UNPRICED_COMBINATION_LEG','source':s.get('source'),'daily_cap_cents':amount(day['daily_total_ceiling_usd'])})
 return out

def contract_matches(selection,contract):
 # Normalize only explicit threshold text; settlement/period still require source review.
 text=selection.lower()
 m=re.search(r'\b(over|under)\s+(\d+(?:\.\d+)?)',text)
 if m and contract['line'] is None:return False
 if m:return contract['family']=='game_total' and contract['participant']=='game' and contract['stat']=='total' and contract['side'].lower()==m[1] and Decimal(str(contract['line']))==Decimal(m[2])
 m=re.fullmatch(r'(.+?) (\d+(?:\.\d+)?)\+ (passing yards|rushing yards|receiving yards|receptions)',text)
 if m:
  if contract['line'] is None:return False
  stats={'passing yards':'passing_yards','rushing yards':'rushing_yards','receiving yards':'receiving_yards','receptions':'receptions'}
  return contract['family']=='player_prop' and contract['participant'].lower()==m[1] and contract['stat']==stats[m[3]] and contract['side'].lower()=='at_least' and Decimal(str(contract['line']))==Decimal(m[2])
 if text.endswith(' moneyline'):return contract['family']=='moneyline' and contract['participant'].lower()==text[:-10].strip() and contract['stat']=='winner' and contract['line'] is None
 return False

def price_math(probability,decimal_odds,stake_cents,fee_cents=0):
 """Binary no-push illustration. Not EV validation; no correlation assumptions."""
 cents(stake_cents);cents(fee_cents)
 if type(decimal_odds) not in (int,float) or (probability is not None and type(probability) not in (int,float)):raise ValueError('Numeric probability/price required')
 o=Decimal(str(decimal_odds))
 if not o.is_finite() or o<=1 or stake_cents<=0:raise ValueError('Positive stake and decimal odds >1 required')
 gross=int((Decimal(stake_cents)*o).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
 r={'scope':'BINARY_NO_PUSH_CONDITIONAL_ARITHMETIC','gross_return_if_win_cents':gross,'net_if_win_cents':gross-stake_cents-fee_cents,'net_if_loss_cents':-stake_cents-fee_cents,'break_even_probability':float((Decimal(stake_cents)+fee_cents)/(Decimal(stake_cents)*o)),'research_expected_net_cents':None,'validated_value':False}
 if probability is not None:
  q=Decimal(str(probability))
  if not q.is_finite() or not 0<=q<=1:raise ValueError('Finite probability in [0,1] required')
  r['research_expected_net_cents']=float(q*Decimal(stake_cents)*o-stake_cents-fee_cents)
 return r

def assess(data,packet,root,evidence_root):
 at=moment(packet['as_of']);lane=packet['lane']
 if lane not in {'RECORDED_RESEARCH','SYNTHETIC_TEST'}:raise ValueError('Separate explicit evidence lane required')
 if moment(data['prepared_at'])>at:raise ValueError('Baseline was not available at decision time')
 if packet['baseline_sha256']!=digest(data):raise ValueError('Wrong baseline version')
 # Local imports avoid the shared-contract module cycle. Admission is mandatory here.
 from .weekly_admission import screen
 from .decision_context import overlay
 from .event_role_context import assess_roles,apply_roles
 rows=plan_rows(data);ids={x['candidate_id'] for x in rows}
 context=overlay(data,packet.get('context_observations',[]),packet['as_of'],evidence_root)
 context=apply_roles(data,context,assess_roles(data,packet.get('event_role_reviews',[]),packet['as_of'],evidence_root))
 admission=screen(data,packet.get('availability_reviews',{}),packet['as_of'],evidence_root,context['rows'])
 admission_by={r['candidate_id']:r for r in admission['candidate_rows']}
 bindings=packet.get('bindings',[])
 if len({x['candidate_id'] for x in bindings})!=len(bindings):raise ValueError('Duplicate candidate binding')
 if any(x['candidate_id'] not in ids for x in bindings):raise ValueError('Unknown candidate')
 by={x['candidate_id']:x for x in bindings}
 board=packet.get('board');offers={};inspection=None
 if board is not None:
  # Synthetic test evidence never clears the recorded lane.
  mode='EXACT_OFFER' if lane=='RECORDED_RESEARCH' else 'SYNTHETIC_RESEARCH'
  inspection=ExactMarketReplay(root,evidence_root).inspect(board,packet['as_of'],mode)
  offers={o['offer_id']:o for o in board['offers']}
 cash=None
 if packet.get('cash_packet') is not None:
  if packet['cash_packet']['as_of']!=packet['as_of']:raise ValueError('Cash and decision clocks must match')
  cash=assess_cash(packet['cash_packet'])
 outside=packet.get('outside_account_ids',[])
 if not isinstance(outside,list) or len(set(outside))!=len(outside):raise ValueError('Unique outside account ids required')
 reserve_ok=False
 if cash is not None:
  accounts={a['id']:a for a in packet['cash_packet']['accounts']}
  if any(i not in accounts for i in outside):raise ValueError('Unknown outside account')
  reserve_ok=sum(cash['account_reconciliation'].get(i,0) for i in outside)>=7000 and cash['decision']=='PROCEED_TO_SHAUN_REVIEW'
 platform=packet.get('platform',{})
 platform_ok=platform.get('status')=='NORMAL' and platform.get('existing_exposure_reconciled') is True
 try:platform_ok=platform_ok and 0<=(at-moment(platform['checked_at'])).total_seconds()<=900 and bool(platform.get('source_reference'))
 except (ValueError,KeyError,TypeError):platform_ok=False
 for r in rows:
  eligibility=admission_by[r['candidate_id']]
  event_id=data['selections'][r['candidate_id']]['event_id']
  findings=[{'observation_id':o['id'],'participant':o['participant'],'reported_status':o['status'],'direct_to_candidate':r['candidate_id'] in o['candidate_ids'],'observed_at':o['observed_at'],'source_url':o['source'].get('url'),'source_sha256':o['source']['sha256'],'source_captured_at':o['source']['captured_at'],'locator':o['locator']} for o in packet.get('context_observations',[]) if o['event_id']==event_id]
  role_row=next(x for x in context['rows'] if x['candidate_id']==r['candidate_id'])
  findings+=role_row['team_role_findings']
  why=[];o=None;b=by.get(r['candidate_id']);math=None
  if not eligibility['may_appear_as_primary_on_availability_grounds_only']:why.append('AVAILABILITY_NOT_SCREENED')
  if eligibility['context_status'] in {'HOLD_PARTICIPATION','REVIEW_SAME_EVENT_DEPENDENCIES'}:why.append('MATERIAL_CONTEXT_REVIEW_REQUIRED')
  if at>=moment(r['starts_at']):why.append('EVENT_STARTED')
  if b is None:why+=['EXACT_QUOTE_MISSING','MARKET_BINDING_MISSING']
  else:
   if b.get('candidate_sha256')!=r['candidate_sha256']:raise ValueError('Candidate changed under quote binding')
   o=offers.get(b.get('offer_id'))
   if o is None:why.append('EXACT_QUOTE_MISSING')
   else:
    contract=o['contract']
    if b.get('contract_sha256')!=digest(contract) or contract['event_id']!=data['selections'][r['candidate_id']]['event_id'] or contract['league']!=r['league'] or o['starts_at']!=r['starts_at']:raise ValueError('Exact contract/event/start binding mismatch')
    # A human must bind side/stat/threshold; a matching event alone is not sufficient.
    if not contract_matches(r['selection'],contract):raise ValueError('Offered line/stat/participant differs from named candidate')
    if b.get('selection_text')!=r['selection'] or b.get('terms_reviewed') is not True or not b.get('source_reference') or contract['period']=='UNKNOWN' or contract['settlement']=='UNKNOWN':why.append('MARKET_BINDING_MISSING')
    if o['offer_id'] not in inspection['eligible_ids']:why.append('EXACT_BOARD_HOLD')
    if r['conditional_single_ceiling_cents']:
     fee=b.get('ticket_fee_cents',0);cents(fee)
     # Gross ceiling includes fees; the candidate's limit never expands.
     stake=max(0,r['conditional_single_ceiling_cents']-fee)
     if stake:math=price_math(r['research_probability'],o['decimal_odds'],stake,fee)
     else:why.append('FEES_EXHAUST_ALLOCATION')
    if o['decimal_odds']<1.5:why.append('BELOW_PROPOSED_PRICE_LIMIT')
  why.append('MODEL_REFRESH_REQUIRED') # This adapter cannot invent or approve a new model run.
  if cash is None or cash['decision']!='PROCEED_TO_SHAUN_REVIEW':why.append('CASH_UNKNOWN')
  if not reserve_ok:why.append('OUTSIDE_RESERVE_UNVERIFIED')
  if not platform_ok:why.append('ACCOUNT_REVIEW_REQUIRED')
  why.append('INDEPENDENT_RELEASE_PENDING')
  r.update({'event_role_context_sha256':role_row['event_role_context_sha256'],'context_findings':findings,'availability_status':eligibility['availability_status'],'availability_reasons':eligibility['availability_reasons'],'context_status':eligibility['context_status'],'may_appear_as_primary_on_availability_grounds_only':eligibility['may_appear_as_primary_on_availability_grounds_only'],'decision':'HOLD_RESEARCH_ONLY','reasons':why,'next_action':ACTIONS.get(why[0],'Review '+why[0]+'; retain original candidate.'),'offered_decimal_odds':o['decimal_odds'] if o and o['offer_id'] in inspection['eligible_ids'] else None,'retained_quote_decimal_odds':o['decimal_odds'] if o else None,'quote_status':'ELIGIBLE_SNAPSHOT_ONLY' if o and o['offer_id'] in inspection['eligible_ids'] else 'HELD_SNAPSHOT' if o else 'MISSING','conditional_price_arithmetic':math,'actual_stake_cents':0,'operational_release':False})
 return {'schema':'family.weekly.decision.bridge.v1','as_of':packet['as_of'],'lane':lane,'baseline_sha256':digest(data),'candidate_rows':rows,'availability_admission':admission,'context_overlay':context,'actionable_recommendations':[],'exact_board_assessment':inspection,'cash_assessment':cash,'outside_reserve_supported_by_supplied_attestations':reserve_ok,'platform_supported_by_supplied_attestations':platform_ok,'attestation_scope':'Not bank authentication or independent verification','new_gross_weekly_risk_cap_cents':3000,'operational_release':False,'external_actions':0}

def implementation_hash():
 parent=Path(__file__).parent
 return digest({str(path.relative_to(parent)):hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(parent.rglob('*.py')) if '__pycache__' not in path.parts})

def record(data,packet,root,evidence_root,run_id):
 identifier(run_id);path=Path(root)/run_id;bound={'baseline':data,'packet':packet,'implementation_hash':implementation_hash()};h=digest(bound)
 if path.exists():
  old=read_seal(path/'INPUT.json')
  if old['sha256']!=h:raise ValueError('Immutable run; use a new id')
  return read_seal(path/'RESULT.json')
 result=assess(data,packet,root,evidence_root)
 path.mkdir(parents=True,exist_ok=False)
 write_once(path/'INPUT.json',bound)
 return write_once(path/'RESULT.json',result)

def main():
 a=argparse.ArgumentParser();a.add_argument('--data',required=True);a.add_argument('--packet',required=True);a.add_argument('--root',required=True);a.add_argument('--evidence-root',required=True);a.add_argument('--run-id',required=True);x=a.parse_args()
 print(json.dumps(record(json.loads(Path(x.data).read_text()),json.loads(Path(x.packet).read_text()),x.root,x.evidence_root,x.run_id),indent=2))
if __name__=='__main__':main()
