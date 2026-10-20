"""Local authorized file intake; no network, film downloading, or invented source identity."""
from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
import csv
import gzip
import hashlib
import json
from .domain import Event, FamilyError, Policy, identifier, now, stamp, moment, digest, finite
from .storage import Repository

class Intake:
    def __init__(self, repo: Repository, policy: Policy):
        self.repo, self.policy = repo, policy

    def source(self, metadata: dict, path: str | Path) -> dict:
        p = Path(path)
        if p.is_symlink(): raise FamilyError('Raw source must not be a symbolic link.')
        raw = p.read_bytes()
        if len(raw) > self.policy.maximum_source_bytes:
            raise FamilyError('Source exceeds configured intake limit.')
        required = ['id', 'publisher', 'url', 'license', 'public_available_at', 'provenance_note']
        if any(not metadata.get(k) for k in required): raise FamilyError('Source metadata incomplete.')
        identifier(metadata['id'])
        sha = hashlib.sha256(raw).hexdigest()
        expected = metadata.get('publisher_sha256')
        if expected and expected.lower() != sha: raise FamilyError('Supplied publisher hash differs from bytes.')
        # A supplied publisher hash is not falsely labeled independently authenticated.
        row = dict(metadata, local_sha256=sha, byte_count=len(raw), captured_at=now(),
                   public_available_at=stamp(metadata['public_available_at']),
                   trust='LOCAL_CAPTURE_WITH_SUPPLIED_PROVENANCE', original_name=p.name)
        self.repo.put_raw(raw)
        return self.repo.append('public', 'source', 'source:' + row['id'], row, row['captured_at'])

    def event(self, value: dict) -> dict:
        event = Event.load(value)
        self.policy.event_allowed(event, 'exploratory')
        if not self.repo.get('public', 'source:' + identifier(event.schedule_source_id)):
            raise FamilyError('Schedule source must be captured first.')
        row = asdict(event)
        row['starts_at'] = stamp(event.starts_at)
        row['schedule_known_at'] = stamp(event.schedule_known_at)
        return self.repo.append('public', 'event', 'event:' + event.id, row,
                                row['schedule_known_at'], event.id)

    def fact(self, value: dict) -> dict:
        event = self.repo.get('public', 'event:' + identifier(value['event_id']))
        if event is None: raise FamilyError('Unknown event.')
        self.policy.event_allowed(Event.load(event), 'exploratory')
        source = self.repo.get('public', 'source:' + identifier(value['source_id']))
        if source is None: raise FamilyError('Unknown fact source.')
        if not value.get('feature') or not value.get('locator'):
            raise FamilyError('A feature name and source locator are required.')
        row = dict(value, recorded_at=now(), available_at=stamp(value['available_at']),
                   source_hash=source['local_sha256'])
        if moment(row['available_at']) < moment(source['public_available_at']):
            raise FamilyError('Fact cannot precede its claimed public source.')
        if value.get('origin', 'published_stat') == 'retrospective_film_annotation':
            # Reading old film today does not prove the annotation existed historically.
            row['available_at'] = max(row['available_at'], row['recorded_at'])
        key = 'fact:' + digest(row)
        return self.repo.append('public', 'fact', key, row, row['available_at'], row['event_id'])

    def outcome(self, value: dict) -> dict:
        event = self.repo.get('public', 'event:' + identifier(value['event_id']))
        if event is None: raise FamilyError('Unknown result event.')
        self.policy.event_allowed(Event.load(event), 'exploratory')
        if value.get('status') != 'FINAL': raise FamilyError('Only FINAL results enter the outcome compartment.')
        if moment(value['available_at']) <= moment(event['starts_at']):
            raise FamilyError('Outcome availability must follow the event start.')
        if moment(value['available_at']) > moment(now()): raise FamilyError('Future result not admissible.')
        source_ids = value.get('source_ids', [])
        if not source_ids: raise FamilyError('Outcome source references required.')
        sources = [self.repo.get('public', 'source:' + identifier(s)) for s in source_ids]
        if any(s is None for s in sources): raise FamilyError('Missing outcome source.')
        for name in ('home_score', 'away_score'):
            x = finite(value[name], name)
            if x < 0 or x != int(x): raise FamilyError('Scores must be nonnegative integers.')
        row = dict(value, available_at=stamp(value['available_at']), recorded_at=now(),
                   source_hashes=[s['local_sha256'] for s in sources],
                   source_trust='SUPPLIED_PROVENANCE_NOT_INDEPENDENTLY_ATTESTED')
        return self.repo.append('outcomes', 'outcome', 'outcome:' + digest(row), row,
                                row['available_at'], row['event_id'])

    def import_jsonl(self, kind: str, path: str | Path) -> dict:
        funcs = {'events': self.event, 'facts': self.fact, 'outcomes': self.outcome}
        if kind not in funcs: raise FamilyError('Unsupported import kind.')
        accepted, rejected = 0, []
        opener = gzip.open if str(path).endswith('.gz') else open
        with opener(path, 'rt', encoding='utf-8-sig') as f:
            for number, line in enumerate(f, 1):
                if not line.strip(): continue
                try:
                    funcs[kind](json.loads(line)); accepted += 1
                except (FamilyError, ValueError, KeyError, TypeError) as e:
                    rejected.append({'line': number, 'reason': str(e)})
        result = {'accepted': accepted, 'rejected': rejected, 'kind': kind}
        self.repo.log('IMPORT', result)
        return result
