"""Mandatory availability admission before a weekly primary can be published.
Research watches may be displayed with their actual gaps. Availability screening
is not value validation, independent release or authority to wager.
"""
from .availability_guard import assess_availability,PublicationBlocked
from .weekly_decision_bridge import plan_rows,contract_matches
from .domain import digest

def screen(data,reviews,as_of,evidence_root,context_rows=None):
 if not isinstance(reviews,dict):raise ValueError('Candidate-bound raw reviews required')
 rows=plan_rows(data);known={r['candidate_id'] for r in rows}
 if not set(reviews)<=known:raise ValueError('Unknown availability candidate')
 ctx={r['candidate_id']:r for r in (context_rows or [])};out=[]
 for r in rows:
  key=r['candidate_id'];raw=reviews.get(key);reasons=[]
  if raw is None:
   result={'status':'HOLD','reasons':['COMPLETE_AVAILABILITY_REVIEW_MISSING']}
  else:
   src=data['selections'][key]
   if raw.get('event_id')!=src['event_id'] or raw.get('league')!=src['league'] or raw.get('starts_at')!=src['starts_at']:
    reasons.append('REVIEW_EVENT_IDENTITY_MISMATCH')
   try:
    if not contract_matches(src['selection'],raw):reasons.append('REVIEW_EXACT_SELECTION_MISMATCH')
   except (KeyError,TypeError,ValueError):reasons.append('REVIEW_EXACT_SELECTION_MISMATCH')
   result=assess_availability(raw,as_of,evidence_root)
  reasons+=result['reasons']
  context=ctx.get(key,{})
  if context.get('context_decision') in {'HOLD_PARTICIPATION','REVIEW_SAME_EVENT_DEPENDENCIES'}:reasons.append('MATERIAL_CONTEXT_REQUIRES_NEW_REVIEW_AND_MODEL')
  admitted=result['status']=='PASS_AVAILABILITY_ONLY' and not reasons
  out.append({**r,'availability_status':result['status'] if admitted else 'HOLD','availability_reasons':sorted(set(reasons)),'availability_assessment':result,'context_status':context.get('context_decision','NO_ADDITIONAL_CONTEXT_SUPPLIED'),'may_appear_as_primary_on_availability_grounds_only':admitted,'label':'AVAILABILITY_SCREENED_RESEARCH_ONLY' if admitted else 'UNSCREENED_RESEARCH_NOT_A_BET','proposed_operational_stake_cents':0,'operational_release':False})
 days=[]
 for d in data['days']:
  original=d.get('primary');entry=next((r for r in out if r['candidate_id']==original),None)
  if entry is None:
   days.append({'day':d['day'],'date':d['date'],'original_research_primary':original,'original_research_selection':None,'availability_screened_primary':None,'actionable_primary':None,'actual_stake_cents':0,'decision':'HOLD_NO_PRIMARY_DESIGNATED','reason_codes':['PRIMARY_NOT_DESIGNATED']});continue
  days.append({'day':d['day'],'date':d['date'],'original_research_primary':original,'original_research_selection':entry['selection'],'availability_screened_primary':original if entry['may_appear_as_primary_on_availability_grounds_only'] else None,'actionable_primary':None,'actual_stake_cents':0,'decision':'HOLD_RELEASE_PENDING' if entry['may_appear_as_primary_on_availability_grounds_only'] else 'HOLD_AVAILABILITY_NOT_SCREENED','reason_codes':entry['availability_reasons']})
 return {'schema':'family.weekly.admission.v1','as_of':as_of,'baseline_sha256':digest(data),'candidate_rows':out,'days':days,'screened_count':sum(r['may_appear_as_primary_on_availability_grounds_only'] for r in out),'actionable_recommendations':[],'operational_release':False,'availability_scope':'No price/value/independent approval implied','render_rule':'Display names as research with explicit gaps; do not use original research primary as an actionable selection.'}

def require_screened_primary(data,candidate_id,reviews,as_of,evidence_root,context_rows=None):
 packet=screen(data,reviews,as_of,evidence_root,context_rows)
 row=next((r for r in packet['candidate_rows'] if r['candidate_id']==candidate_id),None)
 if row is None or not row['may_appear_as_primary_on_availability_grounds_only']:
  raise PublicationBlocked('Weekly primary blocked: source-bound availability and model review required.')
 return {'availability_only':True,'candidate':row,'operational_release':False}
