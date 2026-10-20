"""Original-file schedule import with explicit separation of integrity and origin.

A supplied URL, publisher name, capture date or digest is a claim. A matching
digest proves byte agreement only; it never proves official publisher identity.
"""
from __future__ import annotations

from datetime import date
import hashlib
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from .domain import FamilyError, digest, moment, now, stamp
from .pick_research import PickResearch
from .schedule_collection import ScheduleCollector, parse_schedule


class CapturedScheduleImport:
    def __init__(self, repo):
        self.repo = repo
        self.desk = PickResearch(repo)
        self.collector = ScheduleCollector(repo)

    def ingest(self, manifest: dict, path: str, candidate_ids: list[str]) -> dict:
        if (not isinstance(candidate_ids, list) or not 1 <= len(candidate_ids) <= 20
                or not all(isinstance(c, str) for c in candidate_ids)):
            raise FamilyError('Import requires 1–20 explicitly named candidates.')
        candidates = [self.desk._candidate(c) for c in dict.fromkeys(candidate_ids)]
        for key in ('schedule_day', 'claimed_publisher', 'claimed_url', 'capture_note', 'rights_note'):
            if not isinstance(manifest.get(key), str) or not manifest[key].strip():
                raise FamilyError(f'Captured-file manifest requires {key}.')
        day = date.fromisoformat(manifest['schedule_day']).isoformat()
        expected = manifest.get('expected_sha256')
        if expected is not None and (not isinstance(expected, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', expected)):
            raise FamilyError('Expected digest must be a complete SHA-256 hex string.')
        claimed_capture = manifest.get('claimed_captured_at')
        if claimed_capture is not None:
            claimed_capture = stamp(claimed_capture)
            if moment(claimed_capture) > moment(now()):
                raise FamilyError('Claimed capture time is in the future.')
        p = Path(path).expanduser()
        if p.is_symlink() or not p.is_file():
            raise FamilyError('Input must be an existing regular file, not a symbolic link.')
        # Bounded read also protects against a file growing after stat().
        with p.open('rb') as f:
            raw = f.read(2_000_001)
        if not raw or len(raw) > 2_000_000:
            raise FamilyError('Captured file must contain 1–2,000,000 bytes.')
        imported_at = now()
        sha = self.repo.put_raw(raw)
        # Whitelist metadata. Caller-provided verified/status flags cannot enter trust.
        claims = {k: manifest[k] for k in ('claimed_publisher', 'claimed_url', 'capture_note', 'rights_note')}
        claims.update(schedule_day=day, claimed_captured_at=claimed_capture,
                      expected_sha256=expected.lower() if expected else None)
        source_id = 'captured-nhl:' + digest({'claims': claims, 'sha256': sha})
        source_key = 'source:' + source_id
        source = self.repo.get('genesis', source_key)
        if source is None:
            source = dict(claims, id=source_id, local_sha256=sha, byte_count=len(raw),
                imported_at=imported_at, captured_at=imported_at,
                public_available_at=imported_at, original_name=p.name,
                acquisition_method='OPERATOR_SUPPLIED_FILE',
                trust='OPERATOR_SUPPLIED_ORIGIN_UNVERIFIED',
                publisher_identity_verified=False, claimed_capture_time_verified=False,
                byte_integrity_status=('MATCHES_SUPPLIED_DIGEST' if expected and expected.lower() == sha
                                       else 'SUPPLIED_DIGEST_MISMATCH' if expected else 'LOCAL_HASH_ONLY'))
            self.repo.append('genesis', 'acquired_source', source_key, source, imported_at)
        capture = {'source_id': source_id, 'captured_at': source['imported_at'],
                   'origin_status': 'OPERATOR_SUPPLIED_ORIGIN_UNVERIFIED'}
        official_url_claim = 'https://api-web.nhle.com/v1/schedule/' + day
        if expected and expected.lower() != sha:
            capture['error'] = 'SUPPLIED_DIGEST_MISMATCH_ORIGINAL_RETAINED'
        elif claims['claimed_url'] != official_url_claim or claims['claimed_publisher'].upper().strip() != 'NHL':
            capture['error'] = 'UNSUPPORTED_SOURCE_CLAIM_ORIGINAL_RETAINED'
        else:
            try:
                capture['games'] = parse_schedule(raw, day)
            except (FamilyError, ValueError, TypeError) as exc:
                capture['error'] = type(exc).__name__ + ': ' + str(exc)
        results = []
        for candidate in candidates:
            candidate_day = moment(candidate['starts_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()
            if candidate['league'] != 'NHL' or candidate_day != day:
                result = self.collector._attempt(candidate, imported_at, {'status': 'INVESTIGATION_OPEN',
                    'reason': 'CANDIDATE_LEAGUE_OR_DAY_NOT_COVERED', 'source_id': source_id,
                    'next_step': 'Find an appropriate source and day; candidate retained.'})
            elif not all(candidate.get(k) for k in ('official_event_id', 'home', 'away')):
                result = self.collector._attempt(candidate, imported_at, {'status': 'INVESTIGATION_OPEN',
                    'reason': 'MISSING_OFFICIAL_EVENT_ID_OR_MATCHUP', 'source_id': source_id,
                    'next_step': 'Resolve official identity without modifying the original candidate.'})
            else:
                result = self.collector.apply_capture(candidate, imported_at, day, capture)
            results.append(result)
        return {'source': source, 'results': results, 'candidate_retained': True,
                'publisher_identity_verified': False, 'forecast_inputs_changed': False,
                'fortress': 'HOLD', 'vault': 'NO_PROMOTION'}
