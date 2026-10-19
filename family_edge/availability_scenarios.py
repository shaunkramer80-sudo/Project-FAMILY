"""Bridge the existing availability guard to featureless scenario dependencies.

No numerical injury effect is invented. Full source-linked reviews are retained;
normalized statuses mean gate disposition, not healthy players or release approval.
"""
import json
import hashlib
from datetime import timedelta
from pathlib import Path
from .availability_guard import assess_availability, digest, moment, _bytes
from .exact_market_replay import write_once, read_seal
from .breakthrough.intelligence import identity
from .injury_sources import inspect_feed


def bridge_review(engine, case_id, node_id, evidence_id, row, as_of, *,
                  event_id, team_ids, player_ids, evidence_kind):
    """Publish an immutable adapter record. Caller passes returned ref to register/revise.

    The node must be a critical featureless root. Existing source-byte and forecast
    binding checks remain authoritative. Capture/effective clocks are preserved in
    audit evidence; adapter evaluation time is explicitly separate.
    """
    for key in (case_id,node_id,evidence_id): identity(key)
    moment(as_of)
    if row.get('outcome_aware') or row.get('protected'):
        raise ValueError('Outcome-aware or protected input forbidden')
    if evidence_kind not in {'SYNTHETIC','CAPTURED_SOURCE_CLAIM'}:
        raise ValueError('Explicit evidence origin required')
    if row.get('event_id') != event_id or sorted(row.get('team_ids',[])) != sorted(team_ids):
        raise ValueError('Exact event/team identity mismatch')
    review=row.get('availability_review') or {}
    actual=sorted((p.get('team_id'),p.get('player_id')) for p in review.get('players',[]))
    if actual != sorted(tuple(p) for p in player_ids):
        raise ValueError('Exact reviewed entity inventory mismatch')
    result=assess_availability(row,as_of,engine.evidence_root)
    reasons=result['reasons']
    status='CONFIRMED_SOURCE_CLAIM' if result['status']=='PASS_AVAILABILITY_ONLY' else 'UNKNOWN'
    if review.get('conflicts') or 'PLAYER_STATUS_DUPLICATED_OR_CONFLICTING' in reasons: status='DISPUTED'
    # Never turn an old, future or missing input into a model feature. This is
    # a snapshot of the availability gate at as_of, not a new publisher report.
    report=dict(case_id=case_id,node_id=node_id,status=status,features={},
                effective_at=as_of,outcome_aware=False,protected=False,evidence_kind=evidence_kind)
    if status=='CONFIRMED_SOURCE_CLAIM':
        expiry=moment(result['valid_until'])
        tightening=moment(row['starts_at'])-timedelta(minutes=90)
        if moment(as_of)<tightening: expiry=min(expiry,tightening)
        report['expires_at']=expiry.isoformat()
    audit=dict(adapter='EXISTING_AVAILABILITY_GUARD_V1',evaluated_at=as_of,
        event_id=event_id,team_ids=team_ids,player_ids=player_ids,
        source_review=row,guard_result=result,evidence_kind=evidence_kind,
        publisher_authentication='NOT_ESTABLISHED_BY_HASH',
        operational_release=False,forecast_effect_estimated=False)
    binding=dict(case_id=case_id,node_id=node_id,event_id=event_id,team_ids=sorted(team_ids))
    binding_path=engine.root/identity(case_id)/(identity(node_id)+'_binding.json')
    if binding_path.exists():
        if read_seal(binding_path)['body']!=binding: raise ValueError('Dependency event binding cannot change')
    else: write_once(binding_path,binding)
    target=Path(engine.evidence_root)/'availability_adapter'/case_id/evidence_id
    audit_path=target/'audit.json'
    if audit_path.exists():
        if digest(read_seal(audit_path)['body']) != digest(audit): raise ValueError('Adapter evidence is immutable')
    else: write_once(audit_path,audit)
    report['audit_path']=str(audit_path.relative_to(engine.evidence_root))
    report['audit_sha256']=hashlib.sha256(audit_path.read_bytes()).hexdigest()
    raw=json.dumps(report,sort_keys=True).encode();path=target/'report.json'
    if path.exists() and path.read_bytes()!=raw: raise ValueError('Adapter report is immutable')
    path.write_bytes(raw)
    return dict(source_id=evidence_id,published_at=as_of,retrieved_at=as_of,
        raw_path=str(path.relative_to(engine.evidence_root)),raw_sha256=hashlib.sha256(raw).hexdigest())


def revise_availability(engine, case_id, revision_id, node_id, row, as_of, *,
                        event_id, team_ids, player_ids, evidence_kind, parent_revision='BASELINE'):
    base=read_seal(engine._path(case_id,'BASELINE'))['body']
    nodes=[n for n in base['graph'] if n['id']==node_id]
    if len(nodes)!=1 or nodes[0]['features'] or nodes[0]['parents'] or not nodes[0]['critical']:
        raise ValueError('Availability needs a critical featureless root')
    expected='SYNTHETIC' if base['lane']=='SYNTHETIC_DEMO' else 'CAPTURED_SOURCE_CLAIM'
    if evidence_kind!=expected: raise ValueError('Evidence lane mismatch')
    ref=bridge_review(engine,case_id,node_id,revision_id,row,as_of,event_id=event_id,
        team_ids=team_ids,player_ids=player_ids,evidence_kind=evidence_kind)
    return engine.revise(case_id,revision_id,as_of,[ref],parent_revision=parent_revision)


def inspect_retained_feed(evidence_root, receipt, team_ids, as_of):
    """Read actual captured feed bytes through the existing parser; never clearance."""
    if receipt.get('status')!='CAPTURED' or moment(receipt['retrieved_at'])>moment(as_of):
        raise ValueError('Source was unavailable at cutoff')
    raw=_bytes(evidence_root,receipt['name'],receipt['sha256'])
    parsed=inspect_feed(json.loads(raw),team_ids,as_of)
    return dict(source_receipt=receipt,inspection=parsed,event_binding='UNCONFIRMED',
                scenario_status='UNKNOWN',operational_release=False)
