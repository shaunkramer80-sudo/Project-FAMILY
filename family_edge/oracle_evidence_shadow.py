"""Opt-in prospective ORACLE experiment using frozen, source-linked assumptions.

No coefficients are learned or supplied by default. The original baseline and
ORACLE remain intact. Unsupported observations retain a research question.
"""
from __future__ import annotations

from dataclasses import asdict
import hashlib
from pathlib import Path

from .domain import Event, FamilyError, FeatureSpec, Forecast, digest, finite, identifier, moment, now
from .engines import normal_win
from .snapshot import FORBIDDEN


def implementation_hash():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


class OracleEvidenceShadow:
    def __init__(self, repo, policy, specs):
        self.repo, self.policy = repo, policy
        self.specs = specs
        self.schema_hash = digest([asdict(s) for s in specs])

    def register(self, manifest):
        protocol_id = identifier(manifest['id'])
        rules = manifest.get('rules')
        if not isinstance(rules, list) or not 1 <= len(rules) <= 30:
            raise FamilyError('Declare 1–30 numeric rules; no inferred coefficients.')
        available = {s.name: s for s in self.specs}
        declared = []
        for rule in rules:
            name = rule['feature']
            if name in FORBIDDEN or name not in available or available[name].kind != 'numeric':
                raise FamilyError('Rule must reference an existing allowed numeric feature.')
            if any(r['feature'] == name for r in declared):
                raise FamilyError('Duplicate shadow feature rule.')
            rationale = rule.get('rationale')
            if not isinstance(rationale, str) or not rationale.strip():
                raise FamilyError('Each unvalidated coefficient requires an explicit rationale.')
            declared.append({'feature': name, 'coefficient': finite(rule['coefficient'], 'coefficient'),
                             'reference': finite(rule['reference'], 'reference'),
                             'scale': available[name].scale, 'rationale': rationale.strip(),
                             'evidence_class': 'SOURCE_LINKED_ASSUMPTION_NOT_VERIFIED_FACT'})
        maximum = finite(manifest['maximum_margin_adjustment'], 'maximum_margin_adjustment')
        sigma = finite(manifest['margin_sigma'], 'margin_sigma')
        age = manifest['maximum_evidence_age_minutes']
        if not 0 < maximum <= self.policy.maximum_shadow_adjustment or sigma <= 0:
            raise FamilyError('Positive bounded adjustment and explicit positive sigma required.')
        if type(age) is not int or not 1 <= age <= 10080:
            raise FamilyError('Evidence age must be 1–10080 minutes.')
        if any(r['scale'] <= 0 for r in declared):
            raise FamilyError('Feature scale must be positive.')
        definition = {'id': protocol_id, 'engine': 'ORACLE_EVIDENCE_SHADOW:' + protocol_id,
                      'schema_hash': self.schema_hash, 'rules': declared,
                      'maximum_margin_adjustment': maximum, 'margin_sigma': sigma,
                      'maximum_evidence_age_minutes': age,
                      'missing_rule': 'Keep baseline contribution; retain a research question.',
                      'coefficient_status': 'EXPLICIT_UNVALIDATED_MODELING_ASSUMPTIONS',
                      'implementation_sha256': implementation_hash()}
        key = 'oracle-evidence-protocol:' + protocol_id
        existing = self.repo.get('genesis', key)
        if existing:
            if existing['definition'] != definition:
                raise FamilyError('Shadow protocol is immutable; create a new version.')
            return existing
        record = {'definition': definition, 'definition_hash': digest(definition), 'frozen_at': now(),
                  'research_only': True, 'fortress': 'HOLD', 'vault': 'NO_PROMOTION'}
        return self.repo.append('genesis', 'oracle_evidence_protocol', key, record, record['frozen_at'])

    def protocol(self, protocol_id):
        record = self.repo.get('genesis', 'oracle-evidence-protocol:' + identifier(protocol_id))
        if record is None:
            raise FamilyError('Unknown frozen ORACLE evidence protocol.')
        definition = record['definition']
        if digest(definition) != record['definition_hash'] or definition['schema_hash'] != self.schema_hash:
            raise FamilyError('Protocol or active feature schema changed.')
        if definition['implementation_sha256'] != implementation_hash():
            raise FamilyError('Shadow implementation changed after protocol freeze.')
        return record

    def artifact(self, protocol_id):
        record = self.protocol(protocol_id)
        return {'adapter': 'family_edge.oracle_evidence_shadow.OracleEvidenceShadow', 'version': 1,
                'protocol_hash': record['definition_hash'],
                'implementation_sha256': record['definition']['implementation_sha256']}

    def predict(self, protocol_id, snapshot, baseline):
        record = self.protocol(protocol_id); definition = record['definition']
        event = Event.load(snapshot.event); self.policy.event_allowed(event, 'prospective')
        baseline.checked()
        if (snapshot.mode != 'prospective' or snapshot.schema_hash != self.schema_hash
                or moment(snapshot.cutoff) != moment(event.cutoff(self.policy))
                or moment(now()) >= moment(snapshot.cutoff)
                or moment(record['frozen_at']) >= moment(snapshot.cutoff)):
            raise FamilyError('Separate shadow inputs require the frozen schema and a future prospective cutoff.')
        if (baseline.event_id != event.id or baseline.snapshot_hash != snapshot.hash
                or baseline.target != 'home_margin'):
            raise FamilyError('Baseline and shadow must share event, target and information envelope.')
        used, deferred, delta = [], [], 0.0
        for rule in definition['rules']:
            name = rule['feature']
            try:
                if name not in snapshot.values or name not in snapshot.evidence:
                    raise FamilyError('Measured feature or source-linked evidence missing.')
                evidence = snapshot.evidence[name]
                source = self.repo.get('public', 'source:' + identifier(evidence['source_id']))
                if not source:
                    raise FamilyError('Source is not in eligible public-feature intake; imported GENESIS claims are not promoted.')
                cutoff = moment(snapshot.cutoff)
                for timestamp in (evidence['available_at'], evidence['recorded_at'], source['captured_at'], source['public_available_at']):
                    if moment(timestamp) > cutoff or moment(timestamp) > moment(now()):
                        raise FamilyError('Evidence or source was not available by this forecast.')
                age = (moment(now()) - moment(evidence['available_at'])).total_seconds() / 60
                if age > definition['maximum_evidence_age_minutes']:
                    raise FamilyError('Evidence exceeds frozen freshness window.')
                if not isinstance(evidence.get('locator'), str) or not evidence['locator'].strip():
                    raise FamilyError('Source locator is missing.')
                sha = source['local_sha256']
                if evidence['source_hash'] != sha:
                    raise FamilyError('Feature provenance differs from captured source.')
                raw = self.repo.root / 'raw' / sha
                if raw.is_symlink() or not raw.is_file() or hashlib.sha256(raw.read_bytes()).hexdigest() != sha:
                    raise FamilyError('Captured original source missing or changed.')
                spec = next(s for s in self.specs if s.name == name)
                value = spec.accept(snapshot.values[name])
                contribution = rule['coefficient'] * (value - rule['reference']) / rule['scale']
                finite(contribution, 'feature contribution')
                delta += contribution
                used.append({'feature': name, 'value': value, 'margin_contribution': contribution,
                             'source_provenance': dict(evidence), 'source_captured_at': source['captured_at'],
                             'evidence_class': rule['evidence_class'], 'publisher_identity_verified': False,
                             'locator_content_verified': False, 'coefficient_rationale': rule['rationale']})
            except (FamilyError, KeyError, ValueError, TypeError, OSError) as exc:
                deferred.append({'feature': name, 'reason': str(exc), 'retained_for_investigation': True,
                                 'next_question': 'Acquire eligible measured evidence; test the declared coefficient prospectively.'})
        delta = max(-definition['maximum_margin_adjustment'], min(definition['maximum_margin_adjustment'], delta))
        margin = baseline.home_margin + delta
        probability = baseline.home_win_probability if delta == 0 else normal_win(margin, definition['margin_sigma'])
        total = baseline.expected_total
        if total is not None:
            total = max(total, abs(margin))
        return Forecast(definition['engine'], baseline.target, event.id, snapshot.hash,
                        margin, probability, total,
                        {'baseline_engine': baseline.engine, 'baseline_artifact': baseline.artifact,
                         'margin_adjustment': delta, 'used_features': used, 'deferred_features': deferred,
                         'coefficient_status': definition['coefficient_status'], 'calibrated': False,
                         'probability_method': 'baseline preserved at zero delta; otherwise assumed normal margin',
                         'margin_sigma': definition['margin_sigma'], 'research_only': True,
                         'independent_validation': False, 'source_claims_not_promoted': True},
                        self.artifact(protocol_id)).checked()
