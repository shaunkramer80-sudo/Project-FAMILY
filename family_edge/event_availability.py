"""Extract event-context injury claims from retained ESPN summary bytes.

This format does not establish a complete event-specific availability review.
No roster omission, athlete Active field, or report list grants clearance.
"""
import copy,json
from urllib.parse import urlparse,parse_qs
from .availability_guard import _bytes,moment
from .availability_scenarios import bridge_review


def extract_summary(root, receipt, raw_path, event_id, as_of):
    if receipt.get('status')!='CAPTURED' or receipt.get('sport')!='NFL' or str(receipt.get('id'))!=str(event_id):
        raise ValueError('Exact retained NFL capture receipt required')
    url=urlparse(receipt['url'])
    if url.hostname!='site.api.espn.com' or url.path!='/apis/site/v2/sports/football/nfl/summary' or parse_qs(url.query).get('event')!=[str(event_id)]:
        raise ValueError('Source endpoint/event mismatch')
    captured=moment(receipt['captured_at']);now=moment(as_of)
    if captured>now:raise ValueError('Capture unavailable at decision time')
    payload=json.loads(_bytes(root,raw_path,receipt['sha256']))
    header=payload.get('header',{});events=header.get('competitions',[])
    if str(header.get('id'))!=str(event_id) or len(events)!=1 or str(events[0].get('id'))!=str(event_id):
        raise ValueError('Exact event identity mismatch')
    event=events[0];start=moment(event['date'])
    if captured>=start or now>=start or event.get('status',{}).get('type',{}).get('state')!='pre':
        raise ValueError('Nonpregame capture cannot enter this adapter')
    teams=[str(c.get('team',{}).get('id','')) for c in event.get('competitors',[])]
    if len(teams)!=2 or len(set(teams))!=2 or not all(teams):raise ValueError('Two exact team ids required')
    groups=payload.get('injuries');issues=[];players=[];sources={};seen={}
    if not isinstance(groups,list):groups=[];issues.append('MISSING_INJURY_SECTION')
    for group in groups:
        team=str(group.get('team',{}).get('id',''))
        if team not in teams:raise ValueError('Injury group outside event')
        for item in group.get('injuries',[]):
            a=item.get('athlete',{});pid=str(a.get('id',''));name=a.get('displayName')
            if not pid or not name:issues.append('PLAYER_IDENTITY_MISSING');continue
            effective=item.get('date');reason=None
            try:
                issued=moment(effective)
                if issued>captured:reason='REPORT_AFTER_CAPTURE'
                elif (now-issued).total_seconds()>86400:reason='STALE_REPORT'
            except (ValueError,TypeError):reason='REPORT_TIME_UNKNOWN'
            key=(team,pid);claimed=item.get('status','UNKNOWN');sid='injury_'+team+'_'+pid+'_'+str(len(players))
            if key in seen and seen[key]!=claimed:issues.append('CONFLICTING_PLAYER_REPORTS')
            seen[key]=claimed
            status={'Out':'OUT','Inactive':'INACTIVE','Questionable':'UNKNOWN','Doubtful':'UNKNOWN','Injured Reserve':'UNKNOWN'}.get(claimed,'UNKNOWN')
            if reason:issues.append(reason);status='UNKNOWN'
            # Preserve original clocks, even invalid ones, for audit. Never use
            # capture time as a made-up publisher/effective timestamp.
            sources[sid]=dict(url=receipt['url'],capture_status='CAPTURED',issued_at=effective,
                retrieved_at=receipt['captured_at'],raw_path=raw_path,raw_sha256=receipt['sha256'],
                event_ids=[str(event_id)],team_ids=[team],kind='EVENT_CONTEXT_INJURY_LIST')
            players.append(dict(team_id=team,player_id=pid,name=name,roles=[],status=status,
                reported_status=claimed,status_scope='EVENT_CONTEXT_UNCONFIRMED',status_as_of=effective,
                source_id=sid,extraction_issue=reason))
    issues.extend(['EVENT_AVAILABILITY_SCOPE_UNCONFIRMED','STARTER_ROLES_MISSING','COMPLETE_TEAM_REVIEW_MISSING'])
    return dict(schema_version=1,event_id=str(event_id),league='NFL',starts_at=event['date'],team_ids=teams,
        checked_at=as_of,conflicts=['CONFLICTING_PLAYER_REPORTS'] if 'CONFLICTING_PLAYER_REPORTS' in issues else [],
        unresolved_reports=sorted(set(issues)),sources=sources,players=players,
        team_checks={t:dict(coverage_complete=False,reported_injury_player_ids=sorted({p['player_id'] for p in players if p['team_id']==t})) for t in teams})


def ingest_summary_review(engine,case_id,node_id,evidence_id,row,receipt,raw_path,as_of):
    """Bind source-derived review to an existing decision; preserve original row."""
    if row.get('protected') or row.get('outcome_aware'):raise ValueError('Protected/outcome-aware input forbidden')
    review=extract_summary(engine.evidence_root,receipt,raw_path,row['event_id'],as_of)
    if row.get('league')!='NFL' or sorted(row.get('team_ids',[]))!=sorted(review['team_ids']) or moment(row['starts_at'])!=moment(review['starts_at']):
        raise ValueError('Decision event/team/start binding mismatch')
    revised=copy.deepcopy(row);revised['availability_review']=review
    ref=bridge_review(engine,case_id,node_id,evidence_id,revised,as_of,event_id=row['event_id'],
        team_ids=row['team_ids'],player_ids=[[p['team_id'],p['player_id']] for p in review['players']],evidence_kind='CAPTURED_SOURCE_CLAIM')
    return dict(evidence_ref=ref,review=review,status='UNKNOWN',operational_release=False,
                original_row_modified=False,forecast_effect_estimated=False)
