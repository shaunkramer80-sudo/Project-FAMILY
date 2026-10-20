"""FL05 evidence trace: real history stays separate from reconstructed predictions.

An audit transcription can support descriptive on-field accounting, never an
independent model score, verified book settlement or historical blind forecast.
"""
from pathlib import Path
from itertools import combinations
import json,hashlib,math,re
from io import BytesIO
from zoneinfo import ZoneInfo
from .availability_guard import _bytes,digest,moment
from .quoted_coa import validate_quote
from .coa_contract import selection_id
from .exact_market_replay import write_once,read_seal

STAGES=('selection_origin','pregame_public_market','availability','original_forecast','battle_adjudication','hard_rock_offer','release','final_result','ticket_settlement')

def read_bound(root,ref):return json.loads(_bytes(root,ref['path'],ref['sha256']))

def parlay_replay(rows,sizes=(3,5,7,10)):
 """Enumerate a predeclared subset universe; not hypothetical ticket ROI/probability."""
 if len({r['selection_id'] for r in rows})!=len(rows):raise ValueError('Duplicate parlay universe selection')
 output={}
 for n in sizes:
  if type(n) is not int or not 2<=n<=10:raise ValueError('Supported leg count 2–10')
  tickets=[]
  for legs in combinations(rows,n):
   results=[r['on_field_result'] for r in legs]
   status='FAILED_ON_FIELD' if 'LOSS' in results else 'UNRESOLVED' if any(x!='WIN' for x in results) else 'ALL_LEGS_CLEARED'
   tickets.append({'selection_ids':[r['selection_id'] for r in legs],'event_ids':[r['provider_event_id'] for r in legs],'status':status})
  output[str(n)]={'combinations':len(tickets),'all_cleared':sum(t['status']=='ALL_LEGS_CLEARED' for t in tickets),'failed_on_field':sum(t['status']=='FAILED_ON_FIELD' for t in tickets),'unresolved':sum(t['status']=='UNRESOLVED' for t in tickets),'tickets':tickets,'joint_prediction':None,'expected_value':None,'payout':None,'inference':'OVERLAPPING_HINDSIGHT_COMBINATIONS_NOT_INDEPENDENT_BETS'}
 return output

def trace_day(request,evidence_root):
 root=Path(evidence_root);day=request['event_date'];audit=read_bound(root,request['audit']);slate=read_bound(root,request['slate']);sheet=read_bound(root,request['sheet']);acq=read_bound(root,request['acquisition'])
 if slate['day_eastern']!=day or sheet['day_eastern']!=day:raise ValueError('Wrong day inputs')
 primary_document=False
 if request.get('selection_pdf'):
  import pdfplumber
  ref=request['selection_pdf'];raw=_bytes(root,ref['path'],ref['sha256'])
  with pdfplumber.open(BytesIO(raw)) as pdf:text=pdf.pages[0].extract_text()
  extracted=[(team,int(price)) for team,price in re.findall(r'\b([A-Z]{2,4})\s+ML\s+(-\d+)',text)]
  expected=[(r['participant'],r['price']) for r in sorted(audit['rows'],key=lambda r:r['rank'])]
  if extracted!=expected:raise ValueError('Primary PDF selection/order/price mismatch')
  primary_document=True
 captures={x['sha256']:x for x in acq if x.get('status')=='CAPTURED'}
 rows=[];seen=set();ranks=set()
 for old in audit['rows']:
  # Do not blend research replacements into the original selection history.
  if old.get('model_probability') is not None:raise ValueError('Retained model probability requires original forecast adapter; cannot silently relabel')
  if old['family']!='moneyline':raise ValueError('This import adapter supports original team moneylines only')
  if old['league'] not in {'NBA','NHL','CFB','MLB','NFL','WNBA'}:raise ValueError('Unsupported sport')
  games=[g for g in slate['games'] if g['league']==old['league'] and old['participant'] in {g['home']['abbreviation'],g['away']['abbreviation']} and moment(g['starts_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()==day]
  if len(games)!=1:raise ValueError('Ambiguous/missing exact event binding')
  g=games[0];side='home' if old['participant']==g['home']['abbreviation'] else 'away';entity=g[side]
  row={'event_id':str(g['event_id']),'entity_id':'team:'+old['league']+':'+str(entity['id']),'sport':old['league'],'market':'moneyline','side':'moneyline','threshold':None,'stat':'score_margin'}
  sid=selection_id(row)
  if sid in seen or old['rank'] in ranks:raise ValueError('Duplicated original selection/rank')
  seen.add(sid);ranks.add(old['rank'])
  quotes=[q for q in sheet['quotes'] if q['league']==old['league'] and str(q['event_id'])==str(g['event_id']) and q['family']=='moneyline' and q['side']==side]
  checked=[]
  for q in quotes:
   capture=captures.get(q['source_sha256'])
   if capture is None or capture['captured_at']!=q['observed_at']:raise ValueError('Quote capture unbound')
   raw=_bytes(root,request['raw_prefix']+'/'+q['source_sha256'],q['source_sha256'])
   validate_quote(q,raw,g,q['observed_at'])
   checked.append({'price':q['price'],'book':q['book'],'captured_at':q['observed_at'],'source_sha256':q['source_sha256'],'source_url':q['source_url'],'source_scope':'ARCHIVED_PUBLIC_PREGAME_QUOTE_NOT_HARD_ROCK'})
  if len(checked)>1:raise ValueError('Conflicting public quotes require explicit selection')
  a,b=old.get('score'),old.get('opponent_score')
  if any(type(x) not in (int,float) or not math.isfinite(x) or x<0 for x in (a,b)):raise ValueError('Finite nonnegative final scores required')
  result='WIN' if a>b else 'LOSS' if a<b else 'TIE_RULES_UNVERIFIED'
  if result!=old['result']:raise ValueError('Archived result label contradicts score')
  # Model absence is not filled with a market-implied estimate.
  stages={s:'NOT_RECOVERED_OR_UNVERIFIED' for s in STAGES}
  stages.update(selection_origin='PRIMARY_DOCUMENT_CONTENT_CHECKED' if primary_document else 'SECONDARY_V6_PDF_TRANSCRIPTION',pregame_public_market='RAW_CAPTURE_CHECKED' if checked else 'MISSING',final_result='PRIOR_AUDIT_TRANSCRIPTION_NOT_INDEPENDENT_REVERIFICATION')
  rows.append({**row,'selection_id':sid,'provider_event_id':str(g['event_id']),'legacy_event_id':old['event_id'],'rank':old['rank'],'participant':old['participant'],'event_date':day,'starts_at':g['starts_at'],'original_v6_reference_price':old['price'],'public_pregame_quote':checked[0] if checked else None,'v6_price_equals_archived_v5_price':checked[0]['price']==old['price'] if checked else None,'on_field_result':result,'score':a,'opponent_score':b,'final_result_reference':old['result_source'],'forecast_probability':None,'model_score':None,'book_settlement':'UNVERIFIED','evidence_stages':stages,'cause':'UNESTABLISHED','audit_source_sha256':request['audit']['sha256']})
 if set(ranks)!=set(range(1,len(rows)+1)):raise ValueError('Original ranks incomplete')
 counts={s:sum(r['on_field_result']==s for r in rows) for s in ('WIN','LOSS','TIE_RULES_UNVERIFIED')}
 # Enforce previously recorded totals, retaining contradictions as errors.
 if counts['WIN']!=audit['summary']['wins'] or counts['LOSS']!=audit['summary']['losses'] or len(rows)!=audit['summary']['listed']:raise ValueError('Prior summary contradicts exact original rows')
 gaps={s:sum(r['evidence_stages'][s] not in {'RAW_CAPTURE_CHECKED','PRIMARY_DOCUMENT_CONTENT_CHECKED'} for r in rows) for s in STAGES}
 return {'version':'FL05_PROVING_GROUND_01','event_date':day,'comparison_mode':'REAL_SELECTION_HISTORY_TRACE','history_replaced':False,'rows':rows,'counts':counts,'primary_selection_document_checked':primary_document,'archived_public_quote_bindings':sum(r['public_pregame_quote'] is not None for r in rows),'quote_price_mismatches':sum(r['v6_price_equals_archived_v5_price'] is False for r in rows),'stage_gaps':gaps,'independently_verified_final_results':0,'eligible_full_chain_days':0,'hundred_day_acceptance':{'target':100,'completed':0},'shadow_trial':{'target_days':7,'completed':0,'status':'NOT_STARTED_PENDING_INPUTS'},'parlay_replay':parlay_replay(rows),'original_model_brier':None,'original_model_log_loss':None,'original_model_calibration':None,'realized_returns':None,'verified_joint_probability':None,'independent_validation':False,'outcome_aware':True,'automatic_release':False,'causal_findings':[],'required_next_evidence':['Original V6 PDF bytes and issue/seal records','Pregame personnel and closing-rotation records','Original independent model probabilities and battle/adjudication seals','Exact historical Hard Rock contracts and settlement evidence','Primary retained final-score/stat captures','Independent review']}

class ProvingGround:
 def __init__(self,root,evidence_root):self.root=Path(root);self.evidence_root=evidence_root
 def run(self,run_id,request):
  from .breakthrough.intelligence import identity
  identity(run_id);result=trace_day(request,self.evidence_root)
  body={'run_id':run_id,'request_hash':digest(request),'result':result};path=self.root/(run_id+'.trace.json')
  if path.exists():
   if read_seal(path)['body']!=body:raise ValueError('Immutable proving-ground run conflict')
  else:write_once(path,body)
  return {'artifact':str(path),'sha256':digest(body),'result':result}
