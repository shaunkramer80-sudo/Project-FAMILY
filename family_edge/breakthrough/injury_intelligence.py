"""Event-bound local lineup-change alerts and dependency exposure.
A mapping describes possible exposure, not a fitted causal injury effect.
"""
from ..availability_guard import assess_availability,digest,moment

def lineup_changes(previous,current,dependencies,as_of):
 for field in ('event_id','league','starts_at','team_ids'):
  if previous.get(field)!=current.get(field):raise ValueError('Cannot compare different event/team identities')
 if moment(current['checked_at'])>moment(as_of) or moment(previous['checked_at'])>moment(current['checked_at']):raise ValueError('Invalid lineup chronology')
 if moment(as_of)>=moment(current['starts_at']):raise ValueError('Pregame reassessment only')
 old={(p['team_id'],p['player_id']):p for p in previous['players']};new={(p['team_id'],p['player_id']):p for p in current['players']}
 if len(old)!=len(previous['players']) or len(new)!=len(current['players']):raise ValueError('Duplicate lineup identities')
 changes=[]
 for key in sorted(set(old)|set(new)):
  a=old.get(key);b=new.get(key)
  fields=('status','roles','replacement_for','replacement_source_id','workload_assumption','expected_workload','planned_minutes','rotation_role')
  if a is None or b is None or any(a.get(f)!=b.get(f) for f in fields):changes.append({'team_id':key[0],'player_id':key[1],'previous':{f:a.get(f) for f in fields} if a else None,'current':{f:b.get(f) for f in fields} if b else None})
 graph={}
 for edge in dependencies:
  if edge.get('event_id')!=current['event_id'] or not edge.get('source_ref') or not edge.get('mechanism'):raise ValueError('Event-bound source-referenced dependency required')
  graph.setdefault(edge['from'],[]).append(edge['to'])
 affected=set()
 for c in changes:
  todo=['player:'+c['player_id']];seen=set()
  while todo:
   node=todo.pop()
   if node in seen:continue
   seen.add(node)
   if node.startswith('leg:'):affected.add(node[4:])
   todo.extend(graph.get(node,[]))
 return {'status':'REASSESSMENT_REQUIRED' if digest(previous)!=digest(current) else 'NO_DETECTED_CHANGE','event_id':current['event_id'],'changes':changes,'potentially_affected_selections':sorted(affected),'previous_availability_hash':digest(previous),'current_availability_hash':digest(current),'old_forecast_invalidated':digest(previous)!=digest(current),'delivery':'LOCAL_EVENT_RECORD_ONLY','dependency_edges_are_causal_estimates':False,'dependency_source_authentication':'CALLER_REFERENCED; not inferred or authenticated by graph traversal','numeric_injury_adjustment':None}

def reassess(legs,as_of,evidence_root):
 if not isinstance(legs,list) or not legs:raise ValueError('Nonempty exact leg list required')
 result=[{'candidate_id':x.get('candidate_id'),**assess_availability(x,as_of,evidence_root)} for x in legs]
 return {'status':'HOLD' if any(x['status']!='PASS_AVAILABILITY_ONLY' for x in result) else 'AVAILABILITY_ONLY_PASSED','legs':result,'wager_authorized':False,'automatic_wagering':False}
