"""FL316–319: bounded rehearsal, usable weekly projection and honest closeout.
All reviews remain pending; partial internal work is proposed, never completed.
"""
import copy
from pathlib import Path
from .domain import digest,moment
from .shay_weekly import assess
from .shay_weekly_portfolio import allocate_week
from .review_loop import review_loop
from .exact_market_replay import read_seal,write_once
from .availability_guard import _bytes

def adaptive_brief(schedule,cash):
 tasks=[];changes=[]
 for day in schedule['daily']:
  left=max(0,day['total_capacity_minutes']-day['buffer_minutes'])
  for original in sorted(day['tasks'],key=lambda t:(t['priority'],t['id'])):
   task={k:v for k,v in original.items() if k!='status'};minutes=min(left,task['minutes'])
   if task['external_action'] or task['cost_cents']:minutes=0
   if minutes and minutes!=task['minutes']:
    changes.append({'task':task['id'],'old_minutes':task['minutes'],'new_proposed_minutes':minutes,'remaining_minutes':task['minutes']-minutes,'reason':'Partial internal work block fits buffer; full original task not claimed complete'})
    task['basis']+='; revised partial internal block, remaining effort deferred'
   elif not minutes:changes.append({'task':task['id'],'old_minutes':task['minutes'],'new_proposed_minutes':0,'remaining_minutes':task['minutes'],'reason':'No available internal capacity; defer'})
   if minutes:task['minutes']=minutes;tasks.append(task);left-=minutes
 capacities=[max(0,d['total_capacity_minutes']-d['buffer_minutes']) for d in schedule['daily']]
 plan=allocate_week(schedule['daily'][0]['date'],tasks,capacities);pages=[]
 pages.append({'page':1,'kind':'WEEKLY_OVERVIEW','prepared_for':'SHAUN','priorities':['Confirm checkout/onward stay and essential funding','Review the created internal process/handoff pilot','Preserve travel/family and consent-based service commitments'],'cash':cash['outside_accessible_cash_cents'],'new_discretionary_spend_cents':0,'essential_costs':None,'status':'PROPOSED_PLAN_NOT_CALENDAR_OR_RELEASE','planned_minutes':plan['total_minutes'],'change_count':len(changes)})
 for old,new in zip(schedule['daily'],plan['days']):
  pages.append({'page':len(pages)+1,'kind':'DAILY_DECISION','date':new['date'],'tasks':new['tasks'],'planned_minutes':new['used_minutes'],'time_ceiling_minutes':old['total_capacity_minutes'],'buffer_minutes':min(old['buffer_minutes'],old['total_capacity_minutes']),'holds':old['holds'],'if_then':[{'if':'Current cash, essential bills or onward stay is unresolved','then':'Prepare records; hold new paid commitments'},{'if':'Time is reduced or a source changes','then':'Use a smaller internal block; carry the remainder and create a new version'},{'if':'Evidence and independent controls qualify','then':'Present a bounded decision to SHAUN; no automatic action'}],'actual_spend_cents':0,'actual_human_completion':'PENDING','independent_release':'PENDING'})
 return {'schema':'family.field.weekly.closeout.v1','source_schedule_sha256':digest(schedule),'source_cash_sha256':digest(cash),'pages':pages,'changes':changes,'original_plan_modified':False,'actual_external_actions':0,'operational_release':False}

def rehearse(root,cash_packet,schedule,opportunities,scout):
 def step(i,remaining):
  if i==0:
   p=copy.deepcopy(cash_packet);p['income_claims'][0]['settlement']='DELAYED_SYNTHETIC';p['obligations'].append({'id':'SYNTHETIC_EMERGENCY','source_id':'PLANNING_ASSUMPTION','status':'ASSUMED','amount_cents':30000,'due_at':'2026-10-20T12:00:00-04:00','paid_ref':None});r=assess(p)
   return {'lane':'SYNTHETIC_ADVERSE','case':'Paycheck delayed plus assumed emergency','decision':r['decision'],'cash':r['verified_attested_liquid_cash_cents'],'future_income_added':r['future_income_added_to_cash'],'passed':r['decision']=='PAUSE_PAID_ACTIONS' and not r['future_income_added_to_cash'],'external_actions':0}
  if i==1:
   s=copy.deepcopy(schedule);s['daily'][0]['total_capacity_minutes']=30;b=adaptive_brief(s,{'outside_accessible_cash_cents':None});m=b['pages'][1]
   return {'lane':'SYNTHETIC_ADVERSE','case':'Monday capacity reduced to30minutes','planned_minutes':m['planned_minutes'],'buffer_minutes':m['buffer_minutes'],'carried_changes':b['changes'],'passed':m['planned_minutes']+m['buffer_minutes']<=30 and bool(m['holds']),'external_actions':0}
  return {'lane':'SYNTHETIC_ADVERSE','case':'No buyer response and no current beneficiary confirmation','qualified_buyers':opportunities['qualified_buyers'],'current_verified_individuals':len(scout['eligible_for_review']),'next':'Retain internal sample; do not promise revenue or help; consented referral remains a proposal','passed':opportunities['qualified_buyers']==0 and not scout['eligible_for_review'],'external_actions':0}
 summary=review_loop(root,'FL316_THREE_CASES',step,max_rounds=3,time_budget_seconds=5)
 records=[read_seal(Path(root)/'FL316_THREE_CASES'/f'ROUND_{i:04d}.json')['body'] for i in range(summary['round_count'])]
 return {'summary':summary,'rounds':records,'all_passed':len(records)==3 and all(r['status']!='FAILED' and r['findings']['passed'] for r in records),'independent_review':False}

def review_packet(root,refs,registry):
 for r in refs:_bytes(root,r['path'],r['sha256'])
 controls={'BILL':'Challenge arithmetic, decision logic and unsupported improvement claims','NOAH':'Reproduce inputs/outputs, hashes, chronology and actual completion receipts','SECURITY':'Inspect authorized scope, original-source custody and external-action boundary','ETHICS':'Review consent/dignity and unresolved signer authority','FORTRESS':'Final release control after separate required reviews'}
 return {'schema':'family.field.independent.review.packet.v1','artifact_refs':refs,'registry_sha256':digest(registry),'review_views':{k:{'scope':v,'status':'PENDING_NOT_PERFORMED','attestation':None} for k,v in controls.items()},'view_scope':'Prepared file views, not authenticated accounts or enforced access permissions','unresolved_authorities':copy.deepcopy(registry['conflicts']),'operational_release':False,'reviews_completed':0}

def readiness(brief,rehearsal,review,cash,kit_ok,source_seals_ok):
 checks={'three_bounded_adverse_cases':rehearsal['all_passed'],'eight_ordered_views':len(brief['pages'])==8 and brief['pages'][0]['kind']=='WEEKLY_OVERVIEW','time_buffers_respected':all(p['planned_minutes']+p['buffer_minutes']<=p['time_ceiling_minutes'] for p in brief['pages'][1:]),'kit_integrity':kit_ok is True,'retained_source_seals':source_seals_ok is True,'reviews_not_fabricated':review['reviews_completed']==0 and all(v['status']=='PENDING_NOT_PERFORMED' and v['attestation'] is None for v in review['review_views'].values()),'no_financial_action':not brief['actual_external_actions']}
 passed=all(checks.values())
 return {'mechanical_checks':checks,'local_workflow_rehearsal':'PASS' if passed else 'FAIL','operational_readiness':'HOLD_MISSING_REAL_INPUTS_AND_INDEPENDENT_REVIEWS','current_cash_reconciled':cash['cash_reconciled'],'blockers':['Current cash, pending postings, essentials/reserve','Checkout hour, onward stay and actual travel costs','Qualified buyer/accepted scope','Current consented individual-help match','Independent validation/audit/ethics/security/FORTRESS reviews'],'independent_review':'NOT_PERFORMED','operational_release':False,'external_actions':0,'previous_full_system_failure_overturned':False}
