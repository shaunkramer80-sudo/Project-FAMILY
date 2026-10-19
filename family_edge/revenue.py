"""FL11: local, append-only paid-pilot research ledger. No payments or outreach.

Captured documents substantiate recorded claims, not authenticated signatures,
legal compliance, verified bank settlement or permission to release externally.
"""
from pathlib import Path
import json,sqlite3,math
from .availability_guard import digest,moment,_bytes
from .breakthrough.intelligence import identity,json_native
from .dependency_scenarios import validate_graph,downstream

LANES={'SYNTHETIC','RECORDED'}
FIELDS={
 'OPPORTUNITY':{'problem','buyer','deadline','budget_evidence','nodes','recommendations'},
 'NOTE':{'text','next_action'},
 'QUALIFIED':{'need','buyer_access','delivery_fit'},
 'OFFER':{'deliverable','acceptance_criteria','price_cents','cost_low_cents','cost_high_cents','assumptions','estimate_basis','rights_status','compliance_status'},
 'CONTRACT':{'offer_id','contract_reference'},
 'DELIVERY':{'contract_id','artifact_reference'},
 'ACCEPTANCE':{'delivery_id','acceptance_reference'},
 'RECEIPT':{'contract_id','transaction_reference','amount_cents'},
 'COST':{'transaction_reference','amount_cents'},
 'REFUND':{'receipt_id','transaction_reference','amount_cents'}
}
FIELDS['PILOT_DRAFT']=FIELDS['OFFER']
EVIDENCED={'QUALIFIED','CONTRACT','DELIVERY','ACCEPTANCE','RECEIPT','COST','REFUND'}

def cents(v):
 if type(v)!=int or not 0<=v<=10**14:raise ValueError('Nonnegative integer USD cents required')

def nonempty(v):
 return isinstance(v,str) and bool(v.strip())

class RevenueEngine:
 def __init__(self,root,evidence_root):
  self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.evidence_root=Path(evidence_root)
  with self.db() as c:
   c.execute('CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY,lane TEXT NOT NULL,currency TEXT NOT NULL)')
   c.execute('CREATE TABLE IF NOT EXISTS entries(case_id TEXT,id TEXT,seq INTEGER,body TEXT,hash TEXT,PRIMARY KEY(case_id,id),UNIQUE(case_id,seq))')
 def db(self):
  c=sqlite3.connect(self.root/'revenue.sqlite3',timeout=30);c.row_factory=sqlite3.Row;return c
 def _rows(self,c,case):
  rows=[];parent=None
  for r in c.execute('SELECT * FROM entries WHERE case_id=? ORDER BY seq',(case,)):
   b=json.loads(r['body'])
   if digest(b)!=r['hash'] or b['parent_hash']!=parent or b['seq']!=len(rows):raise ValueError('Ledger integrity failure')
   if b['evidence']:_bytes(self.evidence_root,b['evidence']['path'],b['evidence']['sha256'])
   rows.append(b);parent=r['hash']
  return rows
 def append(self,case_id,entry_id,lane,kind,as_of,data,evidence=None,currency='USD'):
  identity(case_id);identity(entry_id);moment(as_of)
  if lane not in LANES or currency!='USD':raise ValueError('Explicit lane and USD required')
  if kind not in FIELDS or not isinstance(data,dict) or set(data)!=FIELDS[kind] or not json_native(data):raise ValueError('Exact finite event schema required')
  for k,v in data.items():
   if k.endswith('_cents'):cents(v)
   elif k not in {'nodes','recommendations','assumptions','rights_status','compliance_status'} and not nonempty(v):raise ValueError('Concrete text or identifier required')
  if kind=='OPPORTUNITY':
   moment(data['deadline'])
   if moment(data['deadline'])<=moment(as_of):raise ValueError('Future delivery deadline required')
   validate_graph(data['nodes'],data['recommendations'],[])
  if kind in {'OFFER','PILOT_DRAFT'}:
   if data['cost_low_cents']>data['cost_high_cents']:raise ValueError('Ordered estimate range required')
   if not isinstance(data['assumptions'],list) or not data['assumptions'] or not all(nonempty(a) for a in data['assumptions']):raise ValueError('Estimate assumptions required')
   if any(data[k] not in {'UNKNOWN','REVIEWED','RESTRICTED'} for k in ['rights_status','compliance_status']):raise ValueError('Explicit review status required')
  expected=dict(case_id=case_id,entry_id=entry_id,lane=lane,kind=kind,as_of=as_of,data=data,currency=currency)
  if kind in EVIDENCED and evidence is None:raise ValueError('Captured claim evidence required')
  if evidence is not None:
   if set(evidence)!={'path','sha256','captured_at','effective_at'}:raise ValueError('Exact evidence reference required')
   if not moment(evidence['effective_at'])<=moment(evidence['captured_at'])<=moment(as_of):raise ValueError('Evidence unavailable at decision time')
   raw=json.loads(_bytes(self.evidence_root,evidence['path'],evidence['sha256']))
   if raw!=expected:raise ValueError('Evidence does not bind this exact claim')
  request={**expected,'evidence':evidence}
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE')
   old=c.execute('SELECT * FROM cases WHERE id=?',(case_id,)).fetchone()
   if old and (old['lane']!=lane or old['currency']!=currency):raise ValueError('Lane/currency mixing forbidden')
   rows=self._rows(c,case_id)
   for b in rows:
    if b['entry_id']==entry_id:
     if b['request_hash']!=digest(request):raise ValueError('Immutable entry id')
     return b
   if rows and moment(as_of)<moment(rows[-1]['as_of']):raise ValueError('Backdated ledger event')
   if (not rows and kind!='OPPORTUNITY') or (rows and kind=='OPPORTUNITY'):raise ValueError('Exactly one initial opportunity')
   by={b['entry_id']:b for b in rows}
   def parent(field,required):
    b=by.get(data[field])
    if not b or b['kind']!=required:raise ValueError('Wrong or missing linked event')
    return b
   if kind=='OFFER' and not any(b['kind']=='QUALIFIED' for b in rows):raise ValueError('Qualify opportunity before offering')
   if kind=='CONTRACT':parent('offer_id','OFFER')
   if kind in {'DELIVERY','RECEIPT'}:parent('contract_id','CONTRACT')
   if kind=='ACCEPTANCE':parent('delivery_id','DELIVERY')
   if kind=='REFUND':
    receipt=parent('receipt_id','RECEIPT');already=sum(b['data']['amount_cents'] for b in rows if b['kind']=='REFUND' and b['data']['receipt_id']==data['receipt_id'])
    if already+data['amount_cents']>receipt['data']['amount_cents']:raise ValueError('Refund exceeds linked receipt')
   if kind in {'RECEIPT','COST','REFUND'}:
    if any(b['kind'] in {'RECEIPT','COST','REFUND'} and b['data']['transaction_reference']==data['transaction_reference'] for b in rows):raise ValueError('Duplicate transaction reference')
   if kind=='CONTRACT' and any(b['kind']=='CONTRACT' and b['data']['offer_id']==data['offer_id'] for b in rows):raise ValueError('Offer already contracted')
   if kind=='ACCEPTANCE' and any(b['kind']=='ACCEPTANCE' and b['data']['delivery_id']==data['delivery_id'] for b in rows):raise ValueError('Delivery already accepted')
   body={**request,'seq':len(rows),'parent_hash':digest(rows[-1]) if rows else None,'request_hash':digest(request),'external_release':False,'authenticated_claim':False}
   if not old:c.execute('INSERT INTO cases VALUES(?,?,?)',(case_id,lane,currency))
   c.execute('INSERT INTO entries VALUES(?,?,?,?,?)',(case_id,entry_id,len(rows),json.dumps(body,sort_keys=True),digest(body)))
   return body
 def dashboard(self,case_id):
  identity(case_id)
  with self.db() as c:
   rows=self._rows(c,case_id)
  if not rows:raise ValueError('Unknown case')
  by={r['entry_id']:r for r in rows};offers=[r for r in rows if r['kind']=='OFFER'];contracts=[r for r in rows if r['kind']=='CONTRACT']
  def total(kind):return sum(r['data']['amount_cents'] for r in rows if r['kind']==kind)
  gross=total('RECEIPT');refund=total('REFUND');cost=total('COST');drafts=[r for r in rows if r['kind']=='PILOT_DRAFT'];latest=offers[-1]['data'] if offers else (drafts[-1]['data'] if drafts else None)
  return dict(case_id=case_id,lane=rows[0]['lane'],currency='USD',latest_proposed_price_cents=offers[-1]['data']['price_cents'] if offers else None,
   latest_draft_price_cents=drafts[-1]['data']['price_cents'] if drafts else None,estimate_status='QUALIFIED_OFFER' if offers else ('UNQUALIFIED_DRAFT' if drafts else 'NONE'),
   recorded_contract_value_cents=sum(by[r['data']['offer_id']]['data']['price_cents'] for r in contracts),recorded_receipts_cents=gross,recorded_refunds_cents=refund,recorded_costs_cents=cost,
   recorded_net_cash_cents=gross-refund-cost,accounting_profit_cents=None,bank_verified_cash_cents=None,
   estimate=None if latest is None else dict(kind='ASSUMPTION_BASED_SCENARIO_NOT_PROBABILITY',contribution_low_cents=latest['price_cents']-latest['cost_high_cents'],contribution_high_cents=latest['price_cents']-latest['cost_low_cents'],assumptions=latest['assumptions'],basis=latest['estimate_basis'],excludes='Unlisted taxes, overhead, refunds, fees and collection risk'),
   milestones={'qualified':any(r['kind']=='QUALIFIED' for r in rows),'offered':bool(offers),'contract_recorded':bool(contracts),'delivered':any(r['kind']=='DELIVERY' for r in rows),'accepted':any(r['kind']=='ACCEPTANCE' for r in rows)},
   review_statuses=None if latest is None else {k:latest[k] for k in ['rights_status','compliance_status']},external_release=False,automatic_outreach=False,automatic_payments=False,legal_clearance='NOT_ESTABLISHED',cash_status='SYNTHETIC_NOT_REVENUE' if rows[0]['lane']=='SYNTHETIC' else 'DOCUMENT_RECORDED_NOT_BANK_AUTHENTICATED',ledger_tip=digest(rows[-1]))
 def impact(self,case_id,changed_nodes):
  identity(case_id)
  with self.db() as c:rows=self._rows(c,case_id)
  if not rows:raise ValueError('Unknown case')
  d=rows[0]['data'];ids={n['id'] for n in d['nodes']}
  if not isinstance(changed_nodes,list) or not changed_nodes or not set(changed_nodes)<=ids:raise ValueError('Known changed dependency required')
  affected=downstream(d['nodes'],changed_nodes)
  return dict(case_id=case_id,affected_nodes=affected,affected_commitments=[v['id'] for v in d['recommendations'] if set(v['depends_on'])&set(affected)],baseline_hash=digest(rows[0]),status='REVIEW_REQUIRED',numerical_loss_estimate=None,original_changed=False)
