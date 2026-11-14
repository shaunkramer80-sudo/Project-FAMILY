"""B7: normalized public-pregame feed intake, with two clocks and explicit trust limits.

This module processes previously registered *original source bytes*. It never downloads,
retroactively certifies publication, reads scores, or infers a team's outcome. The
registered source timestamp is a publisher claim; local capture is a local-clock event.
Batch markers prevent an interrupted multi-row import from feeding a snapshot.

Written for code-only delivery. Not executed, tested, or validated.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
from dataclasses import asdict
from typing import Any, Iterator

from .domain import Event, FamilyError, FeatureSpec, Policy, digest, identifier, moment, now, stamp
from .snapshot import FORBIDDEN
from .storage import Repository, PublicReader

REQUIRED_COLUMNS = ('event_id', 'feature', 'value', 'published_at', 'available_at', 'locator')
ALLOWED_ORIGINS = frozenset({
    'published_stat', 'public_pregame_report', 'public_market_quote',
    'public_weather', 'public_schedule', 'later_public_proxy',
})
OUTCOME_KEYS = FORBIDDEN | {
    'home_score', 'away_score', 'final_margin', 'score_after', 'result_known_at',
    'postgame_film', 'observed_postgame', 'game_winner',
}


def timing_class(source: dict, fact: dict, cutoff: str, batch: dict | None = None) -> dict:
    """Separate information date from evidence custody, without certifying either.

    LOCAL_PRE_CUTOFF = source + fact + *complete batch* recorded before cutoff,
    according to the machine's clock. It is not a cryptographically trusted time.
    RETROSPECTIVE_CLAIM = a publication claim that may be true but was acquired later.
    """
    deadline = moment(cutoff)
    claimed = moment(fact['available_at'])
    published = moment(fact.get('published_at', fact['available_at']))
    source_claim = moment(source['public_available_at'])
    local_capture = moment(source['captured_at'])
    local_record = moment(fact['recorded_at'])
    commit_at = moment(batch['committed_at']) if batch is not None else local_record
    if published > claimed or source_claim > claimed:
        category = 'INCONSISTENT_PROVENANCE'
    elif claimed > deadline or published > deadline or source_claim > deadline:
        category = 'NOT_AVAILABLE_AT_CUTOFF'
    elif local_capture <= deadline and local_record <= deadline and commit_at <= deadline:
        category = 'LOCAL_PRE_CUTOFF_CAPTURE_UNTRUSTED_CLOCK'
    else:
        category = 'RETROSPECTIVE_PUBLISHER_TIMESTAMP_CLAIM'
    return {
        'historical_eligibility': category,
        'original_source_sha256': source['local_sha256'],
        'claimed_first_public_at': fact['available_at'],
        'local_original_capture_at': source['captured_at'],
        'local_fact_recorded_at': fact['recorded_at'],
        'local_batch_committed_at': batch['committed_at'] if batch else None,
        'source_authority': 'PUBLISHER_IDENTITY_NOT_INDEPENDENTLY_AUTHENTICATED',
        'timestamp_authority': 'SELF_REPORTED_PUBLIC_DATE_AND_LOCAL_CLOCK',
        'release_authority': 'NONE',
    }


class PregameFeedIntake:
    """Accept an already-captured, authorized publisher feed with a stable format.

    Example manifest fields:
       id, source_id, format: jsonl|csv, compression: none|gzip,
       max_rows, max_decompressed_bytes, field_map (canonical key -> source column).
    The original captured blob under raw/<sha> is the ONLY imported data file.
    """

    def __init__(self, repo: Repository, policy: Policy, specs: list[FeatureSpec]):
        self.repo, self.policy = repo, policy
        self.features = {s.name: s for s in specs}

    def _original_text(self, source: dict, manifest: dict) -> str:
        sha = source['local_sha256']
        path = self.repo.root / 'raw' / sha
        if path.is_symlink() or not path.is_file():
            raise FamilyError('Original source object missing or is a symlink.')
        raw = path.read_bytes()
        if len(raw) > self.policy.maximum_source_bytes:
            raise FamilyError('Raw feed exceeds authorized source size.')
        if hashlib.sha256(raw).hexdigest() != sha:
            raise FamilyError('Original source differs from registered capture.')
        compression = manifest.get('compression', 'none')
        if compression not in ('none', 'gzip'):
            raise FamilyError('Feed compression must be explicitly none or gzip.')
        limit = manifest.get('max_decompressed_bytes', 50_000_000)
        if type(limit) is not int or not 0 < limit <= 250_000_000:
            raise FamilyError('Invalid bounded decompression limit.')
        if compression == 'gzip':
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                payload = stream.read(limit + 1)
        else:
            payload = raw
        if len(payload) > limit:
            raise FamilyError('Decompressed feed exceeds manifest budget.')
        return payload.decode('utf-8-sig', errors='strict')

    def _records(self, text: str, manifest: dict) -> Iterator[tuple[int, dict]]:
        fmt = manifest.get('format')
        if fmt == 'jsonl':
            for number, line in enumerate(text.splitlines(), 1):
                if line.strip():
                    record = json.loads(line)
                    if not isinstance(record, dict):
                        raise FamilyError('JSONL feed must contain objects.')
                    yield number, record
        elif fmt == 'csv':
            for number, record in enumerate(csv.DictReader(io.StringIO(text)), 2):
                yield number, record
        else:
            raise FamilyError('Feed format must be csv or jsonl.')

    def _normalize(self, row: dict, line: int, manifest: dict, source: dict,
                   imported_at: str) -> tuple[str, dict, str]:
        if any(k in row for k in OUTCOME_KEYS):
            raise FamilyError(f'Row {line}: outcome and postgame columns are forbidden in pregame feeds.')
        fields = manifest.get('field_map', {})
        if not isinstance(fields, dict):
            raise FamilyError('field_map must be a dictionary.')

        def get(name: str, default: Any = None) -> Any:
            column = fields.get(name, name)
            return row.get(column, default)

        for name in REQUIRED_COLUMNS:
            if get(name) in (None, ''):
                raise FamilyError(f'Row {line}: missing {name}.')
        event_id = identifier(str(get('event_id')))
        feature = str(get('feature'))
        if feature in OUTCOME_KEYS or feature not in self.features:
            raise FamilyError(f'Row {line}: unregistered or postgame feature: {feature}.')
        event_dict = self.repo.get('public', 'event:' + event_id)
        if event_dict is None:
            raise FamilyError(f'Row {line}: unknown registered event.')
        event = Event.load(event_dict)
        self.policy.event_allowed(event, 'exploratory')
        published = stamp(str(get('published_at')))
        available = stamp(str(get('available_at')))
        if moment(published) > moment(available):
            raise FamilyError(f'Row {line}: availability cannot precede publication.')
        if moment(source['public_available_at']) > moment(available):
            raise FamilyError(f'Row {line}: fact precedes its registered source availability.')
        if moment(published) > moment(imported_at) or moment(available) > moment(imported_at):
            raise FamilyError(f'Row {line}: a not-yet-available public fact cannot be imported.')
        origin = str(get('origin', 'published_stat'))
        if origin not in ALLOWED_ORIGINS:
            raise FamilyError(f'Row {line}: source origin is not an admissible public-pregame origin.')
        if origin == 'later_public_proxy':
            raise FamilyError('Film-discovered proxies belong in a separately versioned future GENESIS observation, not the existing baseline feed. Use feature-protocol-freeze and proxy-observe.')
        value = get('value')
        spec = self.features[feature]
        if manifest.get('format') == 'csv' and isinstance(value, str):
            if spec.kind == 'numeric':
                try:
                    value = float(value)
                except ValueError as exc:
                    raise FamilyError(f'Row {line}: invalid numeric field.') from exc
            elif spec.kind == 'boolean':
                if value.lower() not in ('true', 'false'):
                    raise FamilyError(f'Row {line}: boolean must be literally true or false.')
                value = value.lower() == 'true'
        value = spec.accept(value)
        locator = str(get('locator'))
        if len(locator) > 1024:
            raise FamilyError('Unbounded source locator.')
        request_id = get('feature_request_id')
        payload = {
            'event_id': event_id, 'feature': feature, 'value': value,
            'available_at': available, 'published_at': published,
            'source_id': source['id'], 'source_hash': source['local_sha256'],
            'locator': locator, 'scope': str(get('scope', 'UNSPECIFIED')),
            'units': str(get('units', 'UNSPECIFIED')),
            'origin': origin, 'recorded_at': imported_at,
            'feed_id': manifest['id'], 'feed_line': line,
            'source_authority': 'PUBLISHER_CLAIM_NOT_AUTHENTICATED',
            'source_publication_date_authority': 'SELF_REPORTED',
            'feature_request_id': str(request_id) if request_id else None,
            'cutoff_category_at_intake': None,
        }
        cutoff = event.cutoff(self.policy)
        category = timing_class(source, payload, cutoff)['historical_eligibility']
        payload['cutoff_category_at_intake'] = category
        return event_id, payload, cutoff

    def ingest(self, manifest: dict) -> dict:
        feed_id = identifier(manifest['id'])
        source_id = identifier(manifest['source_id'])
        source = self.repo.get('public', 'source:' + source_id)
        if source is None:
            raise FamilyError('Register and capture source original bytes before feed parsing.')
        text = self._original_text(source, manifest)
        limit = manifest.get('max_rows', 100_000)
        if type(limit) is not int or not 0 < limit <= 1_000_000:
            raise FamilyError('A positive bounded max_rows is required.')
        imported_at = now()
        normalized = []
        unique = set()
        # Preflight all rows BEFORE creating the commit record; no per-line skip.
        for line, row in self._records(text, manifest):
            if len(normalized) >= limit:
                raise FamilyError('Feed row count exceeds manifest limit.')
            event_id, fact, cutoff = self._normalize(row, line, manifest, source, imported_at)
            fingerprint = (event_id, fact['feature'], fact['available_at'], fact['locator'])
            if fingerprint in unique:
                raise FamilyError('Duplicate fact identity within one feed; resolve at source.')
            unique.add(fingerprint)
            normalized.append((event_id, fact, cutoff))
        if not normalized:
            raise FamilyError('An empty feed cannot be admitted.')
        plan = {
            'feed_id': feed_id, 'source_id': source_id, 'source_sha256': source['local_sha256'],
            'format': manifest['format'], 'compression': manifest.get('compression', 'none'),
            'field_map': manifest.get('field_map', {}),
            'record_hashes': [digest({k: v for k, v in row.items()
                                       if k not in ('recorded_at', 'cutoff_category_at_intake')})
                              for _, row, _ in normalized],
        }
        batch_id = 'feed-batch:' + digest(plan)
        committed = self.repo.get('public', batch_id)
        if committed is not None:
            return committed
        # Import facts with a durable batch pointer. Incomplete batches are excluded by LENS.
        keys = []
        for event_id, row, cutoff in normalized:
            row['feed_batch_id'] = batch_id
            row['feed_batch_mode'] = 'COMMIT_MARKER_REQUIRED'
            key = 'feed-fact:' + digest({'batch': batch_id, 'line': row['feed_line']})
            row['feed_fact_id'] = key
            previous = self.repo.get('public', key)
            if previous is not None:
                def stable(item):
                    return {k: v for k, v in item.items()
                            if k not in ('recorded_at', 'cutoff_category_at_intake')}
                if stable(previous) != stable(row):
                    raise FamilyError('Interrupted feed retry conflicts with original immutable fact.')
            else:
                self.repo.append('public', 'fact', key, row, row['available_at'], event_id)
            keys.append(key)
        receipt = {
            'id': batch_id, 'feed_id': feed_id, 'source_id': source_id,
            'source_sha256': source['local_sha256'], 'fact_keys': keys,
            'record_hashes': plan['record_hashes'],
            'committed_at': now(), 'publisher_identity_verified': False,
            'historical_publication_time_verified': False,
            'custody': 'LOCAL_ONLY; USE TIME CATEGORY PER EVENT',
            'status': 'IMPORTED_NOT_INDEPENDENTLY_AUTHENTICATED',
            'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
        return self.repo.append('public', 'feed_batch', batch_id, receipt,
                                receipt['committed_at'])

    def evidence(self, event_id: str) -> dict:
        event = Event.load(PublicReader(self.repo).event(event_id))
        self.policy.event_allowed(event, 'exploratory')
        cutoff = event.cutoff(self.policy)
        rows = []
        from .source_attestations import SourceAttestations
        sources = SourceAttestations(self.repo, self.policy)
        dossiers = {}
        for fact in self.repo.rows('public', 'fact', event_id):
            source = self.repo.get('public', 'source:' + fact['source_id'])
            if source is None:
                continue
            batch_id = fact.get('feed_batch_id')
            batch = self.repo.get('public', batch_id) if batch_id else None
            if batch_id and batch is None:
                rows.append({'feature': fact['feature'], 'eligibility': 'INCOMPLETE_FEED_BATCH',
                             'source_id': fact['source_id'], 'locator': fact['locator']})
                continue
            reading = timing_class(source, fact, cutoff, batch)
            if source['id'] not in dossiers:
                dossiers[source['id']] = sources.source_dossier(source['id'], event_id)
            attestation = dossiers[source['id']]
            reading['external_witnesses'] = [
                {'id': w['id'], 'method': w['method'], 'time': w['claimed_or_authenticated_token_time'],
                 'before_game_cutoff': w.get('witness_pre_cutoff', False),
                 'scope': w.get('witness_scope', 'UNKNOWN'),
                 'publication_authenticated': False} for w in attestation['witnesses']
            ]
            reading['public_available_at_independently_proven'] = False
            rows.append({'feature': fact['feature'], 'source_id': fact['source_id'],
                         'locator': fact['locator'], **reading})
        return {'event_id': event_id, 'cutoff': cutoff, 'facts': rows,
                'warning': 'Local clock and publisher claims are not independent publication proof.',
                'fortress': 'HOLD'}
