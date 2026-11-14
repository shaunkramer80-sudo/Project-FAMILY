"""FL314: immutable internal pilot pack; never a contract or client delivery."""
from pathlib import Path
import hashlib,json
from .domain import identifier,digest
from .exact_market_replay import write_once,read_seal

def build_kit(root,kit_id,spec):
 identifier(kit_id)
 if spec.get('classification')!='INTERNAL_REVIEW_ONLY' or spec.get('client') is not None:raise ValueError('Unqualified internal sample only')
 if type(spec.get('internal_minutes')) is not int or not 1<=spec['internal_minutes']<=90:raise ValueError('Bounded internal sample required')
 if spec.get('accepted_price_cents') is not None or spec.get('revenue_booked_cents')!=0 or spec.get('external_actions')!=0:raise ValueError('No accepted terms, revenue or external action implied')
 if not spec.get('source_pins') or not spec.get('acceptance_checks') or not spec.get('steps'):raise ValueError('Concrete source-linked process and acceptance checks required')
 p=Path(root)/kit_id
 if p.exists():
  old=read_seal(p/'SPEC.json')
  if old['body']!=spec:raise ValueError('Immutable kit; new id required')
  manifest=read_seal(p/'MANIFEST.json')['body']
  for name,sha in manifest['files'].items():
   f=p/name
   if f.is_symlink() or not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=sha:raise ValueError('Kit artifact changed')
  return manifest
 p.mkdir(parents=True,exist_ok=False);write_once(p/'SPEC.json',spec)
 text='# Process Map and Handoff Cleanup — internal sample\n\nNo client or accepted price. Prepared for SHAUN review.\n\n'
 text+='\n'.join(str(i+1)+'. '+step for i,step in enumerate(spec['steps']))+'\n\nAcceptance checks:\n'+ '\n'.join('- [ ] '+a for a in spec['acceptance_checks'])+'\n\nSuccess is not claimed until actually reviewed. No operational engineering certification.\n'
 (p/'PROCESS_AND_ACCEPTANCE.md').write_text(text)
 files={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in p.iterdir() if f.is_file()};manifest={'classification':'INTERNAL_REVIEW_ONLY','files':files,'source_pins':spec['source_pins'],'spec_sha256':digest(spec),'delivered_to_client':False,'external_actions':0};write_once(p/'MANIFEST.json',manifest);return manifest
