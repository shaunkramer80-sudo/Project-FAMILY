"""B8: immutable future-only research protocols for film-inspired PUBLIC proxies.

A film hypothesis is not an active baseline feature. Freeze a new prospective
feature-definition package, retain its source claims and independent LENS review
requirements, and collect later observations in GENESIS only. This module never
alters the old feature schema, forecast, outcome or protected legacy engine.

Written without executing, linting or validating per CODE-ONLY instruction.
"""
from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse
from dataclasses import asdict

from .domain import (Event, FamilyError, FeatureSpec, Policy, digest,
                     identifier, moment, now, stamp)
from .snapshot import FORBIDDEN
from .storage import Repository

HEX64 = re.compile(r'^[a-fA-F0-9]{64}$')
REQUIRED_DESIGN = (
    'target', 'primary_metric', 'cohort_definition', 'matched_failure_controls',
    'missing_data_policy', 'multiple_hypothesis_policy', 'stop_condition',
    'baseline_model_artifact_sha256', 'baseline_definition',
)
REQUIRED_PROXY = (
    'request_id', 'measurement_population', 'source_claim_scope',
    'units', 'availability_rule', 'measurement_method', 'feature_spec',
)


class FeatureVersionRegistry:
    """Strictly shadow-only registry; no implicit promotion or retroactive schema."""

    def __init__(self, repo: Repository, policy: Policy, active_specs: list[FeatureSpec]):
        self.repo, self.policy = repo, policy
        self.active_names = {s.name for s in active_specs}

    def _existing(self, version_id: str) -> dict:
        saved = self.repo.get('genesis', 'feature-protocol:' + identifier(version_id))
        if saved is None:
            raise FamilyError('Unknown proposed feature protocol version.')
        return saved

    def _design(self, design: dict) -> dict:
        if not isinstance(design, dict):
            raise FamilyError('Forward feature design must be a JSON object.')
        for field in REQUIRED_DESIGN:
            if not isinstance(design.get(field), str) or not design[field].strip():
                raise FamilyError('Missing research design declaration: ' + field)
        if design['target'] != 'home_margin':
            raise FamilyError('Do not silently change the frozen prediction target.')
        sha = str(design['baseline_model_artifact_sha256']).lower()
        if not HEX64.fullmatch(sha):
            raise FamilyError('Frozen baseline artifact hash must be an exact SHA-256 value.')
        days = design.get('minimum_distinct_event_dates')
        if type(days) is not int or days < 2:
            raise FamilyError('At least two independent prospective event dates must be declared.')
        return dict(design, baseline_model_artifact_sha256=sha)

    def _cohort(self, manifest: dict) -> dict:
        cohort = manifest.get('prospective_cohort')
        if not isinstance(cohort, dict):
            raise FamilyError('A declared league, event population and season list are required.')
        league = str(cohort.get('league', '')).upper()
        seasons = cohort.get('seasons')
        if not league or not isinstance(seasons, list) or not seasons:
            raise FamilyError('Cohort requires league and explicitly declared seasons.')
        if any(type(s) is not int or s < 1800 or s > 2200 for s in seasons):
            raise FamilyError('Cohort seasons must be bounded explicit integers.')
        if league == 'NFL' and any(s >= 2025 for s in seasons):
            raise FamilyError('2025+ NFL historical research holdout remains sealed.')
        if league == 'NFL' and 2024 in seasons:
            raise FamilyError('The repeatedly inspected 2024 NFL sample is not a fresh cohort.')
        population = str(cohort.get('population', '')).strip()
        if not population:
            raise FamilyError('Specify comparable team/opponent event population.')
        return {'league': league, 'seasons': sorted(set(seasons)),
                'population': population,
                'selection_rule': str(cohort.get('selection_rule', '')).strip()}

    def _proxy(self, row: dict, creation: str, opening: str) -> dict:
        if not isinstance(row, dict):
            raise FamilyError('Feature proxy definition must be an object.')
        for k in REQUIRED_PROXY:
            if k not in row or row[k] in (None, '', []):
                raise FamilyError('Proxy definition lacks: ' + k)
        request_id = identifier(str(row['request_id']))
        proposal = self.repo.get('film', request_id)
        if proposal is None or proposal.get('status') != 'PENDING_LENS_REVIEW':
            raise FamilyError('A retained film-to-LENS request is required for candidate feature.')
        if moment(proposal['discovered_at']) > moment(creation):
            raise FamilyError('Feature proposal has a future discovery timestamp.')
        if moment(proposal['earliest_future_eligible_at']) > moment(opening):
            raise FamilyError('New observation window precedes original film discovery limitation.')
        given = dict(row['feature_spec'])
        if given.get('name') != proposal['proposed_feature']:
            raise FamilyError('Feature schema name must match the immutable LENS request.')
        name = identifier(given['name'])
        if name in self.active_names or name in FORBIDDEN:
            raise FamilyError('A future proxy cannot modify an existing baseline or outcome field.')
        try:
            spec = FeatureSpec(**given)
        except TypeError as exc:
            raise FamilyError('Feature spec contains unsupported schema fields.') from exc
        if spec.kind not in ('numeric', 'boolean', 'category') or spec.scale <= 0 or spec.weight < 0:
            raise FamilyError('Feature spec requires recognized type, positive scale and nonnegative weight.')
        if spec.minimum is not None and spec.maximum is not None and spec.minimum > spec.maximum:
            raise FamilyError('Declared feature minimum is greater than maximum.')
        if spec.required:
            raise FamilyError('Exploratory proxy must not become a required historical feature.')
        for field in ('measurement_population', 'source_claim_scope', 'units',
                      'availability_rule', 'measurement_method'):
            if not isinstance(row[field], str) or not row[field].strip():
                raise FamilyError('Proxy protocol field must be a nonempty string: ' + field)
        if not isinstance(row.get('candidate_source_identities', []), list):
            raise FamilyError('Candidate publisher identity list must be explicit.')
        claims = []
        if not row.get('candidate_source_identities'):
            raise FamilyError('Freeze at least one declared candidate publisher identity.')
        for source_id in row.get('candidate_source_identities', []):
            declared_id = identifier(source_id)
            publisher = self.repo.get('public', 'publisher-identity:' + declared_id)
            if publisher is None:
                raise FamilyError('A candidate publisher must be separately registered as a claim.')
            claims.append({'id': declared_id, 'authentication': 'OPERATOR_DECLARED_UNVERIFIED'})
        return {
            'request_id': request_id,
            'origin_film_event_id': proposal['origin_event_id'],
            'origin_film_observed_at': proposal['film_recorded_at'],
            'film_discovered_at': proposal['discovered_at'],
            'feature_spec': asdict(spec),
            'measurement_population': row['measurement_population'],
            'source_claim_scope': row['source_claim_scope'],
            'units': row['units'],
            'availability_rule': row['availability_rule'],
            'measurement_method': row['measurement_method'],
            'candidate_source_identities': claims,
            'effect_suggested_not_confirmed': proposal['hypothesis'],
            'original_limitations': proposal['limitations'],
            'research_only': True,
        }

    def freeze_candidate(self, manifest: dict) -> dict:
        version_id = identifier(manifest['id'])
        key = 'feature-protocol:' + version_id
        submitted_hash = digest({k: v for k, v in manifest.items() if k != 'content_sha256'})
        previous = self.repo.get('genesis', key)
        if previous is not None:
            # Compare the ENTIRE submitted candidate definition on retry.
            if previous.get('submitted_definition_sha256') != submitted_hash:
                raise FamilyError('Frozen candidate version cannot be silently replaced.')
            return previous
        frozen_at = now()
        first_cutoff = stamp(manifest['first_eligible_pregame_cutoff'])
        if moment(first_cutoff) <= moment(frozen_at):
            raise FamilyError('A new candidate protocol cannot open at a past/current cutoff.')
        cohort = self._cohort(manifest)
        design = self._design(manifest['research_design'])
        parent_id = manifest.get('parent_version_id')
        if parent_id:
            prior = self._existing(parent_id)
            if prior['prospective_cohort']['league'] != cohort['league']:
                raise FamilyError('Cross-league protocol changes require a new independent root.')
            if moment(prior['frozen_at']) >= moment(frozen_at):
                raise FamilyError('Parent version must predate this proposed version.')
        features = manifest.get('proxies')
        if not isinstance(features, list) or not 1 <= len(features) <= 50:
            raise FamilyError('Register between 1 and 50 explicit candidate proxies.')
        proxies = [self._proxy(f, frozen_at, first_cutoff) for f in features]
        names = [p['feature_spec']['name'] for p in proxies]
        if len(set(names)) != len(names):
            raise FamilyError('Candidate protocol has duplicate feature definitions.')
        immutable_claims = {
            'version_id': version_id,
            'parent_version_id': parent_id,
            'first_eligible_pregame_cutoff': first_cutoff,
            'prospective_cohort': cohort,
            'research_design': design,
            'proxies': proxies,
            'notes': str(manifest.get('notes', '')),
        }
        content_hash = digest(immutable_claims)
        record = {
            'id': key, 'manifest_sha256': content_hash,
            'submitted_definition_sha256': submitted_hash,
            'frozen_at': frozen_at, **immutable_claims,
            'status': 'FROZEN_CANDIDATE_PROTOCOL_NOT_DEPLOYED',
            'lens_methodological_review': 'PENDING_HUMAN_OR_AUTHORIZED_INDEPENDENT_REVIEW',
            'red_team_review': 'PENDING',
            'clint_security_authorization': False,
            'jo_ethics_authorization': False,
            'existing_frozen_engine_files_changed': False,
            'auto_activate_old_frozen_schema': False,
            'shadow_forecast_eligible': False,
            'historical_replay_backfill': 'PROHIBITED',
            'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
        return self.repo.append('genesis', 'feature_protocol', key, record, frozen_at)

    def observe_future(self, payload: dict) -> dict:
        """Preserve a measured future public proxy in GENESIS, not model input.

        Observations are NOT automatically exposed by PublicReader or legacy
        predictors. A later separately reviewed shadow-model integration is needed.
        """
        version = self._existing(payload['version_id'])
        event_id = identifier(payload['event_id'])
        event_doc = self.repo.get('public', 'event:' + event_id)
        if event_doc is None:
            raise FamilyError('Unknown planned event for future proxy observation.')
        event = Event.load(event_doc)
        self.policy.event_allowed(event, 'prospective')
        allowed = version['prospective_cohort']
        if event.league.upper() != allowed['league'] or event.season not in allowed['seasons']:
            raise FamilyError('Observation game lies outside the declared future study cohort.')
        cutoff = event.cutoff(self.policy)
        captured_now = now()
        if (moment(cutoff) < moment(version['first_eligible_pregame_cutoff'])
                or moment(captured_now) >= moment(cutoff)):
            raise FamilyError('Observation cannot be recorded at or after game cutoff.')
        if moment(event.starts_at) <= moment(version['frozen_at']):
            raise FamilyError('Candidate protocol did not exist before this game.')
        feature_name = identifier(payload['feature'])
        proxy = next((p for p in version['proxies']
                      if p['feature_spec']['name'] == feature_name), None)
        if proxy is None:
            raise FamilyError('Observed feature is not defined in this frozen candidate version.')
        source_id = identifier(payload['source_id'])
        source = self.repo.get('public', 'source:' + source_id)
        if source is None:
            raise FamilyError('Candidate observation requires already-captured original source.')
        bound_to_declared_identity = False
        source_domain = (urlparse(str(source.get('url', ''))).hostname or '').lower()
        for claim in proxy['candidate_source_identities']:
            publisher = self.repo.get('public', 'publisher-identity:' + claim['id'])
            if publisher is None:
                continue
            declared_domain = publisher['claimed_domain']
            if (str(source.get('publisher', '')).lower() == publisher['publisher_name'].lower()
                    and (source_domain == declared_domain
                         or source_domain.endswith('.' + declared_domain))):
                bound_to_declared_identity = True
                break
        if not bound_to_declared_identity:
            raise FamilyError('Candidate source does not match an explicitly frozen publisher/domain CLAIM.')
        source_file = self.repo.root / 'raw' / source['local_sha256']
        if source_file.is_symlink() or not source_file.is_file():
            raise FamilyError('Original source object is unavailable or a symbolic link.')
        if hashlib.sha256(source_file.read_bytes()).hexdigest() != source['local_sha256']:
            raise FamilyError('Original source bytes changed.')
        published = stamp(payload['published_at'])
        available = stamp(payload['available_at'])
        if (moment(published) > moment(available)
                or moment(source['public_available_at']) > moment(available)
                or moment(available) > moment(captured_now)
                or moment(source['captured_at']) > moment(cutoff)):
            raise FamilyError('Proxy timing does not establish pre-cutoff local capture.')
        if not isinstance(payload.get('locator'), str) or not payload['locator'].strip():
            raise FamilyError('Future proxy must identify its source location.')
        spec = FeatureSpec(**proxy['feature_spec'])
        value = spec.accept(payload['value'])
        record = {
            'version_id': version['version_id'], 'protocol_hash': version['manifest_sha256'],
            'event_id': event_id, 'feature': feature_name, 'value': value,
            'source_id': source_id, 'source_sha256': source['local_sha256'],
            'published_at': published, 'available_at': available,
            'locally_recorded_at': captured_now,
            'source_capture_at': source['captured_at'],
            'locator': payload['locator'].strip(),
            'population': proxy['measurement_population'],
            'method': proxy['measurement_method'],
            'source_and_time_trust': 'LOCAL_CAPTURE_WITH_UNVERIFIED_PUBLISHER_CLAIMS',
            'publisher_domain_binding': 'LABEL_AND_URL_MATCH_OPERATOR_DECLARATION_ONLY',
            'locator_content_verified': False,
            'data_compartment': 'GENESIS_FUTURE_CANDIDATE_ONLY',
            'active_baseline_feature': False, 'authorized_model_use': False,
            'outcome_fields': 'NONE', 'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
        record_id = 'future-proxy:' + digest(record)
        prior = self.repo.get('genesis', record_id)
        if prior is not None:
            return prior
        record['id'] = record_id
        return self.repo.append('genesis', 'future_proxy_observation', record_id,
                                record, captured_now, event_id)

    def brief(self, version_id: str) -> dict:
        version = self._existing(version_id)
        observations = [row for row in self.repo.rows('genesis', 'future_proxy_observation')
                        if row['version_id'] == version['version_id']]
        return {
            'protocol': version,
            'future_observation_count': len(observations),
            'future_observations': observations,
            'candidate_additional_schema': [x['feature_spec'] for x in version['proxies']],
            'review_required': [
                'Independent LENS design/source trust review (not performed by this code).',
                'Freeze a separate engine and protected prospective game roster.',
                'Collect real pregame sources with independent custody where available.',
                'Challenge with matched failure AND nonfailure cases and predeclared metric.',
                'Require independent JO and CLINT release authorization if contemplated.',
            ],
            'baseline_and_historical_seals_unchanged': True,
            'shadow_model_running': False,
            'auto_activate_or_backfill': False,
            'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }

    def queue(self) -> dict:
        return {'versions': self.repo.rows('genesis', 'feature_protocol'),
                'status': 'ALL_PENDING_MODEL_ACTIVATION_REVIEW',
                'original_engine_changes': 'NONE', 'fortress': 'HOLD'}
