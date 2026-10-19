"""FL326.2 additive identity/forecast/settlement review; never posts cash."""
from pathlib import Path
from zoneinfo import ZoneInfo
from .domain import digest,moment
from .availability_guard import _bytes
from .shay_weekly import cents
from .exact_market_replay import write_once,read_seal
from .ticket_outcome_reconciliation import reconcile

ALIASES={'James Cook III':'James Cook'}
STATS={'passing_touchdowns':'passing_tds'}

def bind(packet,evidence_root):
    original=packet['baseline'];baseline=reconcile(original,evidence_root)
    if digest(original)!=packet['expected_baseline_sha256']:raise ValueError('Baseline changed')
    at=moment(packet['as_of']);sources={}
    if at<moment(original['as_of']):raise ValueError('Review clock predates baseline')
    for s in packet['sources']:
        if s['id'] in sources:raise ValueError('Duplicate source')
        _bytes(evidence_root,s['path'],s['sha256'])
        if moment(s['retrieved_at'])>at:raise ValueError('Future source retrieval')
        sources[s['id']]=s
    def src(sid):
        if sid not in sources:raise ValueError('Missing source binding')
        return sources[sid]
    events={};aliases={}
    for e in packet['events']:
        if e['event_id'] in events:raise ValueError('Duplicate event')
        if e['away']==e['home'] or not e['away'] or not e['home']:raise ValueError('Distinct teams required')
        start=moment(e['starts_at'])
        if not e['event_id'].startswith('NFL_'+start.astimezone(ZoneInfo('America/New_York')).strftime('%Y%m%d')+'_'):raise ValueError('Event date identity differs')
        src(e['source_id']);events[e['event_id']]=e
        for a in e['old_event_labels']:
            if a in aliases:raise ValueError('Ambiguous old event label')
            aliases[a]=e['event_id']
    fs=[]
    for f in packet['forecasts']:
        src(f['source_id']);raw=f['original'];body={k:v for k,v in raw.items() if k!='seal_hash'}
        if digest(body)!=raw['seal_hash']:raise ValueError('Original forecast seal changed')
        if raw['event_id'] not in events:continue
        if moment(raw['issued_at'])>=moment(events[raw['event_id']]['starts_at']):raise ValueError('Forecast after event start')
        if moment(raw['issued_at'])>at:raise ValueError('Future forecast')
        fs.append(f)
    rows=[]
    for row in baseline['legs']:
        c=row['contract'];eid=aliases.get(c['event_id']);e=events.get(eid)
        if e and c['side']=='WIN' and c['participant'] not in {e['away'],e['home']}:raise ValueError('Winner team not in linked event')
        matches=[];near=[]
        for f in fs:
            raw=f['original'];m=raw['market_identity']
            if raw['event_id']!=eid or m['participant']!=ALIASES.get(c['participant'],c['participant']) or m['stat']!=STATS.get(c['stat'],c['stat']) or m['side'].upper()!=c['side']:continue
            item={'id':raw['id'],'source_id':f['source_id'],'frozen_line':m['line'],'accepted_line':c['line'],'release':raw['release'],'calibrated_probability':raw['calibrated_probability'],'conditional_research_estimate':raw['estimate']['conditional_win_estimate'],'original_sha256':digest(raw)}
            (matches if m['line']==c['line'] else near).append(item)
        rows.append({'ticket_id':row['ticket_id'],'leg_id':row['leg_id'],'old_contract':c,'event':e,'event_link_status':'SCHEDULE_CORROBORATED_BOOK_EVENT_ID_UNKNOWN' if e else 'UNKNOWN','numeric_research_matches':matches,'different_line_research':near,'full_book_contract_match':False,'release_eligible':False,'forecast_success_claimed':False,'missing_terms':['Actual sportsbook event/market ID','Period/overtime/void terms','Independent release evidence']})
    ticket_map={t['id']:t for t in original['tickets']};receipts=[];seen=set();settled=set();claimed=set()
    for r in packet['settlement_receipts']:
        src(r['source_id']);rid=r['economic_receipt_id']
        if not isinstance(rid,str) or not rid.strip() or rid in seen:raise ValueError('Unique economic receipt required')
        seen.add(rid)
        if r['ticket_id'] not in ticket_map or r['ticket_id'] in claimed:raise ValueError('Unknown or duplicate ticket settlement')
        claimed.add(r['ticket_id'])
        if r['expected_ticket_sha256']!=digest(ticket_map[r['ticket_id']]):raise ValueError('Receipt binds different ticket')
        if not moment(ticket_map[r['ticket_id']]['observed_at'])<=moment(r['observed_at'])<=at:raise ValueError('Settlement clock invalid')
        if r['status'] not in {'WIN','LOSS','VOID','PUSH','CASHOUT','DISPUTED'}:raise ValueError('Explicit settlement status required')
        if r['status']!='DISPUTED':settled.add(r['ticket_id'])
        cents(r['reported_book_credit_cents'])
        if r['status']=='LOSS' and r['reported_book_credit_cents']!=0:raise ValueError('Losing ticket credit requires separate correction')
        receipts.append({**r,'evidence_status':'SOURCE_ATTESTED_NOT_TRANSPORT_AUTHENTICATED','cash_received_cents':None,'cash_posting_authorized':False})
    return {'as_of':packet['as_of'],'baseline_sha256':digest(original),'baseline_result_sha256':digest(baseline),'rows':rows,'recovered_forecast_records':len(fs),'numeric_match_legs':sum(bool(x['numeric_research_matches']) for x in rows),'changed_line_legs':sum(bool(x['different_line_research']) for x in rows),'fully_qualified_legs':0,'settlement_receipts':receipts,'unresolved_ticket_settlements':[x for x in ticket_map if x not in settled],'cash_credit_cents':0,'actual_received_cash_cents':None,'prediction_accuracy':None,'independently_validated_improvements':0,'independent_reviews':0,'external_actions':0,'operational_release':False}

def record(root,run_id,packet,evidence_root):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run ID required')
    result=bind(packet,evidence_root);p=Path(root)/run_id
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=packet or read_seal(p/'RESULT.json')['body']!=result:raise ValueError('Immutable run conflict')
        return result
    write_once(p/'INPUT.json',packet);write_once(p/'RESULT.json',result);return result
