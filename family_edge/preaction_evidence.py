"""FL327: source-bound mechanism intake and timing challenge, not a predictor."""
from pathlib import Path
from .domain import digest,moment
from .availability_guard import _bytes
from .exact_market_replay import write_once,read_seal
from .film import MECHANISMS

MODES={'TEXT_REPORT','CLIP_METADATA','USER_HYPOTHESIS','TIMED_MEDIA_OBSERVATION'}
CHAIN=('alignment','motion_release','defender_reaction','space','opportunity','execution')

def assess(packet,evidence_root):
    at=moment(packet['as_of']);sources={};rows=[];seen=set()
    for s in packet['sources']:
        if s['id'] in sources:raise ValueError('Duplicate source')
        _bytes(evidence_root,s['path'],s['sha256'])
        if moment(s['retrieved_at'])>at:raise ValueError('Future source capture')
        if s['available_at'] is not None:
            if s['availability_basis']!='RETAINED_CAPTURE' or moment(s['available_at'])>moment(s['retrieved_at']):raise ValueError('Availability needs retained capture, not publication inference')
        sources[s['id']]=s
    for c in packet['claims']:
        if c['id'] in seen:raise ValueError('Duplicate claim')
        seen.add(c['id'])
        if c['source_id'] not in sources:raise ValueError('Missing source')
        s=sources[c['source_id']]
        if c['mechanism'] not in MECHANISMS or c['evidence_mode'] not in MODES:raise ValueError('Explicit supported mechanism/mode required')
        if not c['observation'].strip() or not c['locator'].strip():raise ValueError('Evidence text and locator required')
        if set(c['chain'])!=set(CHAIN):raise ValueError('Explicit six-stage mechanism chain required')
        if any(v is not None and (not isinstance(v,str) or not v.strip()) for v in c['chain'].values()):raise ValueError('Unknown chain stages must be null')
        start=moment(c['event_starts_at']);target=moment(c['target_at']);cutoff=moment(c['forecast_cutoff_at'])
        if cutoff>start or target<start:raise ValueError('Invalid cutoff/target event chronology')
        available=moment(s['available_at']) if s['available_at'] is not None else None
        if c['evidence_mode']=='TIMED_MEDIA_OBSERVATION' and c['heard_at'] is not None and available is not None:available=max(available,moment(c['heard_at']))
        lane='UNKNOWN_AVAILABILITY'
        if available:
            lane='ARCHIVED_PREGAME' if available<=cutoff else 'IN_GAME_BEFORE_TARGET' if start<=available<target else 'POST_TARGET_RESEARCH' if available>=target else 'AFTER_CUTOFF_BEFORE_GAME'
        if c['evidence_mode']=='USER_HYPOTHESIS':lane='HYPOTHESIS_ONLY'
        verified=False
        if c['film_verified']:
            if c['evidence_mode']!='TIMED_MEDIA_OBSERVATION' or not s['media_inspected'] or not c['play_id'] or not c['game_clock'] or c['speaker'] is None:raise ValueError('Timed inspected media and speaker identity required; UNKNOWN speaker is explicit')
            if c['heard_at'] is None:raise ValueError('Original observation clock required')
            if moment(c['heard_at'])>at:raise ValueError('Future observation')
            verified=True
        elif c['evidence_mode']=='TIMED_MEDIA_OBSERVATION':raise ValueError('Media observation must record inspection status')
        complete=all(c['chain'][k] is not None for k in CHAIN)
        rows.append(dict(id=c['id'],source_id=c['source_id'],event_id=c['event_id'],observed_event_id=c['observed_event_id'],mechanism=c['mechanism'],observation=c['observation'],locator=c['locator'],speaker=c['speaker'],chain=c['chain'],evidence_mode=c['evidence_mode'],eligibility_lane=lane,publisher_date_claim=s['publisher_date_claim'],historical_pregame_availability_proven=lane=='ARCHIVED_PREGAME',film_verified=verified,complete_chain=complete,causality='UNPROVEN',prediction_ready=False,independent_review='NOT_ESTABLISHED',needs=[k for k in ['play_id','game_clock','heard_at'] if c[k] is None]+([] if verified else ['Inspected film or timed original transcript']),affected_forecast_ids=c['affected_forecast_ids'],counterexample_question=c['counterexample_question']))
    byid={c['id']:c for c in packet['claims']};checks=[];pairids=set()
    for p in packet['contradictions']:
        if p['id'] in pairids:raise ValueError('Duplicate contradiction')
        pairids.add(p['id'])
        if p['left'] not in byid or p['right'] not in byid:raise ValueError('Contradiction references missing claim')
        a,b=byid[p['left']],byid[p['right']]
        for v in (a,b):
            if v['assertion'] is None:raise ValueError('Explicit typed assertions required')
        x,y=a['assertion'],b['assertion']
        fields=('subject','field','scope_at')
        same=all(x[k]==y[k] for k in fields)
        if not same:status='NOT_COMPARABLE'
        elif x['value']==y['value']:status='AGREEMENT'
        else:status='CONFLICT_REQUIRES_REVIEW'
        checks.append(dict(id=p['id'],left=p['left'],right=p['right'],status=status,automatic_resolution=False))
    return dict(as_of=packet['as_of'],input_sha256=digest(packet),claims=rows,contradiction_checks=checks,verified_media_observations=sum(r['film_verified'] for r in rows),complete_verified_chains=sum(r['film_verified'] and r['complete_chain'] for r in rows),pregame_eligible_claims=sum(r['historical_pregame_availability_proven'] for r in rows),independently_validated_improvements=0,independent_reviews=0,release=False,cash_credit_cents=0,external_actions=0)

def record(root,run_id,packet,evidence_root):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run ID required')
    r=assess(packet,evidence_root);p=Path(root)/run_id
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=packet or read_seal(p/'RESULT.json')['body']!=r:raise ValueError('Immutable run changed')
        return r
    write_once(p/'INPUT.json',packet);write_once(p/'RESULT.json',r);return r
