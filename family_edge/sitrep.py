"""One registry feeds organization, routing checks and SITREP. No agent claims."""
import copy,hashlib,json
from pathlib import Path
from .inside_out import InsideOut
from .exact_market_replay import read_seal

COLORS={'GREEN':'#35d07f','TEAL':'#31b9ad','YELLOW':'#f3d65d','ORANGE':'#ef963f','RED':'#ef6064','GRAY':'#9ca8b8'}
LEGEND={'GREEN':'Working / tested in stated scope','TEAL':'Likely working','YELLOW':'May be working','ORANGE':'Leaning not working','RED':'Confirmed failure / missing code','GRAY':'Unknown'}

def load_registry(path=None):
 r=json.loads((Path(path) if path else Path(__file__).with_name('organization_registry.json')).read_text())
 ids=[n['id'] for n in r['nodes']]
 if len(set(ids))!=len(ids):raise ValueError('Duplicate organization identity')
 if r['command_sectors']!=['SHAUN','CLINT','SHAY']:raise ValueError('Three command sectors required')
 for n in r['nodes']:
  if n['parent'] and n['parent'] not in ids:raise ValueError('Unknown parent')
  seen={n['id']};p=n['parent']
  while p:
   if p in seen:raise ValueError('Organization cycle')
   seen.add(p);p=next(x for x in r['nodes'] if x['id']==p)['parent']
 expected={'HEARTH':('SHAUN',['AP','JIRA','MOM']),'ORACLE':('SHAUN',['VERNON','JONNY']),'NED':('SHAUN',['NED','AYA','SEAN','PRESTON']),'EDGE':('CLINT',['DAN','JOSH']),'RED_TEAM':('CLINT',['JO','JERRY']),'LENS':('CLINT',['PAULA'])}
 nodes={n['id']:n for n in r['nodes']}
 for key,(sector,members) in expected.items():
  if nodes[key]['parent']!=sector or nodes[key]['sector']!=sector or nodes[key]['members']!=members:raise ValueError('Approved ownership drift: '+key)
 if nodes['GUARDIANS']['direct_reporting']!=['SHAUN','CLINT']:raise ValueError('Guardian reporting protected')
 if nodes['SCOUT']['parent'] is not None or nodes['SCOUT']['sector']!='UNRESOLVED':raise ValueError('SCOUT conflict must remain explicit')
 for key in ['BILL','NOAH','BRANDON','INFRASTRUCTURE']:
  if nodes[key]['sector']!='SHARED':raise ValueError('Independent/shared ownership drift')
 if r['release_controls']!=['ETHICS','SECURITY','VALIDATION','FORTRESS']:raise ValueError('Independent controls required')
 if {c['id'] for c in r['conflicts'] if c['resolution']=='UNRESOLVED'}!={'SCOUT','ETHICS'}:raise ValueError('Unresolved records required')
 if r['software_routes']!={'SHAUN':{'operation':'seal_branch','branch':'CREATION'},'CLINT':{'operation':'seal_branch','branch':'CHALLENGE'},'SHAY':{'operation':'converge'}}:raise ValueError('Approved local routes required')
 from .system_adapters import ROUTES
 if r['system_adapters']!=ROUTES:raise ValueError('Approved adapter entry points required')
 return r

class CommandCenter:
 """Explicit local software routing to existing interfaces, not authentication."""
 def __init__(self,root,evidence_root,registry=None):
  self.registry=load_registry(registry);self.cycle=InsideOut(root,evidence_root)
 def branch(self,sector,**kwargs):
  routes={k:v['branch'] for k,v in self.registry['software_routes'].items() if v['operation']=='seal_branch'}
  if sector not in routes:raise ValueError('Sector has no discovery branch')
  return self.cycle.seal_branch(branch=routes[sector],**kwargs)
 def converge(self,sector,**kwargs):
  if self.registry['software_routes'].get(sector,{}).get('operation')!='converge':raise ValueError('SHAY convergence route required')
  return self.cycle.converge(**kwargs)
 def learn(self,**kwargs):
  return self.cycle.return_to_knowledge(**kwargs)
 def review(self,root,run_id,step,**budget):
  from .review_loop import review_loop
  return review_loop(root,run_id,step,**budget)
 def execute_adapter(self,**kwargs):
  from .system_adapters import SystemAdapters
  return SystemAdapters(self).execute(**kwargs)
 def snapshot(self,case_id=None,adapter_repo=None):
  r=copy.deepcopy(self.registry)
  for node in r['nodes']:
   node.update(status='GRAY',reason='No runtime evidence supplied',runtime='UNKNOWN')
  nodes={n['id']:n for n in r['nodes']}
  for n in r['nodes']:
   if n.get('implementation'):
    path=Path(__file__).resolve().parents[1]/n['implementation']
    if not path.is_file():n.update(status='RED',reason='Declared implementation missing')
    else:n.update(status='YELLOW',reason='Source present; execution not established',source_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
  evidence=[]
  if case_id:
   root=self.cycle.read(case_id,'ROOT');evidence.append(dict(record='ROOT',sha256=root['sha256']))
   nodes['CASE_ROOT'].update(status='GREEN',reason='Retained case seal verified; not source authentication',runtime='RETAINED_RECORD_VERIFIED')
   branches=[]
   for b in ['CREATION','CHALLENGE']:
    p=self.cycle.path(case_id,b)
    if p.exists():
     record=read_seal(p)
     if record['body']['root_hash']!=root['sha256']:raise ValueError('Branch root mismatch')
     branches.append(record);evidence.append(dict(record=b,sha256=record['sha256']))
   if len(branches)==2:nodes['BLIND_BRANCHES'].update(status='GREEN',reason='Two sealed local software branches; OS isolation unverified',runtime='RETAINED_RECORD_VERIFIED')
   p=self.cycle.path(case_id,'CONVERGENCE')
   if p.exists():
    conv=read_seal(p)
    if conv['body']['root_hash']!=root['sha256'] or len(branches)!=2 or {b['sha256'] for b in conv['body']['branches'].values()}!={b['sha256'] for b in branches}:raise ValueError('Convergence lineage mismatch')
    nodes['CONVERGENCE'].update(status='GREEN',reason='Sealed convergence verified; decision '+conv['body']['decision_status'],runtime='RETAINED_RECORD_VERIFIED')
    evidence.append(dict(record='CONVERGENCE',sha256=conv['sha256']))
    pending=[read_seal(p) for p in self.cycle.path(case_id,'ROOT').parent.glob('RETURN_*.json')]
    known={conv['sha256']}
    while pending:
     ready=[p for p in pending if p['body']['parent_hash'] in known]
     if not ready:raise ValueError('Learning return ancestry mismatch')
     for record in ready:
      if record['body']['root_hash']!=root['sha256'] or record['body']['convergence_hash']!=conv['sha256']:raise ValueError('Learning root mismatch')
      known.add(record['sha256']);pending.remove(record);evidence.append(dict(record='KNOWLEDGE_RETURN',sha256=record['sha256']))
    if len(known)>1:nodes['KNOWLEDGE_RETURN'].update(status='GREEN',reason='Append-only retained lesson lineage verified',runtime='RETAINED_RECORD_VERIFIED')
  executions=[]
  if case_id:
   from .system_adapters import SystemAdapters
   executions=SystemAdapters(self).inspect(case_id,adapter_repo)
   for entry in executions:
    nodes[entry['system']].update(status=entry['status'],reason=entry['reason'],runtime=entry['execution'],execution_receipt=entry['receipt_sha256'],execution_evidence=entry)
  r.update(adapter_executions=executions,schema='FAMILY_SITREP_01',evidence_lane=root['body']['lane'] if case_id else 'NO_CASE_SUPPLIED',case_id=case_id,record_evidence=evidence,operational_release=False,approvals='NOT_ESTABLISHED',independent_review='NOT_PERFORMED',named_agent_execution='NOT_ESTABLISHED',routing='INTENDED_EXCEPT_EXPLICIT_LOCAL_SOFTWARE_ADAPTER',legend=LEGEND)
  r['links']=[dict(source=n['parent'],target=n['id'],kind='INTENDED_ORGANIZATION',runtime='NOT_VERIFIED') for n in r['nodes'] if n['parent']]
  return r
