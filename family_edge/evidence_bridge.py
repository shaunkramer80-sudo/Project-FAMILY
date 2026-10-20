"""FL06 typed evidence bridge and immutable cycle journal.

Official-host provenance, transport custody, model accuracy and independent
approval are distinct. Hashes never authenticate a publisher or a reviewer.
"""
from pathlib import Path
from datetime import datetime,timezone,timedelta
from urllib.parse import urlparse
import urllib.request,urllib.error
import json,hashlib,sqlite3,base64,math
from .availability_guard import _bytes,digest,moment
from .exact_market_replay import write_once,read_seal
from .quoted_coa import pointer
from .breakthrough.intelligence import identity,outcome_keys,json_native

LANES={'ARCHIVED_TRACE','RECONSTRUCTED_REPLAY','AUTHENTIC_PREGAME'}
OFFICIAL={'nba.com','cdn.nba.com','api-web.nhle.com','nhl.com','gotigersgo.com','purduesports.com','gohuskies.com','tulanegreenwave.com'}
STAGES=('RUBY_INTAKE','VERNON_SEAL','JONNY_SEAL','BILL_REVIEW','PRISM_COMPARISON','SHADOW_COA','OFFICIAL_RESULTS','ROCKY_REPORT','BILL_FINDINGS','NOAH_AUDIT')
DEPS={'RUBY_INTAKE':[], 'VERNON_SEAL':['RUBY_INTAKE'],'JONNY_SEAL':['RUBY_INTAKE'],'BILL_REVIEW':['VERNON_SEAL','JONNY_SEAL'],'PRISM_COMPARISON':['BILL_REVIEW'],'SHADOW_COA':['PRISM_COMPARISON'],'OFFICIAL_RESULTS':['SHADOW_COA'],'ROCKY_REPORT':['OFFICIAL_RESULTS'],'BILL_FINDINGS':['ROCKY_REPORT'],'NOAH_AUDIT':['BILL_FINDINGS']}
REVIEWERS={'BILL_REVIEW':'BILL','BILL_FINDINGS':'BILL','NOAH_AUDIT':'NOAH'}

def clock():return datetime.now(timezone.utc).isoformat()
def official(url):
 u=urlparse(url);h=u.hostname or ''
 return u.scheme=='https' and not u.username and not u.password and (u.port in (None,443)) and any(h==d or h.endswith('.'+d) for d in OFFICIAL)

class EvidenceBridge:
 def __init__(self,root):
  self.root=Path(root);(self.root/'raw').mkdir(parents=True,exist_ok=True);(self.root/'records').mkdir(exist_ok=True)
 def retain(self,source_id,raw,meta):
  identity(source_id)
  fields={'url','captured_at','effective_at','media_type','kind','custody','event_id','sport','protected'}
  if set(meta)!=fields or meta['protected'] is not False:raise ValueError('Exact authorized evidence metadata required')
  if not isinstance(raw,bytes) or not raw:raise ValueError('Original retained bytes required')
  if meta['kind'] not in {'FINAL_SCORE','PLAYER_STATS','AVAILABILITY','QUOTE','PREGAME_CONTEXT'}:raise ValueError('Unsupported evidence kind')
  if meta['custody'] not in {'RAW_PUBLISHER_BODY_IMPORT','RETRIEVAL_EXCERPT'}:raise ValueError('Unknown custody; no fabricated authenticated capture')
  if moment(meta['captured_at'])>moment(clock()):raise ValueError('Future capture')
  if meta['effective_at'] is not None and moment(meta['effective_at'])>moment(meta['captured_at']):raise ValueError('Effective source time after capture')
  sha=hashlib.sha256(raw).hexdigest();p=self.root/'raw'/sha
  if not p.exists():
   with p.open('xb') as f:f.write(raw)
  body={**meta,'source_id':source_id,'sha256':sha,'raw_path':'raw/'+sha,'retained_at':clock(),'official_host':official(meta['url']),'transport_authentication':'NOT_ESTABLISHED_BY_IMPORT','publisher_signature_verified':False}
  dest=self.root/'records'/(source_id+'.json')
  if dest.exists():
   old=read_seal(dest)['body'];compare={k:old[k] for k in meta}
   if compare!=meta or old['sha256']!=sha:raise ValueError('Immutable source conflict')
   return old
  write_once(dest,body);return body
 def record(self,sid):
  identity(sid);s=read_seal(self.root/'records'/(sid+'.json'))['body'];_bytes(self.root,s['raw_path'],s['sha256']);return s
 def capture_http(self,source_id,url,kind,event_id,sport,*,timeout=10):
  """Actual HTTPS transport adapter; redirect targets are checked before following."""
  if not official(url):raise ValueError('Official allowlisted HTTPS endpoint required')
  if type(timeout) not in (int,float) or not 0<timeout<=30:raise ValueError('Bounded timeout')
  class NoRedirect(urllib.request.HTTPRedirectHandler):
   def redirect_request(self,*args,**kwargs):raise ValueError('Redirect requires explicit reviewed destination')
  at=clock()
  try:
   request=urllib.request.Request(url,headers={'User-Agent':'FAMILY-EvidenceBridge/1.0'})
   with urllib.request.build_opener(NoRedirect()).open(request,timeout=timeout) as r:
    raw=r.read(10000001)
    if len(raw)>10000000:raise ValueError('Evidence response exceeds size limit')
    media=r.headers.get('Content-Type','application/octet-stream')
   result=self.retain(source_id,raw,{'url':url,'captured_at':clock(),'effective_at':None,'media_type':media,'kind':kind,'custody':'RAW_PUBLISHER_BODY_IMPORT','event_id':event_id,'sport':sport,'protected':False})
   return {'status':'CAPTURED','source_id':source_id,'sha256':result['sha256'],'https_response_observed':True,'publisher_signature_verified':False}
  except Exception as e:
   packet={'source_id':source_id,'url':url,'attempted_at':at,'status':'UNKNOWN_CAPTURE_FAILED','error':str(e),'retryable':isinstance(e,(TimeoutError,urllib.error.URLError))}
   path=self.root/'records'/(source_id+'.failed.'+digest(packet)[:12]+'.json');write_once(path,packet);return packet
 def final_score(self,source_id,contract,mapping):
  s=self.record(source_id)
  base={'selection_id':contract['selection_id'],'source_id':source_id,'source_sha256':s['sha256'],'status':'UNKNOWN','reasons':[],'official_host':s['official_host'],'effective_at':s['effective_at'],'captured_at':s['captured_at']}
  if not s['official_host']:base['reasons'].append('UNVERIFIED_OFFICIAL_ORIGIN')
  if s['custody']!='RAW_PUBLISHER_BODY_IMPORT':base['reasons'].append('EXCERPT_NOT_RAW_PUBLISHER_RESULT')
  if s['kind']!='FINAL_SCORE' or s['event_id']!=contract['provider_event_id'] or s['sport']!=contract['sport']:base['reasons'].append('EVENT_OR_KIND_UNBOUND')
  if base['reasons']:return base
  raw=json.loads(_bytes(self.root,s['raw_path'],s['sha256']))
  fields={'provider_event_id','starts_at','final_status','selected_team_id','opponent_team_id','score','opponent_score'}
  if set(mapping)!=fields:raise ValueError('Exact provider score pointer mapping required')
  values={k:pointer(raw,p) for k,p in mapping.items()}
  if str(values['provider_event_id'])!=str(contract['provider_event_id']) or str(values['selected_team_id'])!=str(contract['selected_team_id']) or str(values['opponent_team_id'])!=str(contract['opponent_team_id']):raise ValueError('Primary result identity mismatch')
  if moment(values['starts_at'])!=moment(contract['starts_at']) or values['final_status'] not in {'FINAL','OFF','Final','STATUS_FINAL'}:raise ValueError('Event start/final status mismatch')
  if moment(values['starts_at']).astimezone(__import__('zoneinfo').ZoneInfo('America/New_York')).date().isoformat()!=contract['event_date']:raise ValueError('Wrong event date')
  a,b=values['score'],values['opponent_score']
  if any(type(x) not in (int,float) or not math.isfinite(x) or x<0 for x in (a,b)):raise ValueError('Finite final scores required')
  if moment(s['captured_at'])<moment(values['starts_at']):raise ValueError('Final result captured before start')
  return {**base,'status':'SOURCE_BOUND_FINAL','score':a,'opponent_score':b,'on_field_result':'WIN' if a>b else 'LOSS' if a<b else 'TIE_RULES_UNKNOWN','sportsbook_settlement':'UNKNOWN','authentication_limit':'Imported bytes are not independent transport authentication'}
 def reconcile_finals(self,requests):
  rows=[self.final_score(**r) for r in requests]
  bound=[r for r in rows if r['status']=='SOURCE_BOUND_FINAL']
  if len({r['selection_id'] for r in rows})>1:raise ValueError('Reconcile one exact selection only')
  distinct={(r['score'],r['opponent_score']) for r in bound}
  return {'status':'DISPUTED' if len(distinct)>1 else 'SOURCE_BOUND_FINAL' if bound else 'UNKNOWN','sources':rows,'unresolved_sources':len(rows)-len(bound),'historical_records_rewritten':False}
 def player_stat(self,source_id,contract,mapping):
  if contract['sport']=='CFB':raise ValueError('College player props excluded')
  s=self.record(source_id)
  if s['event_id']!=contract['provider_event_id'] or s['sport']!=contract['sport']:raise ValueError('Player source event/sport mismatch')
  if s['custody']!='RAW_PUBLISHER_BODY_IMPORT' or not s['official_host'] or s['kind']!='PLAYER_STATS':return {'status':'UNKNOWN','reason':'PRIMARY_RAW_PLAYER_STATS_REQUIRED'}
  raw=json.loads(_bytes(self.root,s['raw_path'],s['sha256']));v={k:pointer(raw,p) for k,p in mapping.items()}
  required={'provider_event_id','player_id','stat','value','participated','final_status','starts_at'}
  if set(v)!=required or str(v['provider_event_id'])!=str(contract['provider_event_id']) or str(v['player_id'])!=str(contract['player_id']) or v['stat']!=contract['stat'] or moment(v['starts_at'])!=moment(contract['starts_at']):raise ValueError('Player/stat identity mismatch')
  if v['participated'] is not True or v['final_status'] not in {'FINAL','OFF','Final','STATUS_FINAL'}:return {'status':'UNKNOWN','reason':'PARTICIPATION_OR_FINAL_UNCONFIRMED'}
  if moment(s['captured_at'])<moment(v['starts_at']):raise ValueError('Player final captured before start')
  if type(v['value']) not in (int,float) or not math.isfinite(v['value']):raise ValueError('Finite stat required')
  return {'status':'SOURCE_BOUND_PLAYER_STAT','value':v['value'],'source_sha256':s['sha256'],'sportsbook_settlement':'UNKNOWN'}
 def nhl_player_stat(self,source_id,contract):
  """Native NHL boxscore adapter; participation requires positive recorded TOI."""
  s=self.record(source_id)
  if contract['sport']!='NHL' or s['sport']!='NHL' or s['event_id']!=contract['provider_event_id']:raise ValueError('NHL event identity required')
  if not s['official_host'] or s['custody']!='RAW_PUBLISHER_BODY_IMPORT' or s['kind'] not in {'FINAL_SCORE','PLAYER_STATS'}:return {'status':'UNKNOWN','reason':'PRIMARY_RAW_NHL_REQUIRED'}
  raw=json.loads(_bytes(self.root,s['raw_path'],s['sha256']))
  if str(raw['id'])!=str(contract['provider_event_id']) or moment(raw['startTimeUTC'])!=moment(contract['starts_at']):raise ValueError('NHL raw event mismatch')
  if raw['gameState'] not in {'OFF','FINAL'} or moment(s['captured_at'])<moment(raw['startTimeUTC']):return {'status':'UNKNOWN','reason':'FINAL_UNCONFIRMED'}
  if contract['stat'] not in {'goals','assists','points','sog','hits','blockedShots'}:raise ValueError('Unsupported exact NHL skater stat')
  players=[p for team in raw['playerByGameStats'].values() for group in ('forwards','defense') for p in team.get(group,[]) if str(p['playerId'])==str(contract['player_id'])]
  if len(players)!=1:return {'status':'UNKNOWN','reason':'UNIQUE_PLAYER_RECORD_MISSING'}
  player=players[0];toi=player.get('toi','');parts=toi.split(':')
  if len(parts)!=2 or not all(x.isdigit() for x in parts) or not 0<=int(parts[1])<60 or int(parts[0])*60+int(parts[1])<=0:return {'status':'UNKNOWN','reason':'PARTICIPATION_UNCONFIRMED'}
  v=player.get(contract['stat'])
  if type(v) not in (int,float) or not math.isfinite(v) or v<0:raise ValueError('Invalid NHL final statistic')
  return {'status':'SOURCE_BOUND_PLAYER_STAT','provider_event_id':str(raw['id']),'player_id':str(player['playerId']),'stat':contract['stat'],'value':v,'participation_basis':'POSITIVE_OFFICIAL_TOI','source_id':source_id,'source_sha256':s['sha256'],'sportsbook_settlement':'UNKNOWN'}
 def context(self,source_id,contract,as_of,max_age_seconds=900):
  if type(max_age_seconds) is not int or max_age_seconds<=0:raise ValueError('Positive freshness policy required')
  s=self.record(source_id);reasons=[]
  if s['event_id']!=contract['provider_event_id'] or s['sport']!=contract['sport']:reasons.append('EVENT_UNBOUND')
  if s['kind'] not in {'AVAILABILITY','PREGAME_CONTEXT'}:reasons.append('NOT_PREGAME_CONTEXT')
  if s['effective_at'] is None:reasons.append('EFFECTIVE_TIME_UNKNOWN')
  elif not 0<=(moment(as_of)-moment(s['effective_at'])).total_seconds()<=max_age_seconds:reasons.append('STALE_OR_FUTURE_CONTEXT')
  if not moment(s['captured_at'])<=moment(as_of)<moment(contract['starts_at']):reasons.append('NOT_AVAILABLE_PREGAME')
  if outcome_keys(json.loads(_bytes(self.root,s['raw_path'],s['sha256']))):reasons.append('OUTCOME_LEAKAGE')
  return {'status':'UNKNOWN' if reasons else 'SOURCE_BOUND_CONTEXT_NOT_RELEASED','reasons':reasons,'source_sha256':s['sha256']}

class CycleJournal:
 def __init__(self,root,layers,*,adapters=None):
  self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.layers=layers
  from .canonical_bridge import CanonicalAdapters
  if adapters is not None and (type(adapters) is not CanonicalAdapters or adapters.layers is not layers):raise ValueError("Canonical adapters must bind the same configuration object")
  self.adapters=adapters
  if set(layers)!={'roles','permissions','interfaces','workflow'} or any(not x.get('version') for x in layers.values()):raise ValueError('Four separately versioned configuration layers required')
  with self.db() as c:c.executescript('CREATE TABLE IF NOT EXISTS cycles(id TEXT PRIMARY KEY,body TEXT);CREATE TABLE IF NOT EXISTS stages(cycle_id TEXT,stage TEXT,body TEXT,PRIMARY KEY(cycle_id,stage));CREATE TABLE IF NOT EXISTS logs(seq INTEGER PRIMARY KEY AUTOINCREMENT,cycle_id TEXT,at TEXT,body TEXT);')
 def db(self):
  c=sqlite3.connect(self.root/'cycles.sqlite3');c.row_factory=sqlite3.Row;return c
 def register(self,case):
  identity(case['id'])
  if set(case)!={'id','event_id','starts_at','lane'} or case['lane'] not in LANES:raise ValueError('Explicit cycle identity and lane required')
  body={**case,'created_at':clock(),'configuration_hashes':{k:digest(v) for k,v in self.layers.items()},'seven_day_trial_started':False}
  if case['lane']=='AUTHENTIC_PREGAME' and moment(body['created_at'])>=moment(case['starts_at']):raise ValueError('No backdated authentic pregame cycle')
  with self.db() as c:
   old=c.execute('SELECT body FROM cycles WHERE id=?',(case['id'],)).fetchone()
   if old:
    v=json.loads(old['body'])
    if any(v[k]!=case[k] for k in case):raise ValueError('Immutable cycle conflict')
    return v
   c.execute('INSERT INTO cycles VALUES(?,?)',(case['id'],json.dumps(body,sort_keys=True)));return body
 def append(self,cycle_id,stage,artifact,*,root,review_signature=None):
  try:return self._append(cycle_id,stage,artifact,root=root,review_signature=review_signature)
  except Exception as exc:
   with self.db() as c:c.execute('INSERT INTO logs(cycle_id,at,body) VALUES(?,?,?)',(cycle_id,clock(),json.dumps({'kind':'REJECTED','stage':stage,'error':str(exc),'artifact_hash':artifact.get('sha256')},sort_keys=True)))
   raise
 def _append(self,cycle_id,stage,artifact,*,root,review_signature=None):
  if stage not in STAGES:raise ValueError('Unknown stage')
  raw=_bytes(root,artifact['path'],artifact['sha256']);body=json.loads(raw);at=clock()
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT body FROM cycles WHERE id=?',(cycle_id,)).fetchone()
   if row is None:raise ValueError('Unknown cycle')
   case=json.loads(row['body']);done={r['stage']:json.loads(r['body']) for r in c.execute('SELECT stage,body FROM stages WHERE cycle_id=?',(cycle_id,))}
   if any(digest(self.layers[k])!=v for k,v in case['configuration_hashes'].items()):raise ValueError('Configuration changed within cycle')
   if stage in done:
    if done[stage]['artifact_hash']!=artifact['sha256']:raise ValueError('Immutable stage conflict')
    return done[stage]
   if set(DEPS[stage])-set(done):raise ValueError('Stage dependencies incomplete')
   if body.get('event_id')!=case['event_id'] or body.get('lane')!=case['lane']:raise ValueError('Artifact event/lane mismatch')
   if stage not in {'OFFICIAL_RESULTS','ROCKY_REPORT','BILL_FINDINGS','NOAH_AUDIT'} and moment(at)>=moment(case['starts_at']) and case['lane']=='AUTHENTIC_PREGAME':raise ValueError('Pregame stage reached after event start')
   if not body.get('issued_at') or moment(body['issued_at'])>moment(at):raise ValueError('Artifact issue clock invalid')
   canonical=None
   if stage in {'VERNON_SEAL','JONNY_SEAL','PRISM_COMPARISON','OFFICIAL_RESULTS'}:
    if self.adapters is not None:canonical=self.adapters.verify(stage,body,case,done,at)
    elif case['lane']=='AUTHENTIC_PREGAME':raise ValueError('UNKNOWN: authenticated canonical stage adapter not yet connected; caller labels cannot certify cycle')
   if stage=='SHADOW_COA' and case['lane']=='AUTHENTIC_PREGAME':raise ValueError('UNKNOWN: signed ethics/security/FORTRESS and approved renderer adapter not connected')
   if stage in {'VERNON_SEAL','JONNY_SEAL'}:
    if outcome_keys(body) or body.get('owner')!=stage.split('_')[0] or body.get('opponent_forecast_seen') is not False or body.get('market_inputs_used') is not False:raise ValueError('Independent market-blind forecast binding required')
    if not body.get('model_sha256') or not body.get('input_hashes') or not isinstance(body.get('predictions'),list) or not body['predictions']:raise ValueError('Actual source-bound model forecasts required')
   if stage in REVIEWERS:
    reviewer=REVIEWERS[stage];keys=self.layers['permissions'].get('review_keys',{});entry=keys.get(reviewer)
    if not entry or not review_signature:raise ValueError('Independent authenticated review unavailable; UNKNOWN')
    if body.get('reviewer')!=reviewer or set(body.get('reviewed_hashes',[]))!={done[d]['artifact_hash'] for d in DEPS[stage]}:raise ValueError('Review not bound to prerequisite artifacts')
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if isinstance(entry,dict):
     if entry.get('environment')!=('PRODUCTION' if case['lane']=='AUTHENTIC_PREGAME' else 'TEST_ONLY'):raise ValueError('Review key environment cannot authorize this evaluation lane')
     entry=entry['public_key']
    elif case['lane']=='AUTHENTIC_PREGAME':raise ValueError('Production review key requires explicit enrollment environment')
    if moment(body['issued_at'])<max(moment(done[d]['received_at']) for d in DEPS[stage]):raise ValueError('Review predates prerequisite receipt')
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(entry)).verify(base64.b64decode(review_signature,validate=True),raw)
    if body.get('status')!='PASS':raise ValueError('Independent reviewer did not pass')
   if stage=='PRISM_COMPARISON':
    latest=max(moment(done[s]['received_at']) for s in ('VERNON_SEAL','JONNY_SEAL'))
    if moment(body['quote_captured_at'])<=latest or moment(body['quote_captured_at'])>=moment(case['starts_at']):raise ValueError('PRISM quote must follow actual forecast seals and precede event')
    if body.get('book')!='Hard Rock Bet' or body.get('evidence_source_id') is None:raise ValueError('Actual Hard Rock comparison evidence required')
    if set(body.get('forecast_hashes',[]))!={done[s]['artifact_hash'] for s in ('VERNON_SEAL','JONNY_SEAL')}:raise ValueError('PRISM forecast binding mismatch')
   if stage=='SHADOW_COA' and (body.get('shadow_mode') is not True or body.get('wager_authorized') is not False):raise ValueError('Shadow only; no automatic wagering')
   if stage=='OFFICIAL_RESULTS' and (body.get('evidence_status')!='SOURCE_BOUND_FINAL' or moment(at)<moment(case['starts_at'])):raise ValueError('Source-bound postgame results required')
   receipt={'canonical_verification':canonical,'stage':stage,'artifact_hash':artifact['sha256'],'received_at':at,'issued_at':body['issued_at'],'lane':case['lane']}
   if stage in done:
    if done[stage]['artifact_hash']!=artifact['sha256']:raise ValueError('Immutable stage conflict')
    return done[stage]
   c.execute('INSERT INTO stages VALUES(?,?,?)',(cycle_id,stage,json.dumps(receipt,sort_keys=True)));c.execute('INSERT INTO logs(cycle_id,at,body) VALUES(?,?,?)',(cycle_id,at,json.dumps(receipt)));return receipt
 def status(self,cycle_id):
  with self.db() as c:
   case=json.loads(c.execute('SELECT body FROM cycles WHERE id=?',(cycle_id,)).fetchone()['body']);done=[r['stage'] for r in c.execute('SELECT stage FROM stages WHERE cycle_id=?',(cycle_id,))]
  return {'id':cycle_id,'lane':case['lane'],'completed_stages':done,'pending_stages':[s for s in STAGES if s not in done],'complete':set(done)==set(STAGES),'authentic_completed_day':case['lane']=='AUTHENTIC_PREGAME' and set(done)==set(STAGES),'seven_day_trial_started':False,'automatic_wagering':False}
