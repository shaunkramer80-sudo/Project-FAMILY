"""Source-bound dependency changes connected to the existing FL08 model API.

Research lanes only. Immutable baselines and revisions; no causal, authentication,
operational release, or predictive-improvement claim is implied by a software run.
"""
from pathlib import Path
from datetime import datetime, timezone
import json
import math

from .availability_guard import digest, moment, _bytes
from .breakthrough.intelligence import identity, json_native, outcome_keys
from .exact_market_replay import read_seal, write_once
from .learning_lab import predict

SOURCE_FIELDS = {'source_id', 'published_at', 'retrieved_at', 'raw_path', 'raw_sha256'}
REPORT_FIELDS = {'case_id', 'node_id', 'status', 'features', 'effective_at',
                 'outcome_aware', 'protected', 'evidence_kind'}
LANES = {'SYNTHETIC_DEMO', 'RECONSTRUCTED_RESEARCH'}


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_graph(nodes, recommendations, features):
    if not isinstance(nodes, list) or not nodes or len(nodes) > 1000:
        raise ValueError('1–1000 explicit dependency nodes required')
    by_id = {}
    owners = {}
    for node in nodes:
        if set(node) != {'id', 'parents', 'features', 'critical'}:
            raise ValueError('Exact dependency node schema required')
        identity(node['id'])
        if node['id'] in by_id or type(node['critical']) is not bool:
            raise ValueError('Duplicate node or missing criticality')
        if not isinstance(node['parents'], list) or not isinstance(node['features'], list):
            raise ValueError('Explicit parent/feature lists required')
        if len(set(node['parents'])) != len(node['parents']):
            raise ValueError('Duplicate parent')
        for feature in node['features']:
            if feature in owners or feature not in features:
                raise ValueError('A trained feature must have one declared owner')
            owners[feature] = node['id']
        by_id[node['id']] = node
    if set(owners) != set(features):
        raise ValueError('All trained features require dependency coverage')
    pending = set(by_id)
    visited = set()
    while pending:
        ready = {n for n in pending if set(by_id[n]['parents']) <= visited}
        if not ready:
            raise ValueError('Unknown parent or dependency cycle')
        pending -= ready
        visited |= ready
    if not isinstance(recommendations, list) or not recommendations:
        raise ValueError('Recommendations with dependency identities required')
    ids = set()
    for rec in recommendations:
        if set(rec) != {'id', 'depends_on'} or not isinstance(rec['depends_on'], list):
            raise ValueError('Exact recommendation schema required')
        identity(rec['id'])
        if rec['id'] in ids or not rec['depends_on'] or not set(rec['depends_on']) <= set(by_id):
            raise ValueError('Duplicate recommendation or unknown dependency')
        ids.add(rec['id'])
    return by_id


def downstream(nodes, changed):
    affected = set(changed)
    while True:
        enlarged = affected | {n['id'] for n in nodes if set(n['parents']) & affected}
        if enlarged == affected:
            return sorted(affected)
        affected = enlarged


class DependencyScenarios:
    def __init__(self, root, evidence_root):
        self.root = Path(root)
        self.evidence_root = evidence_root

    def _path(self, case_id, revision_id):
        return self.root / identity(case_id) / (identity(revision_id) + '.json')

    def _save(self, path, body, request):
        request_hash = digest(request)
        if path.exists():
            prior = read_seal(path)
            if prior['body']['request_hash'] != request_hash:
                raise ValueError('Immutable decision version cannot be rewritten')
            return prior
        return write_once(path, {**body, 'request_hash': request_hash,
            'execution_at': datetime.now(timezone.utc).isoformat(),
            'independent_validation': False, 'operational_release': False,
            'causal_effect_established': False})

    def _evidence(self, case_id, graph, refs, as_of, max_age, lane):
        if not isinstance(refs, list):
            raise ValueError('Evidence references must be a list')
        by_id = {n['id']: n for n in graph}
        # Root dependencies can carry critical availability without a fitted
        # numeric feature. They still need evidence; absence is never healthy.
        groups = {n: [] for n, v in by_id.items() if v['features'] or not v['parents']}
        excluded, seen, kept = [], {}, []
        for ref in refs:
            if not isinstance(ref, dict) or set(ref) != SOURCE_FIELDS:
                raise ValueError('Exact captured-source provenance required')
            identity(ref['source_id'])
            if ref['source_id'] in seen:
                if seen[ref['source_id']] != ref:
                    raise ValueError('Source identity reused with different evidence')
                continue
            seen[ref['source_id']] = ref
            raw = json.loads(_bytes(self.evidence_root, ref['raw_path'], ref['raw_sha256']))
            allowed = [REPORT_FIELDS | extra for extra in (set(), {'expires_at'}, {'audit_path','audit_sha256'}, {'expires_at','audit_path','audit_sha256'})]
            if set(raw) not in allowed or raw['case_id'] != case_id or raw['node_id'] not in groups:
                raise ValueError('Evidence case/node/schema mismatch')
            if 'audit_path' in raw:
                _bytes(self.evidence_root, raw['audit_path'], raw['audit_sha256'])
            if raw['outcome_aware'] is not False or raw['protected'] is not False or outcome_keys(raw['features']):
                raise ValueError('Outcome-aware or protected evidence cannot enter forecast scenarios')
            if raw['evidence_kind'] not in {'SYNTHETIC', 'CAPTURED_SOURCE_CLAIM'}:
                raise ValueError('Explicit evidence kind required')
            if lane == 'SYNTHETIC_DEMO' and raw['evidence_kind'] != 'SYNTHETIC':
                raise ValueError('Synthetic and captured evidence lanes cannot be mixed')
            if lane == 'RECONSTRUCTED_RESEARCH' and raw['evidence_kind'] == 'SYNTHETIC':
                raise ValueError('Synthetic evidence cannot masquerade as reconstructed source evidence')
            if raw['status'] not in {'CONFIRMED_SOURCE_CLAIM', 'UNKNOWN', 'DISPUTED'}:
                raise ValueError('Unknown evidence status')
            values = raw['features']
            expected = set(by_id[raw['node_id']]['features'])
            if not isinstance(values, dict) or (raw['status'] == 'CONFIRMED_SOURCE_CLAIM' and set(values) != expected):
                raise ValueError('Confirmed evidence must bind every owned feature')
            if not set(values) <= expected or any(not finite(v) for v in values.values()):
                raise ValueError('Unknown or nonfinite source feature')
            if 'expires_at' in raw:
                moment(raw['expires_at'])
            published, captured, effective = map(moment, (ref['published_at'], ref['retrieved_at'], raw['effective_at']))
            if effective > published or published > captured:
                raise ValueError('Source chronology inconsistent')
            kept.append(ref)
            if captured > moment(as_of):
                excluded.append({'source_id': ref['source_id'], 'reason': 'UNAVAILABLE_AT_CUTOFF'})
                continue
            groups[raw['node_id']].append((effective, raw, ref))
        states, features = {}, {}
        for node, reports in groups.items():
            state = {'status': 'UNKNOWN', 'reason': 'MISSING_EVIDENCE', 'features': {}, 'source_ids': []}
            if reports:
                latest = max(x[0] for x in reports)
                current = [x for x in reports if x[0] == latest]
                state['source_ids'] = sorted(x[2]['source_id'] for x in current)
                variants = {digest({'status': x[1]['status'], 'features': x[1]['features']}) for x in current}
                if len(variants) > 1 or any(x[1]['status'] == 'DISPUTED' for x in current):
                    state.update(status='DISPUTED', reason='CONFLICTING_SOURCE_CLAIMS')
                elif any('expires_at' in x[1] and moment(as_of) >= moment(x[1]['expires_at']) for x in current):
                    state['reason'] = 'EXPIRED_ADAPTER_ASSESSMENT'
                elif (moment(as_of) - latest).total_seconds() > max_age:
                    state['reason'] = 'STALE_EVIDENCE'
                elif current[0][1]['status'] == 'UNKNOWN':
                    state['reason'] = 'SOURCE_EXPLICIT_UNKNOWN'
                else:
                    state.update(status='CONFIRMED_SOURCE_CLAIM', reason=None,
                                 features=current[0][1]['features'])
                    features.update(state['features'])
            states[node] = state
        unresolved = downstream(graph, [node for node, state in states.items()
                                       if state['status'] != 'CONFIRMED_SOURCE_CLAIM'])
        critical_unknown = sorted(node for node in unresolved if by_id[node]['critical'])
        return {'nodes': states, 'features': features, 'critical_unknown': critical_unknown,
                'unresolved_nodes': unresolved, 'excluded': excluded, 'refs': kept,
                'publisher_authentication': 'NOT_ESTABLISHED_BY_LOCAL_HASH'}

    def _assessment(self, packet, graph, recommendations, evidence, scenarios):
        complete = set(evidence['features']) == set(packet['protocol']['feature_names'])
        base = predict(packet, evidence['features']) if complete else None
        if not isinstance(scenarios, list) or len(scenarios) > 100:
            raise ValueError('Explicit scenario list; this local batch supports up to100')
        results, ids = [], set()
        for scenario in scenarios:
            if set(scenario) != {'id', 'feature_changes', 'rationale'}:
                raise ValueError('Exact named hypothetical scenario required')
            identity(scenario['id'])
            changes = scenario['feature_changes']
            if scenario['id'] in ids or not isinstance(changes, dict) or not changes:
                raise ValueError('Unique scenario with explicit changed inputs required')
            ids.add(scenario['id'])
            if not set(changes) <= set(packet['protocol']['feature_names']) or any(not finite(v) for v in changes.values()):
                raise ValueError('Scenario cannot inject unknown or outcome features')
            if not isinstance(scenario['rationale'], str) or not scenario['rationale'].strip():
                raise ValueError('Hypothesis rationale required')
            result = predict(packet, {**evidence['features'], **changes}) if complete else None
            delta = result['positive_objective_probability'] - base['positive_objective_probability'] if result else None
            results.append({**scenario, 'forecast': result, 'probability_difference': delta,
                'status': 'ASSUMPTION_NOT_CAUSAL_ESTIMATE' if result else 'UNKNOWN_BASELINE_INPUTS'})
        held = set(downstream(graph, evidence['critical_unknown']))
        return {'forecast': base, 'scenarios': results,
                'status': 'HOLD_CRITICAL_UNKNOWN' if held else 'RESEARCH_READY' if complete else 'UNKNOWN_INPUTS',
                'recommendations': [{'id': r['id'], 'status': 'HOLD' if held & set(r['depends_on']) else 'UNKNOWN_INPUTS' if set(evidence['unresolved_nodes']) & set(r['depends_on']) else 'RESEARCH_ONLY',
                                      'critical_dependencies': sorted(held & set(r['depends_on']))}
                                     for r in recommendations]}

    def register(self, case_id, packet, graph, recommendations, evidence_refs,
                 as_of, deadline, lane, max_age_seconds=3600):
        identity(case_id)
        if lane not in LANES or not finite(max_age_seconds) or max_age_seconds <= 0:
            raise ValueError('Explicit research lane and positive freshness budget required')
        if not json_native(packet) or packet.get('source_scope') not in {'SYNTHETIC_DEMO', 'REUSED_DEVELOPMENT'}:
            raise ValueError('Existing fitted research model packet required')
        if (lane == 'SYNTHETIC_DEMO') != (packet['source_scope'] == 'SYNTHETIC_DEMO'):
            raise ValueError('Model and scenario lane mismatch')
        if not moment(packet['protocol']['selection_end']) < moment(as_of) < moment(deadline):
            raise ValueError('Model selection must precede decision; decision must precede deadline')
        validate_graph(graph, recommendations, packet['protocol']['feature_names'])
        evidence = self._evidence(case_id, graph, evidence_refs, as_of, max_age_seconds, lane)
        request = dict(case_id=case_id, packet=packet, graph=graph, recommendations=recommendations,
            evidence_refs=evidence_refs, as_of=as_of, deadline=deadline, lane=lane,
            max_age_seconds=max_age_seconds)
        body = {**request, 'revision_id': 'BASELINE', 'model_sha256': digest(packet),
                'evidence': evidence, 'assessment': self._assessment(packet, graph, recommendations, evidence, []),
                'originally_sealed_pregame_claim': False}
        return self._save(self._path(case_id, 'BASELINE'), body, request)

    def revise(self, case_id, revision_id, as_of, evidence_refs, scenarios=None, parent_revision='BASELINE'):
        if revision_id == 'BASELINE' or revision_id == parent_revision:
            raise ValueError('Revision must have a distinct identity')
        if not isinstance(evidence_refs, list):
            raise ValueError('Evidence references must be a list')
        baseline = read_seal(self._path(case_id, 'BASELINE'))
        parent = read_seal(self._path(case_id, parent_revision))
        b, p = baseline['body'], parent['body']
        if p['case_id'] != case_id or (parent_revision != 'BASELINE' and p['baseline_hash'] != baseline['sha256']):
            raise ValueError('Parent is outside this baseline lineage')
        if not moment(p['as_of']) <= moment(as_of) < moment(b['deadline']):
            raise ValueError('Revision precedes parent or follows decision deadline')
        merged = p['evidence']['refs'] + evidence_refs
        evidence = self._evidence(case_id, b['graph'], merged, as_of, b['max_age_seconds'], b['lane'])
        assessment = self._assessment(b['packet'], b['graph'], b['recommendations'], evidence, scenarios or [])
        changed = sorted(n for n, state in evidence['nodes'].items()
                         if any(state[k] != p['evidence']['nodes'][n][k] for k in ('status', 'features', 'reason')))
        affected = downstream(b['graph'], changed)
        before, after = p['assessment']['forecast'], assessment['forecast']
        body = {'case_id': case_id, 'revision_id': revision_id, 'as_of': as_of,
                'baseline_hash': baseline['sha256'], 'parent_hash': parent['sha256'],
                'parent_revision': parent_revision, 'model_sha256': b['model_sha256'],
                'lane': b['lane'], 'evidence': evidence, 'assessment': assessment,
                'changed_nodes': changed, 'affected_nodes': affected,
                'affected_recommendations': [r['id'] for r in b['recommendations'] if set(r['depends_on']) & set(affected)],
                'probability_difference': after['positive_objective_probability'] - before['positive_objective_probability'] if before and after else None,
                'originally_sealed_pregame_claim': False}
        request = dict(case_id=case_id, revision_id=revision_id, as_of=as_of,
                       evidence_refs=evidence_refs, scenarios=scenarios or [], parent_revision=parent_revision)
        return self._save(self._path(case_id, revision_id), body, request)
