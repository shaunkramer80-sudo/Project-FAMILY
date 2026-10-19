"""Vernon/EDGE versus Jonny/RED TEAM. Side-scoped API and two-seal reveal barrier.
This is functional compartment separation, not OS isolation or authenticated humans.
"""
from pathlib import Path
from datetime import datetime,timezone
import json
from .availability_guard import digest,moment,_bytes
from .breakthrough.intelligence import identity,json_native,outcome_keys
from .original_lines import OriginalLineEngine,ORIGINAL_FIELDS,market_keys
from .exact_market_replay import write_once,read_seal
SIDES={'VERNON':'EDGE','JONNY':'RED_TEAM'}

class BlindBattle:
 def __init__(self,root,evidence_root):self.root=Path(root);self.evidence_root=evidence_root
 def _case(self,case_id):identity(case_id);return read_seal(self.root/case_id/'case.json')['body']
 def register(self,case):
  fields={'case_id','event_id','cutoff','starts_at','mode','feature_names'}
  if set(case)!=fields or not json_native(case):raise ValueError('Exact battle case schema required')
  identity(case['case_id']);identity(case['event_id'])
  if case['mode'] not in {'PROSPECTIVE','HISTORICAL_RECONSTRUCTION','SYNTHETIC_DEMO'} or moment(case['cutoff'])>=moment(case['starts_at']):raise ValueError('Explicit mode and pregame cutoff required')
  if case['mode']=='PROSPECTIVE' and moment(case['starts_at'])<=datetime.now(timezone.utc):raise ValueError('Past battle cannot be prospective')
  if set(case['feature_names'])!=set(SIDES) or any(not isinstance(v,list) or not v or len(v)!=len(set(v)) or any(not isinstance(k,str) or not k for k in v) for v in case['feature_names'].values()):raise ValueError('Separate explicit side feature protocols required')
  return write_once(self.root/case['case_id']/'case.json',case)
 def publish(self,case_id,message):
  c=self._case(case_id);fields={'message_id','channel','event_id','information_at','payload','source_refs','outcome_aware'}
  if set(message)!=fields or not json_native(message) or message['outcome_aware'] is not False or outcome_keys(message['payload']) or market_keys(message['payload']):raise ValueError('Pregame market-blind evidence only')
  identity(message['message_id'])
  if message['channel'] not in {'COMMON','EDGE','RED_TEAM'} or message['event_id']!=c['event_id'] or moment(message['information_at'])>moment(c['cutoff']):raise ValueError('Channel/event/cutoff mismatch')
  if not isinstance(message['payload'],dict) or set(message['payload'])!={'features','note'} or not isinstance(message['payload']['features'],dict) or not isinstance(message['payload']['note'],str):raise ValueError('Typed side evidence payload required')
  if not message['source_refs']:raise ValueError('Bound source evidence required')
  for s in message['source_refs']:
   if set(s)!={'source_id','published_at','retrieved_at','raw_path','raw_sha256'}:raise ValueError('Exact battle source reference required')
   _bytes(self.evidence_root,s['raw_path'],s['raw_sha256'])
   limit=datetime.now(timezone.utc) if c['mode']=='HISTORICAL_RECONSTRUCTION' else moment(message['information_at'])
   if not moment(s['published_at'])<=moment(s['retrieved_at'])<=limit:raise ValueError('Battle source time invalid')
  # No late side intel changes a side's already sealed input envelope.
  affected=SIDES if message['channel']=='COMMON' else [side for side,ch in SIDES.items() if ch==message['channel']]
  if any((self.root/case_id/(side+'.seal.json')).exists() for side in affected):raise ValueError('Evidence envelope frozen for affected sealed side')
  return write_once(self.root/case_id/'messages'/(message['message_id']+'.json'),message)
 def packet(self,case_id,side):
  if side not in SIDES:raise ValueError('Explicit authorized side required')
  c=self._case(case_id);messages=[];features={};sources=[]
  for p in sorted((self.root/case_id/'messages').glob('*.json')):
   m=read_seal(p)['body']
   if m['channel'] not in {'COMMON',SIDES[side]}:continue
   for s in m['source_refs']:_bytes(self.evidence_root,s['raw_path'],s['raw_sha256'])
   for key,value in m['payload']['features'].items():
    if key in features and features[key]!=value:raise ValueError('Contradictory evidence must be resolved before side forecasting')
    features[key]=value
   sources.extend(m['source_refs']);messages.append(m)
  names=c['feature_names'][side]
  if set(names)-set(features):raise ValueError('Required side features missing')
  body={'case_id':case_id,'event_id':c['event_id'],'side':side,'channel':SIDES[side],'cutoff':c['cutoff'],'starts_at':c['starts_at'],'mode':c['mode'],'features':{k:features[k] for k in names},'messages':messages,'source_refs':sources,'opponent_forecast_included':False,'isolation':'API_SCOPED_NOT_OS_SANDBOXED'}
  return {'body':body,'sha256':digest(body)}
 def seal(self,case_id,side,original_root,prediction_id,packet_hash):
  packet=self.packet(case_id,side)
  if packet['sha256']!=packet_hash:raise ValueError('Side evidence changed since forecast input')
  identity(prediction_id);original=read_seal(Path(original_root)/(prediction_id+'.original.json'));b=original['body'];c=self._case(case_id)
  if b['owner']!=side or b['event_id']!=c['event_id'] or b['starts_at']!=c['starts_at'] or b['generated_at']!=c['cutoff'] or b['features']!=packet['body']['features'] or b['mode']!=c['mode']:raise ValueError('Side forecast/input/event/owner mismatch')
  allowed={r['raw_sha256'] for r in packet['body']['source_refs']}
  if b['model_source']['raw_sha256'] not in allowed or any(r['raw_sha256'] not in allowed for r in b['input_sources']):raise ValueError('Forecast uses sources outside side envelope')
  OriginalLineEngine(original_root,self.evidence_root).generate({k:b[k] for k in ORIGINAL_FIELDS},_reuse_existing=True)
  return write_once(self.root/case_id/(side+'.seal.json'),{'side':side,'original_root':str(original_root),'prediction_id':prediction_id,'original_hash':original['sha256'],'packet_hash':packet_hash,'sealed_at':datetime.now(timezone.utc).isoformat(),'review_of_own_work_is_independent':False})
 def reveal(self,case_id):
  c=self._case(case_id);bodies={}
  for side in SIDES:
   p=self.root/case_id/(side+'.seal.json')
   if not p.exists():raise ValueError('Both side forecasts must seal before reveal')
   binding=read_seal(p)['body'];original=read_seal(Path(binding['original_root'])/(binding['prediction_id']+'.original.json'))
   if original['sha256']!=binding['original_hash'] or self.packet(case_id,side)['sha256']!=binding['packet_hash']:raise ValueError('Sealed battle evidence changed')
   bodies[side]=original['body']
  return {'case_id':case_id,'forecasts':bodies,'adjudicator':'BILL_VALIDATION_FUNCTION_NOT_AUTHENTICATED_REVIEW','released_to_market':False,'independent_confirmation':False,'functional_blinding_only':True}

 def adjudicate(self,case_id):
  revealed=self.reveal(case_id);forecasts=revealed['forecasts'];bindings=[]
  for side in SIDES:
   bindings.append(read_seal(self.root/case_id/(side+'.seal.json'))['body'])
  a=forecasts['VERNON'].get('game');b=forecasts['JONNY'].get('game');gap=abs(a['home_victory']['win']-b['home_victory']['win']) if a and b else None
  result={'case_id':case_id,'decision':'RETAIN_BOTH_FOR_MARKET_RESEARCH','policy':'No winner asserted without independent prior validation; disagreement retained','forecast_bindings':bindings,'home_win_probability_disagreement':gap,'unresolved_disagreement':bool(gap is None or gap>0),'adjudicator':'BILL_FUNCTION_NOT_AUTHENTICATED_HUMAN_REVIEW','adjudicated_at':datetime.now(timezone.utc).isoformat(),'approved_for_wagering':False,'ready_for_market_research':True}
  return write_once(self.root/case_id/'adjudication.json',result)
 def prism_handoff(self,case_id):
  adjudication=read_seal(self.root/case_id/'adjudication.json');self.reveal(case_id)
  result={'case_id':case_id,'battle_root':str(self.root),'adjudication_hash':adjudication['sha256'],'adjudication_path':str(self.root/case_id/'adjudication.json'),'decision':adjudication['body']['decision'],'forecast_bindings':adjudication['body']['forecast_bindings'],'unresolved_disagreement':adjudication['body']['unresolved_disagreement'],'ready_for_market_research':True,'approved_for_wagering':False,'sealed_at':datetime.now(timezone.utc).isoformat(),'destination':'PRISM'}
  return write_once(self.root/case_id/'prism_handoff.json',result)
