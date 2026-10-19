"""One-command conditional impact review. Assumptions never replace evidence."""
import csv
import io
import html
from pathlib import Path
from .pilot_intake import run_intake
from .dependency_scenarios import downstream
from .availability_guard import digest
from .breakthrough.intelligence import identity
from .exact_market_replay import write_once, read_seal


def paths_to(nodes, start, targets):
    children = {n['id']: [] for n in nodes}
    for n in nodes:
        for parent in n['parents']:
            children[parent].append(n['id'])
    result, queue = [], [[start]]
    while queue:
        path = queue.pop()
        if path[-1] in targets:
            result.append(path)
        queue.extend(path + [child] for child in sorted(children[path[-1]]))
    return sorted(result)


def compare(packet, scenarios):
    if digest(packet['body']) != packet['sha256']:
        raise ValueError('Baseline seal mismatch')
    if not isinstance(scenarios, list) or len(scenarios) != 3:
        raise ValueError('Exactly three explicit hypothetical scenarios required')
    b = packet['body']; known = {n['id'] for n in b['nodes']}
    seen, reviews = set(), []
    for s in scenarios:
        if set(s) != {'id', 'rationale', 'assumptions'}:
            raise ValueError('Exact scenario schema required')
        identity(s['id'])
        if s['id'] in seen or not isinstance(s['rationale'], str) or not s['rationale'].strip():
            raise ValueError('Unique scenario and rationale required')
        seen.add(s['id']); assumptions = s['assumptions']
        if not isinstance(assumptions, dict) or not assumptions or not set(assumptions) <= known:
            raise ValueError('Known dependency assumptions required')
        if any(v not in {'AVAILABLE', 'UNAVAILABLE', 'UNKNOWN'} for v in assumptions.values()):
            raise ValueError('Categorical assumptions only; no outcome or numerical effects')
        affected = set(downstream(b['nodes'], assumptions))
        unavailable = set(downstream(b['nodes'], [n for n,v in assumptions.items() if v == 'UNAVAILABLE']))
        unknown = set(downstream(b['nodes'], [n for n,v in assumptions.items() if v == 'UNKNOWN']))
        rows = []
        for c in b['commitments']:
            deps = set(c['depends_on'])
            traces = [{'node_id': n, 'paths': paths_to(b['nodes'], n, deps),
                       'source_ids': b['evidence']['nodes'][n]['source_ids'],
                       'evidence_status': b['evidence']['nodes'][n]['status']}
                      for n in sorted(assumptions) if paths_to(b['nodes'], n, deps)]
            rows.append({'id': c['id'], 'affected': bool(deps & affected), 'paths': traces,
                         'conditional_status': 'DEPENDENCY_UNAVAILABLE' if deps & unavailable else
                         'UNKNOWN' if deps & unknown else 'NO_UNAVAILABILITY_ASSUMED',
                         'baseline_evidence_status': next(r['status'] for r in b['results'] if r['id'] == c['id'])})
        reviews.append({**s, 'status': 'HYPOTHESIS_ONLY', 'commitments': rows})
    return {'baseline_hash': packet['sha256'], 'case_id': b['case_id'], 'lane': b['lane'],
            'as_of': b['as_of'], 'scenarios': reviews, 'operational_release': False,
            'independent_validation': False, 'probability': None, 'revenue_estimate': None}


def render(comparison):
    esc = html.escape
    cards = []
    out = io.StringIO(); writer = csv.writer(out)
    writer.writerow(['scenario','commitment','conditional_status','baseline_evidence_status','path'])
    for scenario in comparison['scenarios']:
        rows = []
        for c in scenario['commitments']:
            paths = [' → '.join(p + [c['id']]) for trace in c['paths'] for p in trace['paths']]
            writer.writerow([scenario['id'],c['id'],c['conditional_status'],c['baseline_evidence_status'],' | '.join(paths)])
            rows.append('<li><strong>'+esc(c['id'])+'</strong>: '+esc(c['conditional_status'])+
                        '<br>Original evidence: '+esc(c['baseline_evidence_status'])+
                        '<br>'+esc('; '.join(paths) or 'No dependency path affected')+'</li>')
        cards.append('<section><h2>'+esc(scenario['id'])+'</h2><p>'+esc(scenario['rationale'])+
                     '</p><p>Assumptions: '+esc(str(dict(sorted(scenario['assumptions'].items()))))+'</p><ul>'+''.join(rows)+'</ul></section>')
    return {'csv': out.getvalue(), 'html': '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>FAMILY scenario comparison</title><style>body{font:18px system-ui;margin:24px;padding:12px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:24px}section{border-top:3px solid #b38b36}li{margin-bottom:18px;overflow-wrap:anywhere}code{overflow-wrap:anywhere}</style><h1>FAMILY — Three ways this could unfold</h1><p>'+esc(comparison['lane'])+' · Hypothetical dependency scenarios, not delivery predictions.</p><main>'+''.join(cards)+'</main><p>Available does not mean on time. Original UNKNOWN evidence remains unresolved. No probabilities or revenue gains established.</p><footer>Baseline seal: <code>'+comparison['baseline_hash']+'</code></footer>'}


def run_pilot(intake, scenarios, output_root):
    from .pilot_preflight import preflight, acceptance_pack
    review=preflight(dict(intake=intake,scenarios=scenarios,output_root=output_root))
    if review['status']=='INVALID': raise ValueError('; '.join(review['errors']))
    packet = run_intake(**intake)
    result = compare(packet, scenarios)
    target = Path(output_root)/identity(intake['case_id'])/identity(intake['revision_id'])
    target.mkdir(parents=True, exist_ok=True)
    seal_path = target/'comparison.json'
    if seal_path.exists():
        seal = read_seal(seal_path)
        if seal['body'] != result: raise ValueError('Comparison cannot be overwritten')
    else:
        seal = write_once(seal_path, result)
    for name, text in render(result).items():
        path = target/('comparison.'+name)
        if path.exists():
            if path.read_bytes() != text.encode('utf-8'): raise ValueError('Report cannot be overwritten')
        else:
            with path.open('xb') as f: f.write(text.encode('utf-8'))
    acceptance=acceptance_pack(intake,seal,target)
    return {'comparison': seal, 'report_directory': str(target),'acceptance_pack':acceptance}
