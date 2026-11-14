"""FL27: immutable event-led planning revisions. Local support, no release.

Consumes existing dependency propagation and allocator. Events are explicit
claims/assumptions, never automatic bank postings or authenticated approvals.
"""
import copy
from pathlib import Path
from datetime import timedelta
from .availability_guard import moment, _bytes, digest
from .breakthrough.intelligence import identity, json_native
from .dependency_scenarios import validate_graph, downstream
from .exact_market_replay import write_once, read_seal
from .shay_weekly_portfolio import allocate_week

KINDS={'INCOME_DELAY','INCOME_RECEIPT','BILL_CHANGE','CAPACITY','TRAVEL','OPPORTUNITY','CONTEXT','RETURN_TO_NORMAL','SOURCE_CONFLICT'}
class AdaptiveWeek:
 def __init__(self,root,evidence_root):self.root=Path(root);self.evidence_root=Path(evidence_root)
 def path(self,week,version):return self.root/identity(week)/(identity(version)+'.json')
 def save(self,week,version,body):
  p=self.path(week,version)
  if p.exists():
   old=read_seal(p)
   if old['body']!=body:raise ValueError('Immutable version collision')
   return old
  return write_once(p,body)
 def baseline(self,week,version,packet):
  if packet['lane'] not in {'RECORDED_PLANNING','SYNTHETIC_TEST'}:raise ValueError('Explicit lane')
  ref=packet['source_ref'];_bytes(self.evidence_root,ref['path'],ref['sha256'])
  if moment(ref['captured_at'])>moment(packet['as_of']):raise ValueError('Baseline source unavailable')
  validate_graph(packet['nodes'],packet['recommendations'],[])
  if any(not set(t['depends_on'])<={n['id'] for n in packet['nodes']} for t in packet['tasks']):raise ValueError('Unknown dependency')
  if len(packet['buffers'])!=7 or any(type(v)is not int or v<0 for v in packet['buffers']):raise ValueError('Seven bounded buffers')
  effective=[c-b for c,b in zip(packet['capacities'],packet['buffers'])]
  if len(effective)!=7 or min(effective)<0:raise ValueError('Buffer exceeds capacity')
  plan=allocate_week(packet['week_start_date'],packet['tasks'],effective)
  body=dict(schema='FAMILY_ADAPTIVE_WEEK_01',week=week,version=version,parent_sha256=None,
    packet=copy.deepcopy(packet),plan=plan,events=[],change_log=[],affected_tasks=[],
    last_decision_at=packet['as_of'],critical_holds=list(packet['initial_holds']),
    real_actions_completed=False,operational_release=False)
  moment(packet['as_of']);return self.save(week,version,body)
 def revise(self,week,previous,version,event,as_of):
  old=read_seal(self.path(week,previous));body=copy.deepcopy(old['body']);p=body['packet']
  identity(event['id']);at=moment(as_of)
  if at<moment(body['last_decision_at']):raise ValueError('Backdated revision')
  if event['kind'] not in KINDS or event['classification'] not in {'SOURCE_CLAIM','ASSUMPTION','KNOWN_UNKNOWN','DISPUTED'}:raise ValueError('Classified event required')
  if event['severity'] not in {'CRITICAL','HIGH','ROUTINE'}:raise ValueError('Severity required')
  if event['lane']!=p['lane']:raise ValueError('Synthetic/recorded lanes cannot mix')
  ref=event['source'];_bytes(self.evidence_root,ref['path'],ref['sha256'])
  if not moment(event['observed_at'])<=moment(ref['captured_at'])<=at:raise ValueError('Event clocks')
  if moment(event['expires_at'])<at:raise ValueError('Stale event cannot drive plan')
  if event['protected'] is not False:raise ValueError('Protected source')
  prior=next((e for e in body['events'] if e['id']==event['id']),None)
  if prior:
   if prior!=event:raise ValueError('Conflicting event identity; quarantine required')
   return old  # Duplicate does not create another revision or receipt.
  known={n['id'] for n in p['nodes']}
  if not event['changed_nodes'] or not set(event['changed_nodes'])<=known:raise ValueError('Known affected nodes')
  affected_nodes=downstream(p['nodes'],event['changed_nodes'])
  affected=[t['id'] for t in p['tasks'] if set(t['depends_on'])&set(affected_nodes)]
  hold=event['kind'] in {'INCOME_DELAY','BILL_CHANGE','TRAVEL','OPPORTUNITY','CONTEXT','SOURCE_CONFLICT'} or event['classification']=='DISPUTED'
  # Promptly retain critical holds; routine cosmetic replanning has a cooldown.
  elapsed=(at-moment(body['last_decision_at'])).total_seconds()
  suppress=event['severity']=='ROUTINE' and elapsed<p['routine_cooldown_seconds'] and not hold
  before=copy.deepcopy(body['plan']);old_caps=list(p['capacities'])
  if not suppress and event['classification']!='DISPUTED' and event['kind'] in {'CAPACITY','RETURN_TO_NORMAL'}:
   d=event['payload']['day'];cap=event['payload']['capacity_minutes']
   if type(d)is not int or not 0<=d<=6 or type(cap)is not int or not 0<=cap<=240:raise ValueError('Bounded daily capacity')
   p['capacities'][d]=cap
  body['events'].append(copy.deepcopy(event))
  if hold:
   body['critical_holds']=sorted(set(body['critical_holds']+[event['id']]))
  if not suppress:
   effective=[max(0,c-b) for c,b in zip(p['capacities'],p['buffers'])]
   body['plan']=allocate_week(p['week_start_date'],p['tasks'],effective)
   body['last_decision_at']=as_of
  # Returned capacity never silently clears a financial/source conflict hold.
  body.update(version=version,parent_sha256=old['sha256'],affected_tasks=affected)
  body['change_log'].append(dict(event_id=event['id'],as_of=as_of,classification=event['classification'],
    reason=event['reason'],affected_nodes=affected_nodes,affected_tasks=affected,
    old_capacity=old_caps,new_capacity=list(p['capacities']),
    old_plan_sha256=digest(before),new_plan_sha256=digest(body['plan']),
    decision='RETAINED_NO_REPLAN_COOLDOWN' if suppress else ('PAUSE_AFFECTED_ACTIONS' if hold else 'REPLAN_INTERNAL_TASKS'),
    new_cash_from_event_cents=0,operational_release=False))
  if not json_native(body):raise ValueError('Finite revision required')
  return self.save(week,version,body)
 def daily_views(self,week,version):
  seal=read_seal(self.path(week,version));b=seal['body'];views=[]
  for i,d in enumerate(b['plan']['days']):
   views.append(dict(week=week,version=version,weekly_sha256=seal['sha256'],day=i,
     date=d['date'],tasks=d['tasks'],planned_minutes=d['used_minutes'],
     total_capacity_minutes=b['packet']['capacities'][i],buffer_minutes=min(b['packet']['buffers'][i],b['packet']['capacities'][i]),
     holds=b['critical_holds'],operational_release=False))
  return views
