"""Append-only turnover evidence desk. Integrity is not external authentication."""
import hashlib
from urllib.parse import urlsplit
from .domain import now,moment,digest
from .turnover_dna import record,validate,team_forecast

OFFICIAL_HOSTS={'www.buccaneers.com','www.steelers.com','www.nfl.com'}
CLAIM_FIELDS={'game_id','away','home','starts_at','team','entity_id','role','status','valid_until'}

def intake(repo,receipt,body,claims,published_at):
    url=urlsplit(receipt['url']);resolved=urlsplit(receipt['resolved_url'])
    if any(u.scheme!='https' or u.hostname not in OFFICIAL_HOSTS or u.username or u.password or u.port not in (None,443) for u in [url,resolved]):raise ValueError('Allowlisted official HTTPS capture required')
    if receipt['http_status']!=200 or receipt['transport']!='PUBLIC_HTTPS_LOCAL_COLLECTOR':raise ValueError('Successful public capture required')
    if not isinstance(body,bytes) or not body:raise ValueError('Nonempty captured bytes required')
    sha=hashlib.sha256(body).hexdigest()
    if sha!=receipt['sha256'] or len(body)!=receipt['bytes']:raise ValueError('Capture bytes/hash mismatch')
    if not isinstance(claims,dict) or set(claims)-CLAIM_FIELDS:raise ValueError('Identity/status claims only; outcomes prohibited')
    seen=now()
    if moment(receipt['captured_at'])>moment(seen):raise ValueError('Capture cannot be in future')
    if moment(published_at)>moment(seen):raise ValueError('Future publication claim')
    sid='TD_'+digest([receipt,claims,published_at])[:24]
    existing=repo.get('public','source:'+sid)
    if existing:
        if (repo.root/'raw'/sha).read_bytes()!=body:raise ValueError('Stored bytes changed')
        repo.append('genesis','turnover_evidence','TD_EVIDENCE_'+sid,existing,existing['first_recorded_at'])
        return existing
    repo.put_raw(body)
    source=dict(source_id=sid,url=receipt['url'],raw_sha256=sha,public_available_at=published_at,captured_at=receipt['captured_at'],first_recorded_at=seen,claims=claims,claims_scope='MANUAL_EXTRACTION_FROM_RETAINED_CAPTURE_NOT_AUTOMATIC_TRUTH_VERIFICATION',source_authority='ALLOWLISTED_PUBLIC_HTTPS_RETRIEVAL_LOCAL_RECEIPT',external_time_authentication=False,operational_release=False)
    repo.append('public','source','source:'+sid,source,seen)
    repo.append('genesis','turnover_evidence','TD_EVIDENCE_'+sid,source,seen)
    return source

def evidence_at(repo,source_id,cutoff,expected):
    if not isinstance(source_id,str) or not source_id:raise ValueError('Stored source ID required')
    source=repo.get('public','source:'+source_id)
    if source is None:raise ValueError('Unknown stored source')
    if not source_id.startswith('TD_') or source.get('source_authority')!='ALLOWLISTED_PUBLIC_HTTPS_RETRIEVAL_LOCAL_RECEIPT':raise ValueError('Turnover collector source required')
    raw=repo.root/'raw'/source['raw_sha256']
    if not raw.is_file() or hashlib.sha256(raw.read_bytes()).hexdigest()!=source['raw_sha256']:raise ValueError('Stored bytes missing/changed')
    at=moment(cutoff)
    if any(moment(source[k])>at for k in ['public_available_at','captured_at','first_recorded_at']):raise ValueError('Evidence was not recorded by cutoff')
    if not isinstance(expected,dict) or not expected or set(expected)-CLAIM_FIELDS:raise ValueError('Explicit supported source claims required')
    if any(source['claims'].get(k)!=v for k,v in expected.items()):raise ValueError('Source claims do not match request')
    return source

def assess(repo,rows,request,matchup_source_id,personnel_source_id=None,player=None):
    # Strict engine entrypoint; legacy research functions remain separate.
    validate(rows)
    if set(request)!={'game_id','team','opponent','cutoff_at','target_starts_at'}:raise ValueError('Identity-only team request required')
    if request['team']==request['opponent'] or moment(request['cutoff_at'])>moment(request['target_starts_at']):raise ValueError('Invalid pregame matchup')
    m=evidence_at(repo,matchup_source_id,request['cutoff_at'],{'game_id':request['game_id'],'starts_at':request['target_starts_at']})
    if {m['claims'].get('away'),m['claims'].get('home')}!={request['team'],request['opponent']}:raise ValueError('Source matchup mismatch')
    if player is not None:
        if set(player)!={'entity_id','role'} or player['role'] not in {'QB','BALL_CARRIER'}:raise ValueError('Explicit player identity/role required')
        ps=evidence_at(repo,personnel_source_id,request['cutoff_at'],dict(player,game_id=request['game_id'],team=request['team'],status='AVAILABLE'))
        if 'valid_until' not in ps['claims'] or moment(ps['claims']['valid_until'])<moment(request['cutoff_at']):raise ValueError('Expired personnel evidence')
    f=team_forecast(rows,request)
    return dict(f,forecast_target='TEAM',player_forecast=None,source_ids=[matchup_source_id]+([personnel_source_id] if player is not None else []),source_authentication='LOCAL_CAPTURE_INTEGRITY_NOT_EXTERNAL_TIME_OR_CLAIM_AUTHENTICATION',release=False)

def brief(case,validation,evidence_ids,blockers):
    return dict(input_type='INDEPENDENT_TURNOVER_RISK',status='HOLD_RESEARCH_ONLY',case=case,validation=validation,evidence_ids=list(evidence_ids),blockers=list(blockers),selection_adjustment=None,approved_lock=False,release=False,automatic_wagering=False)

def render_text(packet):
    return '# SHAUN — TURNOVER RISK\n\nHOLD — RESEARCH ONLY\n\n'+packet['case']+'\n\n'+packet['validation']+'\n\nRemaining: '+'; '.join(packet['blockers'])+'\n\nSelection adjustment: UNKNOWN / none authorized.\n'
