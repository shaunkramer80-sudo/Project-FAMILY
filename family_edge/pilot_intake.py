"""Bounded, read-only CSV intake; local attestations are not authenticated consent."""
import csv, io, json, hashlib, html
from pathlib import Path
from .availability_guard import _bytes, moment, digest
from .dependency_scenarios import DependencyScenarios, validate_graph, downstream
from .exact_market_replay import read_seal, write_once
from .breakthrough.intelligence import identity

FIELDS=['case_id','node_id','entity_id','source_id','status','effective_at','captured_at','outcome_aware']

def run_intake(root, evidence_root, case_id, revision_id, csv_path, csv_sha256,
               authorization, nodes, commitments, as_of, lane, max_age_seconds=3600,
               parent_revision=None):
    identity(case_id); identity(revision_id)
    if lane not in {'SYNTHETIC_DEMO','RECONSTRUCTED_RESEARCH'}: raise ValueError('Explicit research lane required')
    if type(max_age_seconds) is not int or max_age_seconds<=0: raise ValueError('Positive freshness budget required')
    moment(as_of)
    if not 1<=len(nodes)<=10 or not 1<=len(commitments)<=20: raise ValueError('Pilot scope exceeded')
    if any(set(n)!={'id','entity_id','parents','critical'} for n in nodes): raise ValueError('Exact node schema required')
    for n in nodes: identity(n['entity_id'])
    if len({n['entity_id'] for n in nodes})!=len(nodes): raise ValueError('Duplicate entity identity')
    graph=[{k:v for k,v in n.items() if k!='entity_id'}|{'features':[]} for n in nodes]
    validate_graph(graph,commitments,[])
    if any(n['parents'] for n in nodes):
        # Existing evidence evaluator accepts roots or feature-bearing nodes.
        # For intake every declared node is assessed independently, then propagated.
        assess_graph=[dict(n,parents=[]) for n in graph]
    else: assess_graph=graph
    raw=_bytes(evidence_root,csv_path,csv_sha256)
    if len(raw)>1000000: raise ValueError('CSV exceeds pilot limit')
    if set(authorization)!={'case_id','csv_sha256','purpose','attested_by','attested_at','authorized'}: raise ValueError('Exact authorization attestation required')
    if authorization['case_id']!=case_id or authorization['csv_sha256']!=csv_sha256 or authorization['purpose']!='READ_ONLY_IMPACT' or authorization['authorized'] is not True or not authorization['attested_by'].strip() or moment(authorization['attested_at'])>moment(as_of): raise ValueError('Missing or mismatched authorization attestation')
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    if reader.fieldnames!=FIELDS: raise ValueError('Exact CSV header required; outcome columns prohibited')
    rows=list(reader)
    if len(rows)>200: raise ValueError('Too many source rows')
    mapping={n['id']:n['entity_id'] for n in nodes}; seen=set(); refs=[]
    store=Path(root)/'evidence'; store.mkdir(parents=True,exist_ok=True)
    def retain(body):
        b=json.dumps(body,sort_keys=True).encode(); sha=hashlib.sha256(b).hexdigest(); p=store/(sha+'.json')
        if p.exists():
            if p.read_bytes()!=b: raise ValueError('Retained evidence changed')
        else:
            with p.open('xb') as f:f.write(b)
        return p.name,sha
    original=store/(csv_sha256+'.csv')
    if original.exists():
        if original.read_bytes()!=raw: raise ValueError('Retained original CSV changed')
    else:
        with original.open('xb') as f: f.write(raw)
    audit_path,audit_hash=retain({'original_csv_sha256':csv_sha256,'original_csv_text':raw.decode('utf-8-sig'),'authorization':authorization})
    for index,row in enumerate(rows,2):
        if None in row or any(v is None for v in row.values()): raise ValueError('Malformed CSV row')
        if row['case_id']!=case_id or mapping.get(row['node_id'])!=row['entity_id']: raise ValueError('Case/node/entity mismatch')
        identity(row['source_id'])
        if row['source_id'] in seen: raise ValueError('Duplicate source identity')
        seen.add(row['source_id'])
        if row['outcome_aware']!='false': raise ValueError('Outcome-aware evidence prohibited')
        body={'case_id':case_id,'node_id':row['node_id'],'status':row['status'],'features':{},'effective_at':row['effective_at'],'outcome_aware':False,'protected':False,'evidence_kind':'SYNTHETIC' if lane=='SYNTHETIC_DEMO' else 'CAPTURED_SOURCE_CLAIM','audit_path':audit_path,'audit_sha256':audit_hash}
        p,h=retain(body)
        refs.append({'source_id':row['source_id'],'published_at':row['effective_at'],'retrieved_at':row['captured_at'],'raw_path':p,'raw_sha256':h})
    evidence=DependencyScenarios(Path(root)/'unused',store)._evidence(case_id,assess_graph,refs,as_of,max_age_seconds,lane)
    unknown=downstream(graph,[n for n,s in evidence['nodes'].items() if s['status']!='CONFIRMED_SOURCE_CLAIM'])
    parent=None
    if parent_revision:
        identity(parent_revision)
        if parent_revision==revision_id: raise ValueError('Distinct revision required')
        parent=read_seal(Path(root)/case_id/(parent_revision+'.json'))
        if parent['body']['nodes']!=nodes or parent['body']['commitments']!=commitments or parent['body']['lane']!=lane or moment(parent['body']['as_of'])>moment(as_of): raise ValueError('Parent scope or chronology mismatch')
    changed=sorted(n for n,s in evidence['nodes'].items() if parent and s!=parent['body']['evidence']['nodes'][n])
    affected=downstream(graph,changed)
    result={'case_id':case_id,'revision_id':revision_id,'lane':lane,'as_of':as_of,'nodes':nodes,'commitments':commitments,'csv_sha256':csv_sha256,'authorization':authorization,'authorization_status':'LOCAL_ATTESTATION_NOT_AUTHENTICATED','evidence':evidence,'row_bindings':[{'csv_row':i,'source_id':r['source_id'],'entity_id':r['entity_id']} for i,r in enumerate(rows,2)],'changed_nodes':changed,'affected_nodes':affected,'parent_hash':parent['sha256'] if parent else None,'operational_release':False,'independent_validation':False,'predicted_delay':None,'results':[{'id':c['id'],'status':'UNKNOWN' if set(c['depends_on'])&set(unknown) else 'SOURCE_CLAIMS_COMPLETE','affected':bool(set(c['depends_on'])&set(affected))} for c in commitments]}
    path=Path(root)/case_id/(revision_id+'.json')
    if path.exists():
        prior=read_seal(path)
        if prior['body']!=result: raise ValueError('Original decision cannot be overwritten')
        return prior
    return write_once(path,result)

def render_report(packet):
    """Escaped HTML and formula-safe CSV from structured sealed data only."""
    if digest(packet['body'])!=packet['sha256']: raise ValueError('Report seal mismatch')
    b=packet['body']; esc=html.escape
    out=io.StringIO(); w=csv.writer(out); w.writerow(['commitment','evidence_status','affected','report_sha256'])
    for r in b['results']: w.writerow([r['id'],r['status'],r['affected'],packet['sha256']])
    rows=''.join('<tr><td>'+esc(r['id'])+'</td><td>'+esc(r['status'])+'</td><td>'+str(r['affected'])+'</td></tr>' for r in b['results'])
    evidence=''.join('<li>'+esc(n)+': '+esc(s['status'])+' / '+esc(s['reason'] or 'current source claim')+'; sources '+esc(', '.join(s['source_ids']))+'</li>' for n,s in b['evidence']['nodes'].items())
    evidence += ''.join('<li>'+esc(ref['source_id'])+'; captured '+esc(ref['retrieved_at'])+'; effective '+esc(ref['published_at'])+'; source hash <code>'+ref['raw_sha256']+'</code></li>' for ref in b['evidence']['refs'])
    page='<!doctype html><meta name="viewport" content="width=device-width"><title>FAMILY impact review</title><style>body{font:18px system-ui;max-width:960px;margin:24px auto;padding:16px}td,th{padding:12px;text-align:left;border-bottom:1px solid #aaa}table{width:100%}code{overflow-wrap:anywhere}</style><h1>FAMILY — Change-impact review</h1><p>'+esc(b['lane'])+' | '+esc(b['case_id'])+' | '+esc(b['as_of'])+'</p><p>Research only. Complete source claims do not prove delivery or authenticate consent. No numerical delay or revenue prediction.</p><h2>Commitments</h2><table><tr><th>ID</th><th>Evidence</th><th>Affected by change</th></tr>'+rows+'</table><h2>Evidence and gaps</h2><ul>'+evidence+'</ul><h2>Trace</h2><p>Input CSV hash: <code>'+b['csv_sha256']+'</code></p><p>Report seal: <code>'+packet['sha256']+'</code></p><footer>Original decisions preserved. Independent validation pending.</footer>'
    return {'html':page,'csv':out.getvalue()}
