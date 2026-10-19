"""FL305/308: conditional decision branches; no scenario probabilities or cash promises."""
from .domain import digest

def branches(row):
 return [
  {'case':'DOWNSIDE','if':'Player out, material role change, stale evidence, missing price, restricted account or ambiguous ticket.','then':'PAUSE_NEW_BETS; reconcile existing tickets, keep unused allocation outside the book when accessible.','actual_stake_cents':0,'scenario_probability':None},
  {'case':'BASE_CONDITIONAL','if':'Reported status persists but participation, workload or model impact remains unresolved.','then':'RESEARCH_ONLY; retain the named selection and old forecast, collect the exact missing evidence.','actual_stake_cents':0,'scenario_probability':None},
  {'case':'UPSIDE_CONDITIONAL','if':'Fresh participation and role evidence, eligible context-aware model, exact price, reconciled cash and independent controls all qualify.','then':'PRESENT_FOR_SHAUN_DECISION; no automatic bet or stake increase.','actual_stake_cents':0,'scenario_probability':None},
 ]

def changes(old,new):
 before={r['candidate_id']:r for r in old['candidate_rows']};out=[]
 for row in new['candidate_rows']:
  prior=before.get(row['candidate_id'])
  if prior is None:raise ValueError('Unexpected candidate addition')
  if prior['selection']!=row['selection']:raise ValueError('Baseline selection changed')
  old_claims={(c['participant'],c.get('reported_status')) for c in prior['context_findings']};now_claims={(c['participant'],c.get('reported_status')) for c in row['context_findings']}
  added=sorted(now_claims-old_claims);removed=sorted(old_claims-now_claims)
  out.append({'candidate_id':row['candidate_id'],'old_selection':prior['selection'],'new_selection':row['selection'],'selection_changed':False,'newly_visible_claims':added,'claims_no_longer_in_snapshot':removed,'time':new['as_of'],'reason':'Team-role source routing added; no forecast rewritten' if added else 'No new routed role claim','baseline_probability_unchanged':prior['research_probability']==row['research_probability']})
 return {'changes':out,'previous_decision_sha256':digest(old),'current_decision_sha256':digest(new),'independent_release':'PENDING'}

def prioritized_gaps(decision):
 # Qualitative dependency order, not invented expected-value scores.
 gaps=[{'priority':1,'gap':'Complete current both-team participation and full injury review','blocks':'Current event availability','status':'MISSING'},
 {'priority':2,'gap':'Resolve source conflicts and establish replacement roles/workload with evidence','blocks':'Context-aware forecast eligibility','status':'UNRESOLVED'},
 {'priority':3,'gap':'Implement and validate a model that estimates material role changes','blocks':'Injury-adjusted probability','status':'NOT_DEMONSTRATED'},
 {'priority':4,'gap':'Exact offered market/terms, cash locations and platform reconciliation','blocks':'Price and affordable-risk assessment','status':'UNKNOWN'},
 {'priority':5,'gap':'Independent validation, audit and release controls','blocks':'Operational release','status':'PENDING'}]
 return {'as_of':decision['as_of'],'gaps':gaps,'not_requested':['Deposits','Withdrawals','Wagers','Outreach'],'automatic_actions':0}
