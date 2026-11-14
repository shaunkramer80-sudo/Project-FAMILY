"""Overall market reference, kept downstream of sealed performance projections."""
from datetime import timedelta
from statistics import median
import hashlib,json
from .domain import FamilyError,digest,finite,identifier,moment,now
from .paired_market import implied_probability

CONTRACT={'family','participant','stat','period','overtime','settlement'}
QUOTE={'book','operator_group','line','price_for','price_against','quoted_at','source_url','main_line','timestamp_basis'}

def consensus(packet,as_of,captured_at,*,freshness_minutes=60):
 if set(packet)!={'schema','event_id','league','starts_at','contract','quotes'} or packet['schema']!='family.market.consensus.v1':raise FamilyError('Strict captured consensus schema required.')
 if set(packet['contract'])!=CONTRACT:raise FamilyError('Explicit consensus market/settlement identity required.')
 contract=packet['contract'];family=contract['family']
 if family not in ('spread','total','player_prop','moneyline') or contract['period']!='full_game':raise FamilyError('Supported full-game market required.')
 if not all(isinstance(contract[k],str) and contract[k].strip() for k in CONTRACT-{'stat'}):raise FamilyError('Explicit nonempty consensus contract labels required.')
 if family in ('spread','moneyline') and contract['participant']!='home':raise FamilyError('Team spread/winner lines must use canonical HOME orientation.')
 if family=='spread' and contract['stat']!='margin':raise FamilyError('Home spread requires margin units.')
 if family=='total' and (contract['participant']!='game' or contract['stat']!='points'):raise FamilyError('Game total requires game/points identity.')
 if family=='player_prop' and not isinstance(contract['stat'],str):raise FamilyError('Exact player stat required.')
 if type(freshness_minutes) is not int or not 1<=freshness_minutes<=1440:raise FamilyError('Consensus freshness must be 1-1440 minutes.')
 if moment(as_of)>=moment(packet['starts_at']):raise FamilyError('Pregame consensus cannot silently include a live game.')
 if not isinstance(packet['quotes'],list) or not 1<=len(packet['quotes'])<=2000:raise FamilyError('Bounded nonempty quote list required.')
 accepted=[];excluded=[]
 for i,q in enumerate(packet['quotes']):
  try:
   if not isinstance(q,dict) or set(q)!=QUOTE:raise FamilyError('Unknown or missing quote fields.')
   if not all(isinstance(q[k],str) and q[k].strip() for k in ('book','operator_group','source_url')):raise FamilyError('Book, declared operator group and source URL required.')
   if q['main_line'] is not True:raise FamilyError('Alternate/unmarked line retained but excluded from main-line consensus.')
   if q['timestamp_basis'] not in ('PUBLISHER_TIMESTAMP_CLAIM','RETRIEVAL_TIME_ONLY'):raise FamilyError('Declare quote clock authority.')
   t=moment(q['quoted_at'])
   if t>min(moment(as_of),moment(captured_at)):raise FamilyError('Future quote or quote later than captured original.')
   if moment(as_of)-t>timedelta(minutes=freshness_minutes):raise FamilyError('Stale quote retained for investigation.')
   if family=='moneyline':
    if q['line'] is not None:raise FamilyError('Moneyline has no spread/total threshold.')
   else:
    line=finite(q['line'],'market line')
    if family in ('total','player_prop') and line<0:raise FamilyError('Negative total/prop threshold.')
   pair=None
   if q['price_for'] is not None and q['price_against'] is not None:
    pf=implied_probability(q['price_for']);pa=implied_probability(q['price_against']);pair=pf/(pf+pa)
   else:
    for k in ('price_for','price_against'):
     if q[k] is not None:implied_probability(q[k])
   bookkey=q['book'].strip().casefold()
   if ''.join(c for c in bookkey if c.isalnum()) in ('hardrock','hardrockbet'):bookkey='hard rock'
   accepted.append(dict(q,input_index=i,normalized_book=bookkey,normalized_operator=q['operator_group'].strip().casefold(),paired_proportional_reference=pair))
  except (FamilyError,KeyError,TypeError,ValueError) as exc:excluded.append(dict(input_index=i,quote=q,reason=str(exc),candidate_retained=True))
 # One latest snapshot per book, then one per declared operating group.
 bybook={}
 for q in sorted(accepted,key=lambda q:(moment(q['quoted_at']),q['input_index'])):bybook[q['normalized_book']]=q
 bygroup={}
 for q in sorted(bybook.values(),key=lambda q:(moment(q['quoted_at']),q['normalized_book'])):bygroup[q['normalized_operator']]=q
 selected=list(bygroup.values());enough=len(selected)>=2
 line=median(q['line'] for q in selected) if enough and family!='moneyline' else None
 paired=[q['paired_proportional_reference'] for q in selected if q['paired_proportional_reference'] is not None and (family=='moneyline' or q['line']==line)]
 hardrock=[q for q in bybook.values() if q['normalized_book'] in ('hard rock','hard rock bet')]
 book=hardrock[-1] if hardrock else None
 return dict(status='CONSENSUS_READY' if enough else 'INSUFFICIENT_CONSENSUS',contract=contract,event_id=packet['event_id'],league=packet['league'],starts_at=packet['starts_at'],as_of=as_of,
  consensus_line=line,declared_independent_operator_groups=len(selected),retained_book_snapshots=len(bybook),input_quotes=len(packet['quotes']),
  line_min=min(q['line'] for q in selected) if enough and family!='moneyline' else None,line_max=max(q['line'] for q in selected) if enough and family!='moneyline' else None,
  paired_probability_reference=median(paired) if enough and len(paired)>=2 else None,paired_reference_count=len(paired),
  proportional_normalization_is_assumption=True,selected_quotes=selected,excluded_quotes=excluded,
  settlement_rules_verified=False,paired_probability_reference_not_true_probability=True,
  duplicate_or_same_operator_snapshots_not_independent=len(accepted)-len(selected),
  hard_rock_snapshot=book,hard_rock_line_minus_consensus=(book['line']-line) if book and line is not None else None,
  hard_rock_execution_verified=False,operator_independence_verified=False,source_identity_verified=False,
  price_freshness_independently_verified=False,probability_edge=None,
  averaging_policy='Equal-weight median of latest main lines per declared operator group; no averaging odds across different thresholds.',
  price_policy='Proportional paired-price reference only at the exact consensus line; interpolated median lines do not acquire invented prices.')

class MarketConsensus:
 def __init__(self,repo):self.repo=repo
 def compare(self,request):
  if set(request)!={'id','performance_id','market_source_id'}:raise FamilyError('Consensus comparison requires id, sealed performance_id and captured market_source_id.')
  identifier(request['id']);when=now();forecast=self.repo.get('predictions','oracle-performance:'+identifier(request['performance_id']))
  if not forecast or forecast.get('status')!='PERFORMANCE_SEALED':raise FamilyError('Seal an independent performance projection before reading market comparison.')
  body=dict(forecast);seal=body.pop('seal_hash',None)
  if not seal or digest(body)!=seal:raise FamilyError('Performance forecast seal changed.')
  old=self.repo.get('genesis','market-consensus:'+request['id'])
  if old:
   body=dict(old);oldseal=body.pop('seal_hash',None)
   if not oldseal or digest(body)!=oldseal or old['request_hash']!=digest(request):raise FamilyError('Immutable consensus comparison changed or request identity reused.')
   return old
  sid=identifier(request['market_source_id']);source=self.repo.get('public','source:'+sid) or self.repo.get('genesis','source:'+sid)
  if not source:raise FamilyError('Captured market original unavailable; projection remains intact.')
  path=self.repo.root/'raw'/source['local_sha256']
  if path.is_symlink() or not path.is_file():raise FamilyError('Market original missing.')
  raw=path.read_bytes()
  if len(raw)>5_000_000 or hashlib.sha256(raw).hexdigest()!=source['local_sha256']:raise FamilyError('Market original changed or too large.')
  if any(moment(source[k])>moment(when) for k in ('captured_at','public_available_at')):raise FamilyError('Market source postdates comparison knowledge.')
  packet=json.loads(raw)
  if packet.get('event_id')!=forecast['event_id'] or packet.get('league')!=forecast['league'] or moment(packet['starts_at'])!=moment(forecast['starts_at']):raise FamilyError('Market and sealed projection name different events.')
  result=consensus(packet,when,source['captured_at']);contract=result['contract'];scope=forecast['performance_scope'];f=forecast['forecast']
  if contract['period']!=scope['period'] or contract['overtime']!=scope['overtime']:raise FamilyError('Market period or overtime differs from projection scope.')
  value=None;reference=None;gap=None;gap_name=None
  if f['kind']=='PLAYER_PERFORMANCE':
   if contract['family']!='player_prop' or contract['participant']!=f['participant'] or contract['stat']!=f['stat']:raise FamilyError('Player/stat contract differs; do not join names or compare different props.')
   value=f['projection']['point_projection'];reference=result['consensus_line'];gap_name='projected_stat_minus_consensus_threshold'
  else:
   score=f['game_score_projection']
   if contract['family']=='spread':value=score['home_margin'];reference=-result['consensus_line'] if result['consensus_line'] is not None else None;gap_name='projected_home_margin_minus_market_home_margin'
   elif contract['family']=='total':value=score['total_points'];reference=result['consensus_line'];gap_name='projected_total_minus_consensus_total'
   elif contract['family']!='moneyline':raise FamilyError('College projection supports game markets only.')
  if value is not None and reference is not None:gap=value-reference
  out=dict(id=request['id'],request_hash=digest(request),performance_id=request['performance_id'],performance_seal=seal,market_source_id=sid,market_source_sha256=source['local_sha256'],
   comparison=result,projected_value=value,market_reference_value=reference,value_discrepancy=gap,discrepancy_units=gap_name,
   probability_edge=None,discrepancy_is_not_validated_edge=True,performance_forecast_modified=False,compared_at=when,fortress='HOLD',vault='NO_PROMOTION')
  out['seal_hash']=digest(out)
  return self.repo.append('genesis','market_consensus_comparison','market-consensus:'+request['id'],out,when,forecast['event_id'])
