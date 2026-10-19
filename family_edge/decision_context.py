"""Append-only source-bound context overlay. Never changes frozen forecasts.
Observed availability claims can hold a player and flag same-event dependencies;
no implied replacement, injury-adjusted probability or independent release.
"""
from .domain import digest,moment
from .availability_guard import _bytes
from .weekly_decision_bridge import plan_rows
STATUSES={'QUESTIONABLE','DOUBTFUL','OUT','INACTIVE','CONFLICTING','REPORTED_AVAILABLE'}
def overlay(data,observations,as_of,evidence_root):
 at=moment(as_of);rows=plan_rows(data);seen=set();events={r['candidate_id']:data['selections'][r['candidate_id']]['event_id'] for r in rows};checked=[]
 for o in observations:
  if not o.get('id') or o['id'] in seen:raise ValueError('Unique context observation required')
  seen.add(o['id'])
  if o['status'] not in STATUSES:raise ValueError('Explicit availability claim required')
  ids=o['candidate_ids']
  if not isinstance(ids,list) or not ids or len(set(ids))!=len(ids):raise ValueError('Explicit unique affected candidates required')
  if any(i not in events or events[i]!=o['event_id'] for i in ids):raise ValueError('Context must bind exact candidate event')
  if not o.get('participant') or not o.get('locator') or o.get('protected') is not False:raise ValueError('Source locator, participant and unprotected scope required')
  if any(not data['selections'][i]['selection'].startswith(o['participant']+' ') for i in ids):raise ValueError('Player identity does not match selection')
  source=o['source'];_bytes(evidence_root,source['path'],source['sha256'])
  if not moment(source['captured_at'])<=moment(o['observed_at'])<=at:raise ValueError('Context source clock invalid')
  if moment(o['expires_at'])<=at:raise ValueError('Expired context requires refreshed review')
  checked.append(o)
 result=[]
 for r in rows:
  direct=[o for o in checked if r['candidate_id'] in o['candidate_ids']]
  event=[o for o in checked if o['event_id']==events[r['candidate_id']] and r['candidate_id'] not in o['candidate_ids']]
  unresolved=any(o['status']!='REPORTED_AVAILABLE' for o in direct)
  result.append({'candidate_id':r['candidate_id'],'event':r['event'],'selection':r['selection'],'baseline_candidate_sha256':r['candidate_sha256'],'baseline_probability_unchanged':r['research_probability'],'direct_observation_ids':[o['id'] for o in direct],'same_event_dependency_ids':[o['id'] for o in event],'context_decision':'HOLD_PARTICIPATION' if unresolved else 'REVIEW_SAME_EVENT_DEPENDENCIES' if event else 'BASELINE_HOLDS_REMAIN','reported_available_is_not_release':True,'operational_release':False})
 return {'as_of':as_of,'baseline_sha256':digest(data),'observations_sha256':digest(observations),'rows':result,'forecast_probabilities_modified':0,'automatic_replacements':0,'release':False}
