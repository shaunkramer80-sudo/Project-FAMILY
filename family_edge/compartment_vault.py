"""FL10 encrypted compartments. Deployment must authenticate sessions externally.

Injected scoped key providers are not a production KMS. Same-process/root compromise
is outside this prototype boundary. No key is written into vault records or exports.
"""
import os,json,base64
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .availability_guard import digest
from .breakthrough.intelligence import identity
from .exact_market_replay import write_once,read_seal

POLICY={
 'EVIDENCE':{'read':['GENESIS','NOAH','BILL'],'write':['GENESIS']},
 'CREATION':{'read':['CREATION'],'write':['CREATION']},
 'CHALLENGE':{'read':['CHALLENGE'],'write':['CHALLENGE']},
 'STRATEGY':{'read':['SHAY','NOAH','BILL'],'write':['SHAY']},
 'AUDIT':{'read':['NOAH','SHAY','BILL'],'write':['AUDIT_INTAKE']},
 'PERSONAL':{'read':['SHOTIME'],'write':['SHOTIME']},
 'PROTECTED':{'read':['HOLDOUT_CUSTODIAN'],'write':['HOLDOUT_CUSTODIAN']}}

class CompartmentVault:
 def __init__(self,root,principal,key_provider):
  self.root=Path(root);self.principal=principal;self.key_provider=key_provider
 def authorize(self,compartment,action):
  if compartment not in POLICY or self.principal not in POLICY[compartment][action]:raise PermissionError('Compartment access denied')
 def path(self,compartment,record):return self.root/identity(compartment)/(identity(record)+'.json')
 def put(self,compartment,record,body):
  self.authorize(compartment,'write');path=self.path(compartment,record)
  raw=json.dumps(body,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
  if path.exists():
   # Write retries compare authenticated plaintext without granting general read.
   prior=self._decrypt(compartment,record)
   if digest(prior)!=digest(body):raise ValueError('Immutable vault record')
   return {'record':record,'compartment':compartment,'status':'ALREADY_STORED'}
  aad=json.dumps([compartment,record],separators=(',',':')).encode();nonce=os.urandom(12)
  key=self.key_provider(compartment)
  if len(key)!=32:raise ValueError('AES256 key required')
  cipher=AESGCM(key).encrypt(nonce,raw,aad)
  write_once(path,dict(compartment=compartment,record=record,nonce=base64.b64encode(nonce).decode(),ciphertext=base64.b64encode(cipher).decode(),algorithm='AES256_GCM'))
  return {'record':record,'compartment':compartment,'status':'STORED'}
 def _decrypt(self,compartment,record):
  packet=read_seal(self.path(compartment,record))['body']
  if packet['compartment']!=compartment or packet['record']!=record:raise ValueError('Record identity mismatch')
  aad=json.dumps([compartment,record],separators=(',',':')).encode()
  return json.loads(AESGCM(self.key_provider(compartment)).decrypt(base64.b64decode(packet['nonce']),base64.b64decode(packet['ciphertext']),aad))
 def get(self,compartment,record):
  self.authorize(compartment,'read');return self._decrypt(compartment,record)

def scoped_keys(keys,allowed):
 """Demo provider. Production provider must live outside the worker process."""
 selected={k:keys[k] for k in allowed}
 def resolve(compartment):
  if compartment not in selected:raise PermissionError('Key unavailable in this compartment session')
  key=selected[compartment]
  if len(key)!=32:raise ValueError('Independent AES256 key required')
  return key
 return resolve


def shay_review(findings,responses):
 """Noah findings receive priority consideration; acknowledgment is not resolution."""
 ids=set();pending=[]
 for finding in findings:
  if set(finding)!={'id','source_hash','severity','issue'} or not finding['source_hash'] or not finding['issue']:raise ValueError('Evidence-linked finding required')
  if finding['id'] in ids:raise ValueError('Duplicate finding')
  ids.add(finding['id'])
  if finding['severity'] not in {'CRITICAL','MATERIAL','INFORMATIONAL'}:raise ValueError('Unknown severity')
  response=responses.get(finding['id'])
  if response is None or response.get('finding_hash')!=digest(finding) or not response.get('rationale'):
   pending.append(finding['id'])
 # This is a traceable draft response, not a claim Noah or Shay actually reviewed.
 return dict(priority_source='NOAH_AUDIT_FINDINGS',findings=findings,responses=responses,
  unaddressed=pending,status='HOLD_FOR_RESPONSE' if pending else 'DRAFT_RESPONSES_RECORDED',
  independent_resolution='PENDING',human_authentication=False,operational_release=False,
  convergence_electorate=['SHOTIME','CLINT','SHAY'],majority_threshold=2)
