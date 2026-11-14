"""FL12 source-grounded problem research and explicit cost assumptions.
No historic success story is treated as an open sales lead.
"""
from .availability_guard import _bytes,moment,digest
from .revenue import cents

def build_research(evidence_root,as_of,sources,facts,hypotheses,price_cents,hours_low,hours_high,hourly_cost_cents,other_cost_cents):
 moment(as_of);seen=set();verified=[]
 if not sources:raise ValueError('Sources required')
 for s in sources:
  if set(s)!={'id','url','path','sha256','captured_at','published_date','kind'}:raise ValueError('Exact source schema required')
  if s['id'] in seen or s['kind'] not in {'HISTORICAL_CASE','GENERAL_GUIDANCE','CURRENT_REQUEST'}:raise ValueError('Unique typed source required')
  if moment(s['captured_at'])>moment(as_of):raise ValueError('Source unavailable at cutoff')
  if not s['url'].startswith('https://'):raise ValueError('Explicit public HTTPS source required')
  _bytes(evidence_root,s['path'],s['sha256']);seen.add(s['id']);verified.append(s)
 if not facts or not isinstance(hypotheses,list):raise ValueError('Facts and explicit hypotheses required')
 for f in facts:
  if set(f)!={'claim','source_ids'} or not isinstance(f['claim'],str) or not f['claim'].strip() or not f['source_ids'] or not set(f['source_ids'])<=seen:raise ValueError('Each fact needs known supporting sources')
 if not all(isinstance(v,str) and v.strip() for v in hypotheses):raise ValueError('Explicit hypothesis text required')
 for v in [price_cents,hourly_cost_cents,other_cost_cents]:cents(v)
 if type(hours_low)!=int or type(hours_high)!=int or not 0<hours_low<=hours_high:raise ValueError('Ordered positive whole-hour assumptions required')
 low=hours_low*hourly_cost_cents+other_cost_cents;high=hours_high*hourly_cost_cents+other_cost_cents
 return dict(as_of=as_of,sources=verified,facts=facts,hypotheses=hypotheses,status='RESEARCH_ONLY_NOT_QUALIFIED_BUYER',buyer=None,buyer_budget_cents=None,willingness_to_pay='UNKNOWN',price_cents=price_cents,cost_low_cents=low,cost_high_cents=high,contribution_low_cents=price_cents-high,contribution_high_cents=price_cents-low,estimate_basis='Author assumptions: effort times internal labor rate plus other cost; not customer evidence or market validation',effort_hours=[hours_low,hours_high],hourly_cost_cents=hourly_cost_cents,other_cost_cents=other_cost_cents,external_release=False,semantic_source_validation='AUTHOR_REVIEW_REQUIRED; hashes bind bytes, not truth',revenue_cents=0)
