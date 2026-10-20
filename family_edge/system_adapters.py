"""Existing LENS/EDGE entry points with append-only local execution receipts.

Receipts prove retained local records and byte consistency, not people, source
truth, calibrated forecasts, OS isolation or independent approval.
"""
import copy,hashlib,re
from dataclasses import asdict
from pathlib import Path
from .domain import digest,now,Policy,FeatureSpec,FamilyError,identifier,moment
from .snapshot import Lens
from .storage import PublicReader
from .edge_discovery import EdgeDiscovery,sealed
from .evidence_scenarios import EvidenceScenarios
from .exact_market_replay import read_seal,write_once

ROUTES={'LENS':{'module':'family_edge/snapshot.py','entrypoint':'Lens.build','sector':'CLINT'},
        'EDGE':{'module':'family_edge/edge_discovery.py','entrypoint':'EdgeDiscovery.run','sector':'CLINT'}}
PINNED=('system_adapters.py','snapshot.py','edge_discovery.py','evidence_scenarios.py','domain.py','storage.py')

def implementations():
 return {name:hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() for name in PINNED}

def raw_bindings(repo,source):
 """Check bounded retained originals, including derived-source parents."""
 refs=[source['local_sha256']]+[p['sha256'] for p in source.get('parent_originals',[])]
 for value in refs:
  if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{64}',value):raise FamilyError('Invalid source hash')
  p=repo.root/'raw'/value
  if p.is_symlink() or not p.is_file() or p.stat().st_size>15000000 or hashlib.sha256(p.read_bytes()).hexdigest()!=value:raise FamilyError('Original source missing or changed')
 return refs

class RecordingRepository:
 """Tracks actual repository API reads/writes. No outcomes interface permitted."""
 def __init__(self,repo):self.repo=repo;self.root=repo.root;self.reads={};self.sources={}
 def get(self,comp,key):
  if comp not in {'public','genesis','patterns','predictions'}:raise FamilyError('Adapter compartment prohibited')
  value=self.repo.get(comp,key);self.reads[('get',comp,key)]=digest(value)
  if value is not None and key.startswith('source:'):
   if not moment(value['public_available_at'])<=moment(value['captured_at'])<=moment(now()):raise FamilyError('Source capture is future or inconsistent')
   self.sources[key]=raw_bindings(self.repo,value)
  return value
 def rows(self,comp,kind=None,event_id=None,before=None):
  if comp!='public':raise FamilyError('Only public rows permitted')
  value=self.repo.rows(comp,kind,event_id,before);self.reads[('rows',comp,kind,event_id,before)]=digest(value);return value
 def append(self,comp,kind,key,payload,knowledge_at,event_id=None):
  if comp not in {'patterns','predictions'}:raise FamilyError('Adapter writes must remain research records')
  value=self.repo.append(comp,kind,key,payload,knowledge_at,event_id);self.reads[('get',comp,key)]=digest(value);return value
 def manifest(self):
  return {'records':[dict(operation=k[0],compartment=k[1],arguments=list(k[2:]),sha256=v) for k,v in sorted(self.reads.items(),key=lambda item:repr(item[0]))],
          'raw_sha256':sorted({sha for values in self.sources.values() for sha in values})}

def verify_repository(repo,manifest):
 for record in manifest['records']:
  comp=record['compartment'];args=record['arguments']
  if record['operation']=='get' and comp in {'public','genesis','patterns','predictions'}:value=repo.get(comp,*args)
  elif record['operation']=='rows' and comp=='public':value=repo.rows(comp,*args)
  else:raise FamilyError('Prohibited receipt repository access')
  if digest(value)!=record['sha256']:raise FamilyError('Bound repository input/output changed')
 for sha in manifest['raw_sha256']:
  raw_bindings(repo,{'local_sha256':sha})

class SystemAdapters:
 def __init__(self,center):self.center=center
 def _path(self,case,key):return self.center.cycle.path(case,key)
 def inspect(self,case,repo=None):
  root=self.center.cycle.read(case,'ROOT');result=[]
  directory=self._path(case,'ROOT').parent
  for path in sorted(directory.glob('ADAPTER_ATTEMPT_*.json')):
   if path.is_symlink():raise FamilyError('Receipt symlink prohibited')
   attempt=read_seal(path);a=attempt['body'];system=a['system'];route=self.center.registry['system_adapters'][system]
   if a['root_hash']!=root['sha256'] or a['case_id']!=case or a['lane']!=root['body']['lane'] or route!=ROUTES[system]:raise FamilyError('Adapter case or route binding mismatch')
   output=self._path(case,'ADAPTER_EXEC_'+a['execution_id'])
   row=dict(system=system,execution_id=a['execution_id'],started_at=a['started_at'],lane=a['lane'],status='ORANGE',reason='Attempt retained; completion missing',execution='INCOMPLETE',receipt_sha256=attempt['sha256'])
   if output.exists():
    if output.is_symlink():raise FamilyError('Receipt symlink prohibited')
    packet=read_seal(output);b=packet['body'];row['receipt_sha256']=packet['sha256']
    if b['attempt_hash']!=attempt['sha256'] or b['root_hash']!=root['sha256'] or b['request_hash']!=a['request_hash'] or b['system']!=system:raise FamilyError('Execution receipt binding mismatch')
    if b.get('operational_release') is not False or b.get('named_agent_execution') is not False or b.get('independent_review')!='NOT_PERFORMED':raise FamilyError('Execution receipt cannot grant release or independent authority')
    if b['status'] not in {'FAILED','SUCCEEDED'}:raise FamilyError('Unknown execution status')
    row.update(execution=b['execution'],finished_at=b['finished_at'])
    if b['status']=='SUCCEEDED':
     target=read_seal(self._path(case,'ADAPTER_TARGET'))['body']
     if target!={'root_hash':root['sha256'],'event_id':b['event_id']}:raise FamilyError('Adapter target binding mismatch')
     o=b['output']
     row['output_summary']=dict(values=len(o['values']),missing=o['missing'],rejected_count=len(o['rejected']),mode=o['mode']) if system=='LENS' else dict(hypotheses=o['discovery']['search_family_size'],source_observations=len(o['discovery']['feature_ledger']),all_hypotheses_retained=o['discovery']['all_hypotheses_retained'],prospective_validation_run=o['prospective_validation_run'])
    if b['status']=='FAILED':row.update(status='RED',reason='Recorded local adapter failure: '+b['error'])
    elif b['registry_hash']!=digest(self.center.registry) or b['implementation_hashes']!=implementations():row.update(status='ORANGE',reason='Recorded execution uses different registry or implementation')
    elif repo is None:row.update(status='YELLOW',reason='Execution receipt retained; source repository not supplied for recheck')
    else:
     try:
      verify_repository(repo,b['repository_manifest'])
      if digest(b['output'])!=b['output_hash']:raise FamilyError('Execution output hash mismatch')
      row.update(status='GREEN',reason='Retained local '+system+' execution and bound sources rechecked; not source authentication')
     except (ValueError,KeyError,TypeError,OSError) as exc:row.update(status='ORANGE',reason='Execution evidence recheck failed: '+str(exc))
   result.append(row)
  return sorted(result,key=lambda r:(r['started_at'],r['execution_id']))
 def execute(self,case_id,system,execution_id,sector,repo,request):
  identifier(execution_id)
  if system not in ROUTES or self.center.registry['system_adapters'][system]!=ROUTES[system] or sector!=ROUTES[system]['sector']:raise FamilyError('Approved CLINT local adapter route required')
  root=self.center.cycle.read(case_id,'ROOT');registry_hash=digest(self.center.registry)
  request=copy.deepcopy(request);request_hash=digest(dict(case_id=case_id,system=system,request=request,root_hash=root['sha256']))
  attempt_path=self._path(case_id,'ADAPTER_ATTEMPT_'+execution_id);output_path=self._path(case_id,'ADAPTER_EXEC_'+execution_id)
  if attempt_path.exists():
   old=read_seal(attempt_path)
   if old['body']['request_hash']!=request_hash:raise FamilyError('Immutable execution identity collision')
   if not output_path.exists():raise FamilyError('Prior attempt incomplete; use new execution identity')
   checks=self.inspect(case_id,repo);row=next(r for r in checks if r['execution_id']==execution_id)
   if row['status'] not in {'GREEN','RED'}:raise FamilyError('Prior receipt is stale or unverifiable')
   return read_seal(output_path)
  attempt=write_once(attempt_path,dict(case_id=case_id,system=system,execution_id=execution_id,request=request,request_hash=request_hash,root_hash=root['sha256'],lane=root['body']['lane'],sector=sector,started_at=now(),authority='LOCAL_SOFTWARE_NOT_AUTHENTICATED_PERSON'))
  recorded=RecordingRepository(repo)
  body=dict(attempt_hash=attempt['sha256'],root_hash=root['sha256'],request_hash=request_hash,system=system,registry_hash=registry_hash,implementation_hashes=implementations(),operational_release=False,independent_review='NOT_PERFORMED',named_agent_execution=False)
  try:
   if system=='LENS':
    if set(request)!={'event_id','mode','features'}:raise FamilyError('Exact LENS event/mode/features request required')
    # Existing policy retains protected holdouts and prohibits release authority.
    output=Lens(PublicReader(recorded),Policy(),[FeatureSpec(**spec) for spec in request['features']]).build(request['event_id'],request['mode'])
    result=asdict(output);event_id=output.event['id'];execution='EXECUTED'
   else:
    if set(request)!={'id','review_id'}:raise FamilyError('Exact EDGE discovery request required')
    review=recorded.get('predictions','oracle-scenario-review:'+request['review_id'])
    if review is None:raise FamilyError('Saved scenario review required')
    sealed(review);edge=sealed(review['edge']);sealed(review['redteam']);sealed(review['oracle'])
    # Recheck even the existing adapter cache; cache hits are not new discovery.
    checked=EvidenceScenarios(recorded).edge(edge['source_id'],review['issued_at'])
    if checked['observations']!=edge['observations'] or checked['seal_hash']!=edge['seal_hash']:raise FamilyError('Saved review source changed')
    cached=recorded.get('patterns','edge-discovery:'+request['id']) is not None
    result=EdgeDiscovery(recorded).run(request);sealed(result)
    if result['source_review_seal']!=review['seal_hash']:raise FamilyError('Discovery review binding mismatch')
    event_id=result['candidate']['event_id'];execution='CACHED_RECHECKED' if cached else 'EXECUTED'
   # One target per central case. Originals stay immutable if another target arrives.
   target=dict(root_hash=root['sha256'],event_id=event_id)
   p=self._path(case_id,'ADAPTER_TARGET')
   if p.exists():
    if read_seal(p)['body']!=target:raise FamilyError('Adapter target differs from central case target')
   else:write_once(p,target)
   manifest=recorded.manifest();verify_repository(repo,manifest)
   body.update(status='SUCCEEDED',execution=execution,output=result,output_hash=digest(result),repository_manifest=manifest,event_id=event_id)
  except Exception as exc:
   body.update(status='FAILED',execution='FAILED',error_type=type(exc).__name__,error=str(exc),repository_manifest=recorded.manifest())
  body['finished_at']=now();return write_once(output_path,body)
