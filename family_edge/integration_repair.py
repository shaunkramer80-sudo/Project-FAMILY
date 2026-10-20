"""FL329.1 canonical integration gate; fixed registered research baseline, no release."""
from pathlib import Path
import json,hashlib
from .domain import digest,moment
from .availability_guard import _bytes
from .weekly_decision_bridge import plan_rows,implementation_hash
from .shay_weekly import cents
from .exact_market_replay import write_once,read_seal

POLICY_SHA256='77fcacc93248b0f5f4aa8a1d0ca87a804ec8716d72bbbd355149b90df3ea44b3'

def policy():
    return json.loads(_bytes(Path(__file__).parent,'fl3291_policy.json',POLICY_SHA256))

def coverage(data):
    p=policy()
    if digest(data)!=p['baseline_sha256']:raise ValueError('Unregistered or changed baseline; reviewed policy version required')
    rows=[{'date':r['date'],'candidate_id':r['candidate_id']} for r in plan_rows(data)]
    if not rows or rows!=p['candidate_rows']:raise ValueError('Required candidate coverage missing/changed')
    return p

def risk_envelope(data,risk):
    p=coverage(data);alloc=p['allocations'];costs=risk['proposed_costs'];inc=risk.get('incurred_by_allocation_cents')
    if not isinstance(inc,dict) or set(inc)!=set(alloc):raise ValueError('Complete per-allocation incurred inventory required')
    extra=[];totals={k:0 for k in alloc};ids=set()
    for k,v in inc.items():
        if v is None:extra.append('UNKNOWN_INCURRED_ALLOCATION_'+k)
        else:cents(v)
    for row in costs:
        if set(row)!={'id','allocation_id','date','stake_cents','fee_cents'}:raise ValueError('Cost must bind a registered allocation')
        k=row['allocation_id']
        if k not in alloc or row['date']!=alloc[k]['date']:raise ValueError('Unknown or wrong-day allocation')
        if not isinstance(row['id'],str) or not row['id'].strip() or row['id'] in ids:raise ValueError('Unique nonempty cost ID required')
        ids.add(row['id']);cents(row['stake_cents']);cents(row['fee_cents']);totals[k]+=row['stake_cents']+row['fee_cents']
    for k,a in alloc.items():
        if totals[k]+(inc[k] or 0)>a['gross_ceiling_cents']:extra.append('ALLOCATION_GROSS_CAP_EXCEEDED_'+k)
    for day,known in risk['incurred_by_date_cents'].items():
        subset=[inc[k] for k,a in alloc.items() if a['date']==day]
        if known is not None and subset and all(v is not None for v in subset) and sum(subset)!=known:raise ValueError('Allocation and daily incurred totals disagree')
    legacy={k:v for k,v in risk.items() if k!='incurred_by_allocation_cents'}
    legacy['proposed_costs']=[{k:v for k,v in r.items() if k!='allocation_id'} for r in costs]
    from .integrated_rehearsal import _legacy_risk_envelope
    result=_legacy_risk_envelope(data,legacy);result['reasons']+=extra;result['proposed_by_allocation_cents']=totals;result['coverage_policy_sha256']=POLICY_SHA256
    return result

def rehearse(data,packet,root,evidence_root):
    p=coverage(data);at=moment(packet['as_of'])
    if not moment(p['registered_at'])<=at<=moment(p['valid_until']):raise ValueError('Registered research bundle outside policy validity window; refresh required')
    rs=packet['research_inputs'];ps=packet['ticket_panels']
    if len(rs)!=len(p['required_artifacts']) or {r['id'] for r in rs}!=set(p['required_artifacts']):raise ValueError('Required research component inventory missing/duplicated/changed')
    if len(ps)!=len(p['required_panels']) or {r['id'] for r in ps}!=set(p['required_panels']):raise ValueError('Required ticket-panel inventory missing/duplicated/changed')
    verified=[]
    for row in rs:
        if set(row)!={'id','status','source_sha256','artifact_path','selection_adjustment'}:raise ValueError('Exact artifact-linked research schema required')
        spec=p['required_artifacts'][row['id']]
        if row['artifact_path']!=spec['path'] or row['source_sha256']!=spec['sha256']:raise ValueError('Research artifact identity/hash mismatch')
        body=json.loads(_bytes(evidence_root,row['artifact_path'],row['source_sha256']))
        if body.get('release') is not False or body.get('validated_improvements')!=0:raise ValueError('Unexpected research artifact status; independent reevaluation required')
        if row['status']!='HOLD_RESEARCH_ONLY' or row['selection_adjustment'] is not None:raise ValueError('Research promotion prohibited')
        verified.append(dict(id=row['id'],sha256=row['source_sha256'],verification='REGISTERED_LOCAL_BYTES_NOT_EXTERNAL_AUTHENTICATION'))
    for row in ps:
        if row['selection_ids']!=p['required_panels'][row['id']]:raise ValueError('Registered parlay legs changed')
    checked_risk=risk_envelope(data,packet['risk'])
    # The old pure engine is retained explicitly for historical tests/reproduction.
    legacy=json.loads(json.dumps(packet));legacy['research_inputs']=[{k:v for k,v in r.items() if k!='artifact_path'} for r in rs]
    legacy['risk'].pop('incurred_by_allocation_cents')
    legacy['risk']['proposed_costs']=[{k:v for k,v in r.items() if k!='allocation_id'} for r in legacy['risk']['proposed_costs']]
    from .integrated_rehearsal import _legacy_rehearse
    result=_legacy_rehearse(data,legacy,root,evidence_root);result['risk']=checked_risk
    result['reasons']=list(dict.fromkeys(result['reasons']+checked_risk['reasons']))
    result['component_coverage']={'policy_sha256':POLICY_SHA256,'candidate_rows':len(p['candidate_rows']),'research_artifacts':verified,'ticket_panels':list(p['required_panels']),'status':'COMPLETE_REQUIRED_INVENTORY_ONLY_NOT_OPERATIONAL_RELEASE'}
    result['implementation_hash']=implementation_hash();return result

def record(root,run_id,data,packet,evidence_root):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run ID required')
    p=Path(root)/run_id;inputs={'data':data,'packet':packet,'implementation_hash':implementation_hash(),'coverage_policy_sha256':POLICY_SHA256};result=rehearse(data,packet,root,evidence_root)
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=inputs or read_seal(p/'RESULT.json')['body']!=result:raise ValueError('Immutable implementation/input/result conflict; new run required')
        return result
    write_once(p/'INPUT.json',inputs);write_once(p/'RESULT.json',result);return result
