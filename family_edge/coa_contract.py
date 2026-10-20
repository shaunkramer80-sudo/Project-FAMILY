"""FL03 structured output extension. Retrospective evidence never enters forecasting.

Extends coa_presentation; retained JSON evidence is a traceable extraction, not an
independent certification of the source publisher. Release remains external.
"""
from __future__ import annotations
import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

MODES = {'PERFECT_HINDSIGHT', 'LIVE_PREGAME'}
CAPACITY = {'DIAMOND': 1, 'GOLD': 12, 'PLATINUM': 3, 'PROPS': 20}
FIELDS = ('selection_id entity_id section event_id event_date timezone sport market side '
          'threshold actual_result settlement_status historical_price price_source '
          'source_timestamp evidence_reference content_mode').split()
BIND = ('event_id', 'entity_id', 'sport', 'market', 'side', 'threshold', 'stat')
ORG = {'ORACLE': ['VERNON', 'JONNY'], 'RED_TEAM_WAR_ROOM': ['JO', 'JERRY'],
       'EDGE_WAR_ROOM': ['DAN', 'JOSH'], 'PREDICTIVE_SCIENCE': {'lead': 'NED', 'team': ['AYA','SEAN','PRESTON','SCOUT']},
       'VALIDATION': 'BILL', 'THE_HEARTH': ['AP','JIRA','MOM'],
       'ETHICS_GATE_OWNER': None, 'SECURITY': 'CLINT', 'RELEASE': 'FORTRESS',
       'SCOUT_SCOPE': 'Public requests or consenting referrals; no automatic outreach'}

def stamp(s):
    t = datetime.fromisoformat(s.replace('Z', '+00:00'))
    if t.tzinfo is None: raise ValueError('Timezone required')
    return t

def requested_date(value, now):
    local = stamp(now).astimezone(ZoneInfo('America/New_York'))
    return (local.date()-timedelta(days=1)).isoformat() if value == 'yesterday' else datetime.fromisoformat(value).date().isoformat()

def number(v):
    return isinstance(v, (int,float)) and not isinstance(v,bool) and math.isfinite(v)

def canonical(value):
    return ''.join(c for c in value.casefold() if c.isalnum())

def selection_id(row):
    # No name/section/outcome dependence: stable across rendering and regrading.
    body = {k: row[k] for k in BIND}
    return 'sel_'+hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:24]

def grade(side, actual, threshold):
    if not number(actual): raise ValueError('Finite actual required')
    if side == 'moneyline': return 'WIN' if actual > 0 else 'LOSS' if actual < 0 else 'PUSH'
    if not number(threshold): raise ValueError('Finite threshold required')
    if side == 'at_least': return 'WIN' if actual >= threshold else 'LOSS'
    if side not in ('over','under'): raise ValueError('Unsupported side')
    return 'PUSH' if actual == threshold else 'WIN' if (actual > threshold) == (side == 'over') else 'LOSS'

def evidence(ref, manifest, root, allow_test=False):
    meta = manifest[ref]
    if meta.get('test_only') and not allow_test: raise ValueError('Synthetic evidence is not production evidence')
    rel = Path(meta['file']); base = Path(root).resolve(); path = (base/rel).resolve()
    if rel.is_absolute() or '..' in rel.parts or not path.is_relative_to(base): raise ValueError('Evidence path escape')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=meta['sha256']: raise ValueError('Evidence hash mismatch')
    result=json.loads(raw)
    if result.get('illustration') or not result.get('source_url'): raise ValueError('Source provenance missing or artwork')
    stamp(result['captured_at']); stamp(result['source_timestamp'])
    return result

def validate_board(board, manifest, root, *, allow_test=False):
    errors=[]; counts={s:0 for s in CAPACITY}; graded={}; rows=board.get('rows',[])
    mode=board.get('content_mode'); day=board.get('requested_date')
    def bad(msg): errors.append(msg)
    if mode not in MODES: bad('INVALID_MODE')
    try: datetime.fromisoformat(day)
    except (TypeError,ValueError): bad('EXPLICIT_DATE_REQUIRED')
    if board.get('timezone')!='America/New_York': bad('COMMAND_TIMEZONE_REQUIRED')
    catalog=board.get('entities',{}); alias={}; seen_ids=set(); seen_entities=set()
    for eid,entry in catalog.items():
        for label in [eid,entry['name'],*entry.get('aliases',[])]:
            key=canonical(label)
            if key in alias and alias[key]!=eid: bad('AMBIGUOUS_ENTITY_ALIAS')
            alias[key]=eid
    for r in rows:
        sid=r.get('selection_id','UNKNOWN')
        try:
            if any(k not in r for k in FIELDS): raise ValueError('REQUIRED_ROW_FIELDS')
            if r['section'] not in CAPACITY: raise ValueError('UNKNOWN_SECTION')
            counts[r['section']]+=1
            eid=alias.get(canonical(r['entity_id']))
            if eid is None or eid!=r['entity_id']: raise ValueError('CANONICAL_ENTITY_REQUIRED')
            if alias.get(canonical(r.get('display_name',catalog[eid]['name'])))!=eid: raise ValueError('NAME_ID_MISMATCH')
            if eid in seen_entities: raise ValueError('DUPLICATE_ENTITY')
            seen_entities.add(eid)
            if sid in seen_ids: raise ValueError('DUPLICATE_SELECTION')
            seen_ids.add(sid)
            if sid!=selection_id(r): raise ValueError('UNSTABLE_SELECTION_ID')
            if r['content_mode']!=mode: raise ValueError('MODE_MISMATCH')
            if r['timezone']!='America/New_York' or r['event_date']!=day: raise ValueError('WRONG_REQUESTED_DATE')
            if r['sport'] not in {'NBA','WNBA','NHL','NFL','MLB','CFB'}: raise ValueError('SPORT_NOT_PERMITTED')
            if r['market'] not in {'moneyline','spread','total','team_total','player_prop'}: raise ValueError('MARKET_NOT_IMPLEMENTED')
            if r['side'] not in ({'moneyline'} if r['market']=='moneyline' else {'over','under','at_least'}): raise ValueError('MARKET_SIDE_MISMATCH')
            if r['market']=='player_prop' and r['sport']=='CFB': raise ValueError('COLLEGE_PLAYER_PROPS_EXCLUDED')
            if (r['market']=='player_prop') != (catalog[eid]['kind']=='player'): raise ValueError('ENTITY_MARKET_MISMATCH')
            if r['section']=='PROPS' and r['market']!='player_prop': raise ValueError('PROP_ROW_REQUIRED')
            if mode=='LIVE_PREGAME':
                if r['actual_result'] is not None or r['settlement_status']!='PENDING': raise ValueError('HINDSIGHT_LEAKAGE')
                if any(k in r for k in ('hindsight_explanation','win_label','outcome_reference')): raise ValueError('HINDSIGHT_LEAKAGE')
                from .release_gate import assess
                assessment=assess(r['contract'],board['as_of'],evidence_root=root)
                if assessment['status']!='REVIEW_READY_NOT_RELEASED': raise ValueError('LIVE_EVIDENCE_HOLD:'+','.join(assessment['reasons']))
                # Final release authority is never inferred from an evidence assessment.
                raise ValueError('LIVE_RELEASE_ADAPTER_NOT_AUTHENTICATED')
            if any(k in r for k in ('confidence','edge','pregame_probability','grade')): raise ValueError('HINDSIGHT_CONFIDENCE_FORBIDDEN')
            e=evidence(r['evidence_reference'],manifest,root,allow_test)
            if e['kind']!='OUTCOME' or any(e[k]!=r[k] for k in ('event_id','entity_id','sport')): raise ValueError('OUTCOME_BINDING')
            if stamp(e['starts_at']).astimezone(ZoneInfo(r['timezone'])).date().isoformat()!=day: raise ValueError('EVENT_DATE_BINDING')
            if not stamp(e['starts_at'])<=stamp(e['source_timestamp'])<=stamp(e['captured_at']): raise ValueError('OUTCOME_SOURCE_CHRONOLOGY')
            if e['status']!='FINAL' or e['participated'] is not True: raise ValueError('PARTICIPATION_OR_FINAL_MISSING')
            if e['actual_result']!=r['actual_result'] or e['stat']!=r.get('stat'): raise ValueError('FINAL_STAT_MISMATCH')
            if r['source_timestamp']!=e['source_timestamp']: raise ValueError('SOURCE_TIME_MISMATCH')
            if r['evidence_status'] not in {'VERIFIED_STAT_RECONSTRUCTED_THRESHOLD','VERIFIED_HISTORICAL_MARKET','UNRESOLVED','DISPUTED'}: raise ValueError('EVIDENCE_STATUS')
            if r['evidence_status'] in {'UNRESOLVED','DISPUTED'}: raise ValueError('UNRESOLVED_EVIDENCE')
            if r['historical_price'] is not None:
                p=evidence(r['price_source'],manifest,root,allow_test)
                if p['kind']!='MARKET' or p['book']!='Hard Rock Bet' or any(p[k]!=r[k] for k in BIND): raise ValueError('PRICE_CONTRACT_BINDING')
                if not number(r['historical_price']) or r['historical_price']<=1 or r['historical_price']!=p['decimal_price']: raise ValueError('INVALID_DECIMAL_PRICE')
                if not stamp(p['source_timestamp'])<=stamp(p['captured_at'])<stamp(e['starts_at']): raise ValueError('PRICE_NOT_PRE_EVENT')
            elif r['price_source'] is not None: raise ValueError('PRICE_REFERENCE_WITHOUT_PRICE')
            if r['historical_price'] is not None and r['evidence_status']!='VERIFIED_HISTORICAL_MARKET': raise ValueError('RECONSTRUCTED_THRESHOLD_CANNOT_CLAIM_BOOK_PRICE')
            if r['evidence_status']=='VERIFIED_HISTORICAL_MARKET' and r['historical_price'] is None: raise ValueError('HISTORICAL_PRICE_REQUIRED')
            levels=r.get('tiers') if r['section']=='PROPS' else [{'threshold':r['threshold'],'settlement_status':r['settlement_status']}]
            if r['section']=='PROPS':
                if not isinstance(levels,list) or len(levels)!=3 or len({x['threshold'] for x in levels})!=3: raise ValueError('THREE_DISTINCT_TIERS_REQUIRED')
                if levels!=sorted(levels,key=lambda x:x['threshold']): raise ValueError('ORDERED_TIERS_REQUIRED')
                if r['threshold']!=[x['threshold'] for x in levels]: raise ValueError('TIER_THRESHOLD_BINDING')
                if any(x.get('historical_price') is not None for x in levels): raise ValueError('TIER_PRICE_ADAPTER_REQUIRED')
            results=[grade(r['side'],r['actual_result'],x['threshold']) for x in levels]
            if any(g!=x['settlement_status'] for g,x in zip(results,levels)): raise ValueError('INCORRECT_TIER_GRADE')
            if r['settlement_status']!='WIN' or any(g!='WIN' for g in results): raise ValueError('NOT_A_PERFECT_WINNER')
            graded[sid]=results
        except (ValueError,KeyError,TypeError,OSError) as exc: bad(sid+':'+str(exc))
    for s,n in CAPACITY.items():
        if counts[s]>n: bad('SECTION_OVERFLOW:'+s)
    gaps={s:max(0,n-counts[s]) for s,n in CAPACITY.items()}
    lookup={r['selection_id']:r for r in rows}; used=set(); panels=board.get('parlays',[])
    if len(panels)!=3: bad('THREE_PARLAY_PANELS_REQUIRED')
    for panel,n in zip(panels,(5,6,7)):
        if len(panel.get('legs',[]))>n: bad('PARLAY_LEG_COUNT:'+str(n))
        if len(panel.get('legs',[]))!=n and panel.get('status') not in {'UNFILLED','PARTIAL'}: bad('INCOMPLETE_PARLAY_CLAIM')
        cleared=True
        for leg in panel.get('legs',[]):
            sid=leg.get('selection_id'); tier=leg.get('tier')
            if sid in used: bad('DUPLICATE_PARLAY_LEG')
            used.add(sid)
            r=lookup.get(sid)
            if r is None: bad('UNKNOWN_PARLAY_REFERENCE'); cleared=False; continue
            ix=tier if r['section']=='PROPS' else 0
            if not isinstance(ix,int) or isinstance(ix,bool) or (r['section']!='PROPS' and tier is not None) or sid not in graded or not 0<=ix<len(graded[sid]): bad('INVALID_CHOSEN_TIER'); cleared=False
            elif graded[sid][ix]!='WIN': cleared=False
        if panel.get('status')=='ALL_LEGS_CLEARED' and (not cleared or len(panel.get('legs',[]))!=n): bad('UNCLEARED_PARLAY')
        # Ticket certification/returns need a sportsbook-specific combination adapter.
        if panel.get('status')=='VERIFIED_TICKET_WON' or any(panel.get(k) is not None for k in ('combined_odds','payout','returns')): bad('TICKET_SETTLEMENT_ADAPTER_REQUIRED')
    if any(r['section']=='DIAMOND' for r in rows):
        d=next(r for r in rows if r['section']=='DIAMOND')
        reviewed=board.get('diamond_review',{})
        if d.get('historical_price') is None or d.get('historical_price',0)<=2: bad('DIAMOND_VERIFIED_UNDERDOG_PRICE_REQUIRED')
        if not reviewed.get('scope') or d['selection_id'] not in reviewed.get('eligible_winner_ids',[]): bad('DIAMOND_COMPARISON_SCOPE_REQUIRED')
        eligible=[lookup.get(x) for x in reviewed.get('eligible_winner_ids',[])]
        if any(x is None or x.get('historical_price') is None or x['selection_id'] not in graded for x in eligible): bad('DIAMOND_COMPARISON_UNVERIFIED')
        elif eligible and d.get('historical_price') is not None and max(x['historical_price'] for x in eligible)>d['historical_price']: bad('DIAMOND_NOT_HIGHEST_REVIEWED')
    return {'content_mode':mode,'requested_date':day,'errors':errors,'gaps':gaps,'valid_rows':len(graded),
            'parlay_missing_legs':[max(0,n-len(p.get('legs',[]))) for p,n in zip(panels,(5,6,7))],
            'complete_perfect':mode=='PERFECT_HINDSIGHT' and not errors and not any(gaps.values()) and len(panels)==3 and all(len(p.get('legs',[]))==n for p,n in zip(panels,(5,6,7))),
            'status':'EVIDENCE_GAP' if errors or any(gaps.values()) else 'CHECKED_RETROSPECTIVE',
            'automatic_release':False,'independent_approval':False,
            'shared_game_exposure':{e:[r['selection_id'] for r in rows if r['event_id']==e] for e in {r['event_id'] for r in rows}}}
