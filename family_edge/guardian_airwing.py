"""FL04 Ruby Air Wing: local service adapters, evidence-bound jobs and outbox.

Actor strings enforce local routing boundaries, not OS isolation or authenticated
human identities. Machine inbox receipt never implies Clint/Shaun approval.
"""
from pathlib import Path
import json,sqlite3
from datetime import timedelta
from .availability_guard import digest,moment,_bytes
from .breakthrough.intelligence import identity,json_native,outcome_keys
from .coa_contract import grade,validate_board,selection_id

BIRDS={'RUBY','CHILI','PONYO','GOYA','HOP'}
SERVICES=BIRDS|{'ROCKY'}
RETIRED={'EAGLE_EYE':'RUBY','OSPREY':'GENESIS','FALCON':'GENESIS','HAWK':'GENESIS','RAVEN':'GENESIS','ALBATROSS':'GENESIS','CONDOR':'GENESIS'}
ROUTES={'RUBY':{'SHAUN','CLINT'},'ROCKY':{'SHAUN','CLINT','BILL','NOAH'},
        'CHILI':{'RUBY'},'PONYO':{'NED','DAN','RUBY'},'GOYA':{'GENESIS','BILL','JERRY','RUBY'},'HOP':{'GOYA','RUBY'}}

def topology():
 return {'supreme_commander':'SHAUN','security_commander':'CLINT','airwing_commander':'RUBY',
 'gap_analyzer_commander':'ROCKY','active_nodes':sorted(SERVICES),
 'bird_vantage':{bird:'Cross-system aerial overview across authorized evidence; no physical surveillance or omniscience' for bird in sorted(BIRDS)},
 'command_reporting':{'RUBY':['SHAUN','CLINT'],'ROCKY':['SHAUN','CLINT'],'STAN':['SHAUN','CLINT'],'LULU':['SHAUN','CLINT']},
 'information_interfaces':{k:sorted(v) for k,v in ROUTES.items()},'subordinates':{'RUBY':['CHILI','PONYO','GOYA','HOP']},
 'hearth':['AP','JIRA','MOM'],'oracle':['VERNON','JONNY'],'red_team':['JO','JERRY'],'edge':['DAN','JOSH'],
 'predictive_science':{'lead':'NED','team':['AYA','SEAN','PRESTON','SCOUT']},
 'independent_validation':'BILL','independent_audit':'NOAH','ethics_gate_owner':None,
 'fortress_release_preserved':True,'automatic_wagering':False,'personas_are_software':True}

class AirWing:
 def __init__(self,root,evidence_root):
  self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.evidence_root=Path(evidence_root)
  with self.db() as c:c.executescript('''
   CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, service TEXT, input_hash TEXT, output TEXT);
   CREATE TABLE IF NOT EXISTS outbox(id TEXT PRIMARY KEY,origin TEXT,recipient TEXT,body TEXT,expires TEXT,status TEXT,attempts INTEGER DEFAULT 0,error TEXT);
   CREATE TABLE IF NOT EXISTS inbox(id TEXT PRIMARY KEY,recipient TEXT,body TEXT,received_at TEXT);
   CREATE TABLE IF NOT EXISTS log(seq INTEGER PRIMARY KEY AUTOINCREMENT,at TEXT,kind TEXT,body TEXT);
   CREATE TABLE IF NOT EXISTS acknowledgments(id TEXT PRIMARY KEY,recipient TEXT,at TEXT,kind TEXT);
  ''')
 def db(self):
  c=sqlite3.connect(self.root/'airwing.sqlite3',timeout=30);c.row_factory=sqlite3.Row;return c
 def log(self,c,at,kind,body):c.execute('INSERT INTO log(at,kind,body) VALUES(?,?,?)',(at,kind,json.dumps(body,sort_keys=True,allow_nan=False)))
 def source(self,ref,as_of,*,pregame=False):
  raw=_bytes(self.evidence_root,ref['raw_path'],ref['raw_sha256']);s=json.loads(raw)
  if not json_native(s) or s.get('kind') not in {'PREGAME','FORECAST','OUTCOME'}:raise ValueError('Typed finite evidence required')
  if not s.get('source_url') or not s.get('event_id'):raise ValueError('Evidence provenance and event required')
  if not moment(s['source_timestamp'])<=moment(s['captured_at'])<=moment(as_of):raise ValueError('Evidence clocks unavailable')
  if s.get('illustration') or s.get('protected') is not False:raise ValueError('Artwork/protected or undeclared scope rejected')
  if pregame:
   if s['kind']!='PREGAME' or moment(as_of)>=moment(s['starts_at']) or outcome_keys(s['facts']):raise ValueError('No hindsight in pregame services')
  return s
 def run(self,service,run_id,payload,as_of):
  identity(run_id)
  if service not in SERVICES or not json_native(payload):raise ValueError('Unknown service or invalid payload')
  moment(as_of);h=digest({'service':service,'payload':payload,'as_of':as_of})
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE');old=c.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone()
   if old:
    if old['input_hash']!=h:raise ValueError('Immutable guardian run conflict')
    return json.loads(old['output'])
   dependencies=[]
   for dep in payload.get('requires',[]):
    r=c.execute('SELECT * FROM runs WHERE id=?',(dep,)).fetchone()
    if r is None:raise ValueError('Missing completed dependency')
    dep_out=json.loads(r['output'])
    if not moment(dep_out['as_of'])<=moment(as_of)<=moment(dep_out['as_of'])+timedelta(minutes=15):raise ValueError('Stale/future dependency')
    dependencies.append({'id':dep,'service':r['service'],'input_hash':r['input_hash'],'output':json.loads(r['output'])})
   if service=='ROCKY':out=self.gaps(payload,as_of)
   else:
    sources=[self.source(x,as_of,pregame=True) for x in payload.get('sources',[])]
    if not sources and service!='RUBY':raise ValueError('Evidence required; missing feed is not healthy')
    if service=='RUBY':
     if not dependencies:raise ValueError('Ruby requires evidence-linked completed findings')
     out={'findings':[{'run_id':x['id'],'service':x['service'],'result':x['output']} for x in dependencies],
          'critical':any(x['output'].get('critical') for x in dependencies),'status':'CONSOLIDATED',
          'aerial_overview':{'event_ids':sorted({e for x in dependencies for e in x['output'].get('aerial_overview',{}).get('event_ids',[])}),'sports':sorted({e for x in dependencies for e in x['output'].get('aerial_overview',{}).get('sports',[])}),'systems':sorted({e for x in dependencies for e in x['output'].get('aerial_overview',{}).get('systems',[])}),'perspective':'SQUADRON_CROSS_SYSTEM_OVERVIEW','coverage_limit':'Only completed evidence-linked authorized findings','sealed_compartments_preserved':True}}
    else:
     age=[(moment(as_of)-moment(s['source_timestamp'])).total_seconds() for s in sources]
     stale=any(x>900 for x in age);facts=[f for s in sources for f in s['facts']]
     if service=='CHILI':
      slots=payload.get('schedule',[]);conflicts=[]
      for i,a in enumerate(slots):
       if moment(a['end'])<=moment(a['start']):raise ValueError('Positive schedule duration required')
       for b in slots[i+1:]:
        if a['resource']==b['resource'] and max(moment(a['start']),moment(b['start']))<min(moment(a['end']),moment(b['end'])):conflicts.append([a['task_id'],b['task_id']])
      out={'status':'HOLD_STALE' if stale else 'TRIAGED','source_age_seconds':age,'schedule_conflicts':conflicts,'critical':stale or bool(conflicts),'priority':'URGENT' if stale or conflicts else 'NORMAL'}
     elif service=='PONYO':
      groups={}
      for f in facts:
       if f.get('type')=='MODEL_ESTIMATE':
        v=f['probability']
        if type(v) not in (int,float) or not 0<=v<=1:raise ValueError('Valid probability required')
        groups.setdefault(f['contract_id'],[]).append(f)
      questions=[{'contract_id':k,'models':[x['model_id'] for x in v], 'disagreement':max(x['probability'] for x in v)-min(x['probability'] for x in v), 'status':'RESEARCH_QUESTION_NOT_EDGE'} for k,v in groups.items() if len({x['model_id'] for x in v})>1 and len({x['probability'] for x in v})>1]
      out={'status':'HOLD_STALE' if stale else 'RESEARCH_ONLY','hypotheses':questions,'critical':False,'no_forecast_mutation':True}
     elif service=='GOYA':
      groups={}
      for s in sources:
       for f in s['facts']:groups.setdefault((s['event_id'],f['entity_id'],f['attribute']),[]).append(f['value'])
      conflicts=[{'event_id':k[0],'entity_id':k[1],'attribute':k[2],'values':v} for k,v in groups.items() if len({digest(x) for x in v})>1]
      out={'status':'HOLD' if conflicts or stale else 'SOURCE_INTEGRITY_CHECKED','conflicts':conflicts,'critical':bool(conflicts) or stale,'publisher_authentication':False}
     else:
      allowed={'availability','starter','injury','statistic','market_exists','settlement_record'}
      checked=[f for f in facts if f.get('attribute') in allowed]
      unknown=[{'entity_id':x['entity_id'],'attribute':x['attribute']} for x in checked if x.get('value') in (None,'UNKNOWN','DISPUTED')]
      expected=payload.get('required_facts',[])
      missing=[x for x in expected if not any(f['entity_id']==x['entity_id'] and f['attribute']==x['attribute'] for f in checked)]
      out={'status':'HOLD' if stale or unknown or missing or not checked else 'FACTS_RECORDED_NOT_RELEASED','facts':checked,'unknown':unknown,'missing':missing,'critical':bool(stale or unknown or missing or not checked)}
     out['aerial_overview']={'event_ids':sorted({s['event_id'] for s in sources}), 'sports':sorted({s.get('sport','UNKNOWN') for s in sources}), 'systems':sorted({s.get('origin_system','UNKNOWN') for s in sources}), 'source_count':len(sources),'perspective':'CROSS_SYSTEM_OVERVIEW','coverage_limit':'Only supplied authorized feeds; missing context remains unknown','sealed_compartments_preserved':True}
     out['source_hashes']=[r['raw_sha256'] for r in payload['sources']]
     out['event_ids']=[s['event_id'] for s in sources]
   out.update(service=service,run_id=run_id,as_of=as_of,dependency_ids=payload.get('requires',[]),automatic_release=False,validation_status='UNVALIDATED_SOFTWARE_OUTPUT')
   c.execute('INSERT INTO runs VALUES(?,?,?,?)',(run_id,service,h,json.dumps(out,sort_keys=True,allow_nan=False)))
   self.log(c,as_of,'RUN_COMPLETED',{'run_id':run_id,'input_hash':h,'output_hash':digest(out)})
  return out
 def route(self,run_id,recipient,as_of,expires_at):
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone()
   if row is None:raise ValueError('Unknown completed guardian run')
   s=row['service'];out=json.loads(row['output'])
   if recipient not in ROUTES[s]:raise ValueError('Unauthorized guardian route')
   # Findings expire from their original assessment time, not from retry time.
   if not moment(out['as_of'])<=moment(as_of)<moment(expires_at)<=moment(out['as_of'])+timedelta(minutes=15):raise ValueError('Expired/future alert')
   key=digest({'input_hash':row['input_hash'],'recipient':recipient})
   old=c.execute('SELECT * FROM outbox WHERE id=?',(key,)).fetchone()
   if old:return dict(old)
   c.execute('INSERT INTO outbox(id,origin,recipient,body,expires,status) VALUES(?,?,?,?,?,?)',(key,s,recipient,row['output'],expires_at,'QUEUED'));self.log(c,as_of,'ROUTED',{'id':key,'recipient':recipient,'acknowledgment':'PENDING'})
  return {'id':key,'status':'QUEUED','recipient':recipient}
 def deliver(self,alert_id,as_of):
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM outbox WHERE id=?',(alert_id,)).fetchone()
   if r is None:raise ValueError('Unknown alert')
   if r['status']=='DELIVERED':return {'id':alert_id,'status':'DELIVERED','receipt_kind':'LOCAL_MACHINE_INBOX_ONLY'}
   if r['status'] in {'DEAD_LETTER','EXPIRED'}:return {'id':alert_id,'status':r['status']}
   if moment(as_of)<moment(json.loads(r['body'])['as_of']):raise ValueError('Delivery before findings')
   status='EXPIRED' if moment(as_of)>=moment(r['expires']) else 'DELIVERED'
   if status=='DELIVERED':
    c.execute('INSERT OR IGNORE INTO inbox VALUES(?,?,?,?)',(alert_id,r['recipient'],r['body'],as_of))
    c.execute('INSERT OR IGNORE INTO acknowledgments VALUES(?,?,?,?)',(alert_id,r['recipient'],as_of,'LOCAL_MACHINE_RECEIPT_NOT_HUMAN_APPROVAL'))
   c.execute('UPDATE outbox SET status=?,attempts=attempts+1 WHERE id=?',(status,alert_id));self.log(c,as_of,status,{'id':alert_id})
  return {'id':alert_id,'status':status,'receipt_kind':'LOCAL_MACHINE_INBOX_ONLY'}
 def failure(self,alert_id,as_of,error):
  if not isinstance(error,str) or not error.strip():raise ValueError('Failure reason required')
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE')
   r=c.execute('SELECT * FROM outbox WHERE id=?',(alert_id,)).fetchone()
   if r is None or r['status'] not in {'QUEUED','RETRY'}:raise ValueError('Retryable alert required')
   if moment(as_of)<moment(json.loads(r['body'])['as_of']):raise ValueError('Failure before run')
   attempts=r['attempts']+1;status='EXPIRED' if moment(as_of)>=moment(r['expires']) else 'DEAD_LETTER' if attempts>=3 else 'RETRY'
   c.execute('UPDATE outbox SET status=?,attempts=?,error=? WHERE id=?',(status,attempts,error,alert_id));self.log(c,as_of,'DELIVERY_FAILED',{'id':alert_id,'error':error,'status':status})
  return {'id':alert_id,'status':status}
 def gaps(self,p,as_of):
  # A hash proves immutability, not that the publisher or historical clock is authentic.
  if 'trace_request' in p:
   from .proving_ground import trace_day
   trace=trace_day(p['trace_request'],self.evidence_root)
   return {'trace':trace,'critical':True,'outcome_aware':True,'forecast_rewritten':False,'comparison_status':'TRACE_ONLY_NOT_A_BLIND_FORECAST_COMPARISON','required_validation':'BILL_INDEPENDENT_REVIEW_PENDING'}
  forecast=self.source(p['forecast'],as_of);f=forecast['forecast']
  if forecast['kind']!='FORECAST' or outcome_keys(f):raise ValueError('Frozen outcome-blind forecast required')
  if digest(f)!=p['forecast_seal']:raise ValueError('Forecast seal mismatch')
  if not moment(f['sealed_at'])<=moment(forecast['captured_at']):raise ValueError('Invalid seal clock')
  h=p['hindsight'];audit=validate_board(h,p['manifest'],self.evidence_root)
  if audit['errors']:raise ValueError('Hindsight evidence invalid: '+str(audit['errors']))
  for r in h['rows']:
   meta=p['manifest'][r['evidence_reference']];e=json.loads(_bytes(self.evidence_root,meta['file'],meta['sha256']))
   if moment(e['captured_at'])>moment(as_of):raise ValueError('Hindsight source unavailable at review')
  if f['event_date']!=h['requested_date']:raise ValueError('Comparison dates differ')
  if h['content_mode']!='PERFECT_HINDSIGHT':raise ValueError('Explicit hindsight compartment required')
  selected=[];ids=set()
  for row in f['selections']:
   if row['selection_id']!=selection_id(row):raise ValueError('Frozen selection contract identity mismatch')
   if row['selection_id'] in ids:raise ValueError('Duplicated frozen selection')
   ids.add(row['selection_id'])
   if not moment(row['issued_at'])<=moment(f['sealed_at'])<=moment(forecast['captured_at'])<moment(row['starts_at']):raise ValueError('Forecast not captured pregame')
   oref=p['outcomes'].get(row['selection_id'])
   if oref is None:selected.append({'selection_id':row['selection_id'],'classification':'DATA_GAP','severity':'HIGH','repeatability':'UNKNOWN'});continue
   e=self.source(oref,as_of)
   if e['kind']!='OUTCOME' or e['status']!='FINAL' or e['participated'] is not True:raise ValueError('Final participation required')
   if any(e[k]!=row[k] for k in ('event_id','entity_id','sport','stat')):raise ValueError('Outcome contract binding')
   if e['starts_at']!=row['starts_at']:raise ValueError('Outcome start identity mismatch')
   if moment(e['starts_at']).astimezone(__import__('zoneinfo').ZoneInfo('America/New_York')).date().isoformat()!=f['event_date']:raise ValueError('Frozen event date mismatch')
   if moment(e['source_timestamp'])<moment(row['starts_at']):raise ValueError('Outcome before event')
   result=grade(row['side'],e['actual_result'],row['threshold'])
   selected.append({'selection_id':row['selection_id'],'classification':'SELECTED_LOSER' if result=='LOSS' else 'SELECTED_'+result,'severity':'HIGH' if result=='LOSS' else 'INFO','result':result,'evidence_hash':oref['raw_sha256'],'cause':'UNESTABLISHED','repeatability':'UNTESTED'})
  missed=[r['selection_id'] for r in h['rows'] if r['selection_id'] not in ids]
  return {'selected':selected,'missed_verified_winners_within_reviewed_scope':missed,'hindsight_complete':audit['complete_perfect'],
  'critical':any(x['severity']=='HIGH' for x in selected),'forecast_hash':p['forecast_seal'],'forecast_rewritten':False,
  'outcome_aware':True,'evidence_quality':'HASH_BOUND_SOURCES_NOT_INDEPENDENT_AUTHENTICATION','causal_claims':False,
  'required_validation':'BILL_INDEPENDENT_REVIEW_PENDING','audit_authority':'NOAH','parlay_causal_analysis':'NOT_IMPLEMENTED',
  'injury_causal_attribution':'REQUIRES_PREGAME_AVAILABILITY_RECORDS'}

def trigger(forge,event_id,event_type,payload,as_of,evidence_root):
 """Bounded event-to-existing-Forge scheduler adapter; no new daemon installed."""
 identity(event_id)
 if event_type=='SETTLED':
  tasks=[('ROCKY',{**payload,'requires':[]})]
 elif event_type in {'SOURCE_CAPTURED','AVAILABILITY_CHANGED','MODEL_CONTRADICTION'}:
  tasks=[(s,{'sources':payload['sources'],**({'required_facts':payload.get('required_facts',[])} if s=='HOP' else {})}) for s in ('CHILI','GOYA','HOP','PONYO')]
  tasks.append(('RUBY',{'requires':[event_id+':'+s for s,_ in tasks]}))
 else:raise ValueError('Unsupported guardian event trigger')
 ids=[]
 for service,data in tasks:
  jid=event_id+':'+service
  forge.enqueue(jid,'GUARDIAN_RUN',{'evidence_root':str(evidence_root),'data':{'service':service,'run_id':jid,'payload':data,'as_of':as_of},'route_handoffs':True})
  ids.append(jid)
 return {'event_id':event_id,'job_ids':ids,'daemon_installed':False}
