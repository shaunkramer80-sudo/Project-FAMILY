"""Synthetic integration fixture only. No real forecasts, offers or approvals."""
import json,hashlib,base64
from pathlib import Path
from datetime import datetime,timezone,timedelta
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from family_edge.availability_guard import digest
from family_edge.original_lines import fit_score_model,score_draws,OriginalLineEngine
from family_edge.forge_battle import BlindBattle
from family_edge.canonical_bridge import CanonicalAdapters,signed_bytes
from family_edge.evidence_bridge import CycleJournal,EvidenceBridge
from family_edge.exact_market_replay import write_once

def now():return datetime.now(timezone.utc).isoformat()
class Fixture:
 def __init__(self,root):
  self.root=Path(root);self.start=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat();self.cutoff=(datetime.now(timezone.utc)-timedelta(seconds=10)).isoformat()
  self.case=dict(id='fixture_cycle',event_id='fixture_event',starts_at=self.start,lane='RECONSTRUCTED_REPLAY')
  self.keys={k:Ed25519PrivateKey.generate() for k in ('BILL','NOAH','CAPTURE')}
  public=lambda k:self.keys[k].public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()
  self.layers={'roles':{'version':'TEST_ONLY_ROLES'},'permissions':{'version':'TEST_ONLY_KEYS','review_keys':{k:{'public_key':public(k),'environment':'TEST_ONLY'} for k in ('BILL','NOAH')},'quote_authenticator_keys':{'fixture_capture':{'public_key':public('CAPTURE'),'environment':'TEST_ONLY','books':['Hard Rock Bet']}}},'interfaces':{'version':'TEST_ONLY_INTERFACES','canonical_bridge':{'version':'FL07_V1','paths':{'originals':'originals','battle':'battle','sources':'sources','bridge':'evidence'},'sampler':{'draws':100,'seed':71},'max_quote_age_seconds':900}},'workflow':{'version':'TEST_ONLY_WORKFLOW'}}
  self.adapters=CanonicalAdapters(self.root,self.layers);self.journal=CycleJournal(self.root/'journal',self.layers,adapters=self.adapters)
  self.journal.register(self.case);self.battle=BlindBattle(self.root/'battle',self.root/'sources');self.engine=OriginalLineEngine(self.root/'originals',self.root/'sources');self.bridge=EvidenceBridge(self.root/'evidence')
  self.features={'fatigue':2.0}
  self.battle.register(dict(case_id=self.case['id'],event_id=self.case['event_id'],cutoff=self.cutoff,starts_at=self.start,mode='SYNTHETIC_DEMO',feature_names={s:['fatigue'] for s in ('VERNON','JONNY')}))
  inp=self.source('features',self.features,self.cutoff)
  self.publish('common','COMMON',self.features,[inp])
  self.originals={}
  for side in ('VERNON','JONNY'):
   model=fit_score_model([{'fatigue':i} for i in range(12)],[[5+i%3,2+(i%2)] if side=='VERNON' else [2+(i%2),4+i%3] for i in range(12)],owner=side)
   ms=self.source(side+'_model',model,self.cutoff);self.publish(side+'_intel','EDGE' if side=='VERNON' else 'RED_TEAM',{},[ms])
   h,a=score_draws(model,self.features,**self.adapters.sampler);ds={'home_score':h,'away_score':a};weights=[1]*100
   dist=self.source(side+'_draws',{'distributions':ds,'weights':weights,'model_hash':ms['raw_sha256'],'features_hash':digest(self.features)},self.cutoff)
   r=dict(id=side+'_prediction',owner=side,mode='SYNTHETIC_DEMO',generated_at=self.cutoff,training_end_at='2020-01-01T00:00:00Z',latest_input_event_at='2020-01-02T00:00:00Z',starts_at=self.start,event_id=self.case['event_id'],league='NHL',matchup='SYNTHETIC teams only',scope={'period':'FULL_GAME','overtime':'INCLUDED','participation_basis':'UNCONDITIONAL','units':{'home_score':'goals','away_score':'goals'}},model_source=ms,input_sources=[inp],features=self.features,distribution_source=dist,distributions=ds,weights=weights,assumptions=['Synthetic fixture only; no real market offer, blind test day or reviewer approval'])
   self.originals[side]=self.engine.generate(r);self.battle.seal(self.case['id'],side,self.root/'originals',r['id'],self.battle.packet(self.case['id'],side)['sha256'])
 def source(self,id,body,at):
  p=self.root/'sources'/(id+'.json');p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(body));return dict(source_id=id,published_at=at,retrieved_at=at,raw_path=p.name,raw_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
 def publish(self,id,channel,features,refs):
  self.battle.publish(self.case['id'],dict(message_id=id,channel=channel,event_id=self.case['event_id'],information_at=self.cutoff,payload={'features':features,'note':'Synthetic input, no real event'},source_refs=refs,outcome_aware=False))
 def artifact(self,body):
  raw=json.dumps(body,sort_keys=True).encode();h=hashlib.sha256(raw).hexdigest();p=self.root/'envelopes'/(h+'.json');p.parent.mkdir(exist_ok=True)
  if not p.exists():p.write_bytes(raw)
  return dict(path=str(p.relative_to(self.root)),sha256=h),raw
 def append(self,stage,extra=None):
  body=dict(event_id=self.case['event_id'],lane=self.case['lane'],issued_at=now(),**(extra or {}));return self.append_body(stage,body)
 def append_body(self,stage,body):
  a,raw=self.artifact(body);signature=None
  if stage in {'BILL_REVIEW','BILL_FINDINGS','NOAH_AUDIT'}:
   role='NOAH' if stage=='NOAH_AUDIT' else 'BILL';signature=base64.b64encode(self.keys[role].sign(raw)).decode()
  return self.journal.append(self.case['id'],stage,a,root=self.root,review_signature=signature)
 def stages(self):
  with self.journal.db() as db:return {r['stage']:json.loads(r['body']) for r in db.execute('SELECT stage,body FROM stages')}
 def forecasts(self):
  self.append('RUBY_INTAKE',{'fixture_only':True})
  for s in ('VERNON','JONNY'):self.append_body(s+'_SEAL',self.adapters.forecast_envelope(self.case,s))
 def review(self,stage='BILL_REVIEW'):
  from family_edge.evidence_bridge import DEPS
  rows=self.stages();return self.append(stage,dict(reviewer='NOAH' if stage=='NOAH_AUDIT' else 'BILL',status='PASS',reviewed_hashes=[rows[d]['artifact_hash'] for d in DEPS[stage]],scope='TEST_ONLY_SIGNATURE_MECHANICS'))
 def prism_body(self):
  self.battle.adjudicate(self.case['id']);self.battle.prism_handoff(self.case['id']);at=now()
  q=dict(id='fixture_quote',event_id=self.case['event_id'],league='NHL',book='Hard Rock Bet',jurisdiction='FL',variable='home_margin',side='over',line=0.0,decimal_odds=2.0,settlement='TIE_VOID_FULL_GAME',quote_at=at,quote_kind='SOURCE_LINKED_BOOK_DISPLAY',scope={'period':'FULL_GAME','overtime':'INCLUDED','participation_basis':'UNCONDITIONAL'},units='goals')
  raw=json.dumps({'quote':q,'fixture_only':True}).encode();sid='fixture_quote_capture'
  s=self.bridge.retain(sid,raw,dict(url='https://example.invalid/fixture-not-a-book',captured_at=at,effective_at=at,media_type='application/json',kind='QUOTE',custody='RAW_PUBLISHER_BODY_IMPORT',event_id=self.case['event_id'],sport='NHL',protected=False))
  p=self.root/'sources/quote.json';p.write_bytes(raw);q['source']=dict(source_id=sid,published_at=at,retrieved_at=at,raw_path=p.name,raw_sha256=s['sha256'])
  rb=dict(kind='BOOK_CAPTURE',event_id=self.case['event_id'],source_id=sid,raw_sha256=s['sha256'],book='Hard Rock Bet',captured_at=at,effective_at=at)
  receipt=dict(body=rb,key_id='fixture_capture',signature=base64.b64encode(self.keys['CAPTURE'].sign(signed_bytes(rb))).decode());ra,_=self.artifact(receipt)
  comps={}
  for side in ('VERNON','JONNY'):
   pid=self.originals[side]['body']['id'];r=self.engine.collide(pid,[q],as_of=now());p=self.root/'originals'/(pid+'.collision.'+digest([q])[:16]+'.json');comps[side]={'path':str(p.relative_to(self.root)),'seal_hash':r['sha256']}
  return dict(event_id=self.case['event_id'],lane=self.case['lane'],issued_at=now(),battle_case_id=self.case['id'],book='Hard Rock Bet',quote_captured_at=at,evidence_source_id=sid,forecast_hashes=[self.stages()[s+'_SEAL']['artifact_hash'] for s in ('VERNON','JONNY')],comparisons=comps,quote_bindings={q['id']:{'source_id':sid,'receipt_path':ra['path'],'receipt_sha256':ra['sha256'],'quote_pointer':'/quote'}})
