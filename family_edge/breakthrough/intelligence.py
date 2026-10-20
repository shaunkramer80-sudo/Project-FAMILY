"""Bill's local, typed, append-only intelligence exchange.
Component labels are software origins, not authenticated human approvals.
"""
from dataclasses import dataclass,asdict
from pathlib import Path
import json,re
from ..availability_guard import digest,moment,_bytes
ACTORS={'GENESIS','NED','LENS','ORACLE','ORACLE_INVESTIGATOR','EDGE','RED_TEAM','VALIDATION','SHAY','PRISM','AYA','NOAH','JO','CLINT','FORTRESS'}
COMPARTMENTS={'PREGAME','FORECAST','DISCOVERY','POSTGAME','EVALUATION'}
KINDS={'EVIDENCE','HYPOTHESIS','CHALLENGE','REVISION','FORECAST','FINDING','VALIDATION','FAILURE_REVIEW'}

def identity(value):
 if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.:-]{0,119}',value):raise ValueError('Bounded explicit identity required')
 return value

def json_native(value):
 if value is None or type(value) in (str,int,bool):return True
 if type(value) is float:return __import__('math').isfinite(value)
 if type(value) is list:return all(json_native(x) for x in value)
 if type(value) is dict:return all(type(k) is str and json_native(v) for k,v in value.items())
 return False

def outcome_keys(value):
 if isinstance(value,dict):return any(any(t in str(k).lower() for t in ('outcome','actual_','final_score','winner','target_label','postgame')) or outcome_keys(v) for k,v in value.items())
 if isinstance(value,(list,tuple)):return any(outcome_keys(x) for x in value)
 return False

@dataclass(frozen=True)
class IntelligenceMessage:
 message_id:str
 origin:str
 event_id:str
 kind:str
 compartment:str
 created_at:str
 starts_at:str
 payload:dict
 source_refs:list
 uncertainty:list
 restrictions:dict
 hypothesis_id:str|None=None
 reply_to:str|None=None

def validate(message):
 body=asdict(message) if isinstance(message,IntelligenceMessage) else dict(message)
 if set(body)!={f.name for f in __import__('dataclasses').fields(IntelligenceMessage)}:raise ValueError('Exact typed intelligence message required')
 if not json_native(body):raise ValueError('Only JSON-native finite intelligence fields')
 identity(body['message_id']);identity(body['event_id'])
 if body['origin'] not in ACTORS or body['kind'] not in KINDS or body['compartment'] not in COMPARTMENTS:raise ValueError('Unknown typed origin/kind/compartment')
 moment(body['created_at']);moment(body['starts_at'])
 if not isinstance(body['payload'],dict) or not isinstance(body['source_refs'],list) or not isinstance(body['uncertainty'],list):raise ValueError('Typed payload/provenance/uncertainty required')
 restrictions=body['restrictions']
 if not isinstance(restrictions,dict) or set(restrictions)!={'outcome_aware','protected','research_only'} or not all(type(x) is bool for x in restrictions.values()):raise ValueError('Explicit boolean restrictions required')
 if body['compartment'] in {'POSTGAME','EVALUATION'} and not restrictions['outcome_aware']:raise ValueError('Outcome compartment cannot masquerade as pregame')
 if body['compartment'] in {'PREGAME','FORECAST'}:
  if restrictions['outcome_aware'] or outcome_keys(body['payload']) or moment(body['created_at'])>=moment(body['starts_at']):raise ValueError('Outcome-aware or late pregame message')
 for ref in body['source_refs']:
  if set(ref)!={'source_id','published_at','retrieved_at','raw_path','raw_sha256'}:raise ValueError('Exact source provenance fields required')
  identity(ref['source_id'])
  if not moment(ref['published_at'])<=moment(ref['retrieved_at'])<=moment(body['created_at']):raise ValueError('Source clocks exceed message availability')
 return body

class IntelligenceExchange:
 def __init__(self,root,evidence_root=None):
  self.root=Path(root);self.evidence_root=evidence_root
  for name in ('messages','deliveries','acks','forecasts','validation'):(self.root/name).mkdir(parents=True,exist_ok=True)
 def _write(self,folder,key,body):
  identity(key);path=self.root/folder/(key+'.json');packet={'body':body,'sha256':digest(body)}
  if path.exists():
   old=json.loads(path.read_text())
   if old!=packet:raise ValueError('Immutable record cannot be overwritten')
   return packet
  with path.open('x') as f:json.dump(packet,f,sort_keys=True,allow_nan=False)
  return packet
 def _read(self,folder,key):
  identity(key);p=self.root/folder/(key+'.json')
  if not p.exists():raise ValueError('Unknown intelligence record')
  packet=json.loads(p.read_text())
  if packet.get('sha256')!=digest(packet.get('body')):raise ValueError('Intelligence record changed')
  if folder=='messages':validate(packet['body'])
  return packet['body']
 def publish(self,message):
  body=validate(message)
  for ref in body['source_refs']:_bytes(self.evidence_root,ref['raw_path'],ref['raw_sha256'])
  if body['reply_to']:
   parent=self._read('messages',body['reply_to'])
   if any(parent['restrictions'][flag] and not body['restrictions'][flag] for flag in ('outcome_aware','protected','research_only')):raise ValueError('Ancestor restrictions cannot be downgraded')
   if parent['hypothesis_id']!=body['hypothesis_id'] or parent['event_id']!=body['event_id'] or moment(parent['created_at'])>moment(body['created_at']):raise ValueError('Research-loop reply identity/time mismatch')
   if body['kind']=='CHALLENGE' and (body['origin']!='RED_TEAM' or parent['origin']!='EDGE' or parent['kind'] not in {'HYPOTHESIS','REVISION'}):raise ValueError('Jonny challenges an exact Dan hypothesis/revision')
   if body['kind']=='REVISION' and (body['origin']!='EDGE' or parent['origin']!='RED_TEAM' or parent['kind']!='CHALLENGE'):raise ValueError('Dan revision must preserve Jonny challenge reference')
  elif body['kind'] in {'CHALLENGE','REVISION'}:raise ValueError('Research-loop reply reference required')
  receipt=self._write('messages',body['message_id'],body)
  validation=self.reconcile(body['event_id'],body['created_at'])
  return {**receipt,'validation_receipt':validation['sha256']}
 def route(self,message_id,recipient,as_of,*,forecast_id=None,cutoff=None):
  if recipient not in ACTORS:raise ValueError('Unknown intelligence destination')
  msg=self._read('messages',message_id)
  if moment(msg['created_at'])>moment(as_of):raise ValueError('Future message cannot be routed')
  usage='RESEARCH_RECONCILIATION'
  if recipient=='ORACLE':
   if msg['compartment'] not in {'PREGAME','FORECAST'} or msg['restrictions']['outcome_aware'] or msg['restrictions']['protected'] or outcome_keys(msg['payload']):raise ValueError('Outcome-aware/research compartment cannot enter pregame Oracle')
   if not forecast_id or not cutoff:raise ValueError('Explicit new forecast target/cutoff required')
   identity(forecast_id)
   if (self.root/'forecasts'/(forecast_id+'.json')).exists():raise ValueError('Cannot route new inputs into an already sealed forecast')
   if not moment(msg['created_at'])<=moment(cutoff)<=moment(as_of)<moment(msg['starts_at']):raise ValueError('Oracle source cutoff violates pregame clock')
   if not msg['source_refs']:raise ValueError('Oracle requires source-bound evidence')
   for ref in msg['source_refs']:_bytes(self.evidence_root,ref['raw_path'],ref['raw_sha256'])
   usage='CONTEXT_OR_COMPARISON_ONLY; NO_MODEL_OVERRIDE'
  body={'message_id':message_id,'message_sha256':digest(msg),'origin':msg['origin'],'recipient':recipient,'routed_at':as_of,'forecast_id':forecast_id,'cutoff':cutoff,'usage':usage,'restrictions':msg['restrictions'],'uncertainty':msg['uncertainty'],'authenticated_human_approval':False}
  key='delivery:'+digest(body);packet=self._write('deliveries',key,body);return {'delivery_id':key,**packet}
 def acknowledge(self,delivery_id,recipient,as_of):
  delivery=self._read('deliveries',delivery_id)
  if recipient!=delivery['recipient'] or moment(as_of)<moment(delivery['routed_at']):raise ValueError('Acknowledgment destination/time mismatch')
  return self._write('acks','ack:'+digest({'delivery':delivery_id,'recipient':recipient}),{'delivery_id':delivery_id,'message_sha256':delivery['message_sha256'],'recipient':recipient,'acknowledged_at':as_of,'receipt_kind':'SOFTWARE_RECEIPT_NOT_HUMAN_APPROVAL'})
 def seal_forecast(self,forecast_id,event_id,cutoff,payload,message_ids,*,issued_at):
  identity(forecast_id);identity(event_id);moment(cutoff)
  if not isinstance(payload,dict) or not json_native(payload) or outcome_keys(payload):raise ValueError('Only outcome-free forecast payload')
  inputs=[]
  if not message_ids:raise ValueError('Source messages required')
  for mid in message_ids:
   msg=self._read('messages',mid)
   if msg['event_id']!=event_id or msg['compartment'] not in {'PREGAME','FORECAST'} or msg['restrictions']['outcome_aware'] or msg['restrictions']['protected'] or not moment(msg['created_at'])<=moment(cutoff)<moment(msg['starts_at']):raise ValueError('Forecast source/compartment/cutoff mismatch')
   if not msg['source_refs'] or not moment(cutoff)<=moment(issued_at)<moment(msg['starts_at']):raise ValueError('Missing forecast evidence or invalid issue clock')
   for ref in msg['source_refs']:_bytes(self.evidence_root,ref['raw_path'],ref['raw_sha256'])
   delivered=False
   for path in (self.root/'deliveries').glob('*.json'):
    delivery=self._read('deliveries',path.stem)
    if delivery['message_id']==mid and delivery['recipient']=='ORACLE' and delivery['forecast_id']==forecast_id and delivery['cutoff']==cutoff and delivery['message_sha256']==digest(msg):
     ack_id='ack:'+digest({'delivery':path.stem,'recipient':'ORACLE'})
     if (self.root/'acks'/(ack_id+'.json')).exists():
      ack=self._read('acks',ack_id)
      delivered=moment(ack['acknowledged_at'])<=moment(issued_at)
      if delivered:break
   if not delivered:raise ValueError('Exact Oracle delivery acknowledgment missing')
   inputs.append({'message_id':mid,'sha256':digest(msg)})
  return self._write('forecasts',forecast_id,{'forecast_id':forecast_id,'event_id':event_id,'cutoff':cutoff,'issued_at':issued_at,'payload':payload,'source_messages':inputs,'model_independence_policy':'NO_MODEL_OVERRIDE_BY_EXCHANGE','auto_release':False})
 def reconcile(self,event_id,as_of):
  identity(event_id);messages=[];claims={}
  for path in sorted((self.root/'messages').glob('*.json')):
   msg=self._read('messages',path.stem)
   if msg['event_id']==event_id and moment(msg['created_at'])<=moment(as_of):messages.append(msg)
  for msg in messages:
   for claim in msg['payload'].get('claims',[]):
    if not isinstance(claim,dict) or not {'subject','attribute','value','context'}<=set(claim):raise ValueError('Malformed typed claim')
    key=(claim['subject'],claim['attribute']);claims.setdefault(key,[]).append((msg,claim))
  contradictions=[]
  for key,rows in claims.items():
   for i,(a,ca) in enumerate(rows):
    for b,cb in rows[i+1:]:
     if ca['value']==cb['value']:continue
     reason='DIFFERENT_ASSUMPTIONS' if ca['context']!=cb['context'] else 'MODEL_DISAGREEMENT' if key[1].endswith('probability') else 'INCOMPATIBLE_FACT_CLAIMS'
     contradictions.append({'subject':key[0],'attribute':key[1],'kind':reason,'messages':[a['message_id'],b['message_id']],'origins':[a['origin'],b['origin']],'resolution':'UNRESOLVED; preserve both sources and request evidence'})
  missing=[m['message_id'] for m in messages if not m['source_refs']];reasons=[]
  if any(c['kind']=='INCOMPATIBLE_FACT_CLAIMS' for c in contradictions):reasons.append('UNRESOLVED_FACT_CONFLICT')
  if missing:reasons.append('MISSING_SOURCE_EVIDENCE')
  if not messages:reasons.append('NO_EVENT_EVIDENCE')
  result={'owner':'BILL_CHIEF_VALIDATOR','event_id':event_id,'as_of':as_of,'message_ids':[m['message_id'] for m in messages],'contradictions':contradictions,'missing_evidence_messages':missing,'validation_status':'HOLD' if reasons else 'NO_DETECTED_CONFLICT_NOT_APPROVAL','hold_reasons':reasons,'research_may_continue':True,'review_procedure':'Collect missing originals; request Dan/Jonny competing explanations; append a superseding message and rerun validation','independent_authorities_preserved':['NOAH','JO','CLINT','FORTRESS'],'independent_validation_established':False,'automatic_promotion':False}
  return self._write('validation','validation:'+digest(result),result)
