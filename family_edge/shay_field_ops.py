"""FL310: source-bound real-life decision over existing SHAY portfolio outputs.
This adds commitment/fact reconciliation; it does not implement money control.
"""
from pathlib import Path
from datetime import date
import hashlib
from .domain import digest,moment,identifier
from .availability_guard import _bytes
from .exact_market_replay import read_seal,write_once
from .shay_weekly import cents

FACT_KINDS={'AVAILABLE_CASH','EXPECTED_RECEIPT','RECURRING_CLAIM','PLANNING_ASSUMPTION','FUTURE_INTENTION','HISTORICAL_PAYMENT','HYPOTHETICAL_CAPITAL','KNOWN_UNKNOWN'}
STATUSES={'VERIFIED','USER_REPORTED','ASSUMED','UNKNOWN'}

def assess_field(portfolio,request,evidence_root):
 body=portfolio['body']
 if portfolio['sha256']!=digest(body) or request['portfolio_sha256']!=portfolio['sha256']:raise ValueError('Exact sealed portfolio required')
 if request['as_of']!=body['as_of']:raise ValueError('Portfolio and field clocks must match')
 at=moment(request['as_of']);identifier(request['id']);refs={}
 for r in request['source_refs']:
  if r['id'] in refs or r['status'] not in STATUSES or moment(r['captured_at'])>at:raise ValueError('Unique current source custody required')
  _bytes(evidence_root,r['path'],r['sha256']);refs[r['id']]=r
 facts=[];seen=set();economic=set()
 for f in request['facts']:
  if f['id'] in seen or f['kind'] not in FACT_KINDS or f['status'] not in STATUSES or f['source_id'] not in refs:raise ValueError('Explicit unique source-bound fact required')
  seen.add(f['id'])
  if f['status']=='VERIFIED' and refs[f['source_id']]['status']!='VERIFIED':raise ValueError('Retained user report cannot become verified money')
  if f['amount_cents'] is not None:cents(f['amount_cents'])
  if f['source_as_of'] is not None and moment(f['source_as_of'])>at:raise ValueError('Fact not yet available')
  if f['kind']=='RECURRING_CLAIM':
   if f['economic_key'] in economic:raise ValueError('Duplicate recurring income group')
   economic.add(f['economic_key'])
  facts.append(dict(f,added_to_available_cash=False))
 commitments=[];sequence_conflicts=[];ids={c['id'] for c in request['commitments']}
 if len(ids)!=len(request['commitments']):raise ValueError('Duplicate commitment')
 for c in request['commitments']:
  if c['source_id'] not in refs or c['status'] not in {'USER_REPORTED_PLAN','TARGET','UNKNOWN'}:raise ValueError('Source-bound plan status required')
  start=date.fromisoformat(c['start_date']) if c['start_date'] else None;end=date.fromisoformat(c['end_date']) if c['end_date'] else None
  if start and end and end<start:raise ValueError('Commitment dates reversed')
  if c['time_basis'] not in {'DATE_ONLY','UNKNOWN'}:raise ValueError('No inferred checkout or departure hour')
  if not set(c['depends_on'])<=ids:raise ValueError('Unknown commitment dependency')
  if c['cost_cents'] is not None:cents(c['cost_cents'])
  commitments.append(dict(c,booking_verified=False,time_confirmed=False,cost_status='UNKNOWN' if c['cost_cents'] is None else 'PLANNING_INPUT_NOT_QUOTE'))
 # Dependency cycles are not a usable schedule.
 pending=set(ids);done=set()
 while pending:
  ready={c['id'] for c in commitments if c['id'] in pending and set(c['depends_on'])<=done}
  if not ready:raise ValueError('Commitment dependency cycle')
  done|=ready;pending-=ready
 by={c['id']:c for c in commitments}
 for c in commitments:
  if not c['start_date']:continue
  for pid in c['depends_on']:
   parent=by[pid];prior_end=parent['end_date'] or parent['start_date']
   if prior_end and prior_end>c['start_date']:sequence_conflicts.append({'before':pid,'after':c['id'],'prior_end':prior_end,'next_start':c['start_date']})
 window=request['first_window'];minutes=sum(t['minutes'] for t in window['tasks'])
 if type(window['ceiling_minutes']) is not int or not 1<=window['ceiling_minutes']<=120 or minutes>window['ceiling_minutes']:raise ValueError('Bounded first action window required')
 task_ids=set()
 for t in window['tasks']:
  if t['id'] in task_ids or type(t['minutes']) is not int or t['minutes']<=0:raise ValueError('Unique positive effort tasks required')
  task_ids.add(t['id'])
  if t['cost_cents']!=0 or t['external_action'] is not False:raise ValueError('First window permits internal preparation only')
 finance=body['finance'];unknowns=[]
 if finance['verified_attested_liquid_cash_cents'] is None:unknowns.append('CURRENT_ACCESSIBLE_CASH_UNKNOWN')
 if not finance['obligations_total_complete']:unknowns.append('ESSENTIAL_OUTFLOWS_INCOMPLETE')
 if finance['reserve_cents'] is None:unknowns.append('PROTECTED_RESERVE_UNPRICED')
 checkout=next((c for c in commitments if c['id']=='CHECKOUT'),None)
 if checkout and not checkout['time_confirmed']:unknowns.append('CHECKOUT_HOUR_AND_ONWARD_STAY_UNCONFIRMED')
 if sequence_conflicts:unknowns.append('TRAVEL_SEQUENCE_CONFLICT')
 unknowns+=['NO_QUALIFIED_BUYER_OR_ACCEPTED_OFFER','INDEPENDENT_REVIEW_PENDING']
 return {'schema':'family.shay.field.result.v1','prepared_for':'SHAUN','as_of':request['as_of'],'question':request['question'],'portfolio_sha256':portfolio['sha256'],'source_pins':{k:v['sha256'] for k,v in refs.items()},'facts':facts,'commitments':commitments,'finance':finance,'first_window':dict(window,scheduled_minutes=minutes,human_tasks_completed=False,calendar_synced=False),'ranked_opportunities':body['ranked_opportunities'],'weekly_plan':body['weekly_plan'],'conditional_scenarios':body['scenarios'],'decision':'PROCEED_INTERNAL_PREPARATION_PAUSE_NEW_PAID_COMMITMENTS','travel_sequence_conflicts':sequence_conflicts,'next_action':('Resolve conflicting travel dates; ' if sequence_conflicts else '')+'Confirm checkout date/time ('+(checkout['start_date'] if checkout and checkout['start_date'] else 'UNKNOWN')+'), onward stay, current accessible cash, pending debits, next received deposit and essential bills; prepare the internal handoff before any paid route.','unknowns':unknowns,'essential_expenses_assumed_zero':False,'new_discretionary_commitment_limit_cents':0,'cash_authentication':'SUPPLIED_ATTESTATIONS_NOT_BANK_AUTH','source_capture_does_not_refresh_original_claim':True,'independent_review':'NOT_PERFORMED','operational_release':False,'external_actions':0,'named_agent_execution':False}

def implementation_pin():
 root=Path(__file__).parent
 return digest({n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in ['shay_field_ops.py','shay_weekly_portfolio.py','shay_weekly.py','revenue.py','sitrep.py','inside_out.py','storage.py','domain.py']})

def record_field(root,request,portfolio,evidence_root):
 identifier(request['id']);p=Path(root)/request['id'];bound={'request':request,'portfolio':portfolio,'implementation_pin':implementation_pin()}
 if p.exists():
  old=read_seal(p/'INPUT.json')
  if old['body']!=bound:raise ValueError('Immutable field run; create a new id')
  fresh=assess_field(portfolio,request,evidence_root);saved=read_seal(p/'RESULT.json')
  if saved['body']!=fresh:raise ValueError('Retained field decision does not reproduce')
  return saved
 result=assess_field(portfolio,request,evidence_root);p.mkdir(parents=True,exist_ok=False);write_once(p/'INPUT.json',bound);return write_once(p/'RESULT.json',result)
