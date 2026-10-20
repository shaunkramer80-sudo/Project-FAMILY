"""Reuse real intake validation in disposable storage before persistent execution."""
import copy
import hashlib
import html
import json
import tempfile
from pathlib import Path
from .availability_guard import digest
from .breakthrough.intelligence import identity
from .exact_market_replay import read_seal, write_once


def preflight(payload):
    from .pilot_intake import run_intake
    from .pilot_runner import compare
    try:
        if not isinstance(payload, dict) or set(payload) != {'intake','scenarios','output_root'}:
            raise ValueError('Request payload needs intake, scenarios and output_root')
        original = payload['intake']
        if not isinstance(original, dict): raise ValueError('Intake must be an object')
        for key in ('case_id','revision_id'): identity(original.get(key))
        for value in (original.get('root'),original.get('evidence_root'),payload['output_root']):
            if not isinstance(value,str) or not value.strip(): raise ValueError('Explicit storage paths required')
        with tempfile.TemporaryDirectory(prefix='family_preflight_') as temporary:
            intake=copy.deepcopy(original);intake['root']=temporary
            # Existing lineage seals are read-only inputs to the disposable validation.
            ids={original['revision_id']}
            if original.get('parent_revision'): ids.add(identity(original['parent_revision']))
            for revision in ids:
                path=Path(original['root'])/original['case_id']/(revision+'.json')
                if path.exists():
                    packet=read_seal(path)
                    write_once(Path(temporary)/original['case_id']/(revision+'.json'),packet['body'])
            packet=run_intake(**intake)
            result=compare(packet,payload['scenarios'])
            target=Path(payload['output_root'])/original['case_id']/original['revision_id']
            if (target/'comparison.json').exists() and read_seal(target/'comparison.json')['body']!=result:
                raise ValueError('Existing comparison differs; choose a new revision')
            warnings=[{'node_id':n,'status':s['status'],'reason':s['reason']}
                      for n,s in packet['body']['evidence']['nodes'].items()
                      if s['status']!='CONFIRMED_SOURCE_CLAIM']
            return {'status':'READY_FOR_RESEARCH','errors':[], 'warnings':warnings,
                    'request_hash':digest(payload),'input_csv_sha256':packet['body']['csv_sha256'],
                    'operational_release':False,'permission':'LOCAL_ATTESTATION_ONLY'}
    except (ValueError,TypeError,KeyError,OSError,UnicodeError) as exc:
        return {'status':'INVALID','errors':[str(exc)],'warnings':[],
                'operational_release':False,'permission':'NOT_AUTHENTICATED'}


def acceptance_pack(intake, comparison, directory):
    """Author checks and unresolved evidence; never a customer acceptance receipt."""
    target=Path(directory)
    baseline=read_seal(Path(intake['root'])/intake['case_id']/(intake['revision_id']+'.json'))
    if comparison['body']['baseline_hash']!=baseline['sha256']:
        raise ValueError('Comparison baseline identity mismatch')
    files={name:hashlib.sha256((target/name).read_bytes()).hexdigest()
           for name in ('comparison.json','comparison.html','comparison.csv')}
    b=baseline['body']
    pack={'case_id':b['case_id'],'lane':b['lane'],'baseline_hash':baseline['sha256'],
          'comparison_hash':comparison['sha256'],'input_csv_sha256':b['csv_sha256'],
          'files':files,'source_bindings':b['row_bindings'],'evidence':b['evidence'],
          'checks':{'three_scenarios':len(comparison['body']['scenarios'])==3,
                    'baseline_bound':True,'reports_present':True},
          'customer_acceptance':'NOT_OBTAINED','independent_review':'NOT_PERFORMED',
          'authorization':'LOCAL_ATTESTATION_NOT_AUTHENTICATED','operational_release':False}
    path=target/'acceptance.json'
    if path.exists():
        if read_seal(path)['body']!=pack: raise ValueError('Acceptance pack cannot be overwritten')
    else: write_once(path,pack)
    warnings=[n+': '+s['status']+' / '+str(s['reason']) for n,s in b['evidence']['nodes'].items() if s['status']!='CONFIRMED_SOURCE_CLAIM']
    page='<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>FAMILY pilot review</title><style>body{font:18px system-ui;max-width:850px;margin:auto;padding:24px}li{margin:12px 0}code{overflow-wrap:anywhere}</style><h1>FAMILY — Pilot acceptance review</h1><p>'+html.escape(b['lane'])+' · Prepared for review</p><h2>Delivered</h2><ul><li>Original baseline retained and linked</li><li>Three hypothetical scenarios</li><li>HTML and CSV comparison reports</li></ul><h2>Unresolved evidence</h2><ul>'+''.join('<li>'+html.escape(w)+'</li>' for w in warnings or ['No unresolved source claims in this snapshot; source truth still requires review.'])+'</ul><h2>Review still required</h2><p>Customer acceptance: not obtained. Independent review: not performed. Permission: local attestation only. Operational release: not granted.</p><p>Acceptance.json contains input row bindings, source timestamps and hashes for review.</p><footer>Baseline: <code>'+baseline['sha256']+'</code></footer>'
    output=target/'acceptance.html'
    if output.exists():
        if output.read_bytes()!=page.encode():raise ValueError('Acceptance report cannot be overwritten')
    else:
        with output.open('xb') as stream:stream.write(page.encode())
    return str(path)
