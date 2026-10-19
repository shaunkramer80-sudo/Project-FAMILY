"""B6 source-bound, outcome-only play-by-play adapters.

Import LOCAL copies of authorized play logs. A file captured in 2026 may describe
2022 plays, but the code never claims that its rows were captured in 2022 or that
postgame observations were knowable at the original forecast cutoff.

No network fetch, scraper, athlete identification inference or pregame backfill.
Existing BASELINE/GENESIS/EDGE/ORACLE model source is never imported or modified.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator
import csv
import gzip
import hashlib
import json
import math

from .domain import Event, FamilyError, Policy, digest, identifier, now
from .storage import Repository

ABSENT = frozenset({'', 'NA', 'N/A', 'null', 'None', 'nan', 'NaN'})
BOOLEAN_COLUMNS = {
    'qb_dropback': 'dropback', 'sack': 'sack', 'interception': 'interception',
    'fumble_lost': 'fumble_lost', 'touchdown': 'touchdown',
    'first_down': 'first_down', 'success': 'success', 'penalty': 'penalty',
    'qb_hit': 'qb_hit', 'complete_pass': 'complete_pass',
}
FLOAT_COLUMNS = {
    'yards_gained': 'yards_gained', 'epa': 'epa',
    'yardline_100': 'yardline_100', 'ydstogo': 'ydstogo',
    'score_differential': 'score_differential',
}
INT_COLUMNS = {
    'qtr': 'period', 'down': 'down', 'drive': 'drive',
    'total_home_score': 'home_score_after',
    'total_away_score': 'away_score_after',
}


def optional_number(value: Any, name: str, integer: bool = False):
    if value is None or (isinstance(value, str) and value.strip() in ABSENT):
        return None
    if isinstance(value, bool):
        raise FamilyError(f'{name}: boolean is not a numeric observation.')
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise FamilyError(f'{name}: malformed numeric observation.') from exc
    if not math.isfinite(result):
        return None
    if integer:
        if not result.is_integer():
            raise FamilyError(f'{name}: fractional integer field.')
        return int(result)
    return result


def optional_flag(value: Any, name: str):
    if value is None or (isinstance(value, str) and value.strip() in ABSENT):
        return None
    if type(value) is bool:
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str) and value.strip().lower() in {'true', 'false', '0', '1', 'yes', 'no'}:
        return value.strip().lower() in {'true', '1', 'yes'}
    raise FamilyError(f'{name}: unrecognized true/false source value.')


def sha256_file(path: Path) -> str:
    hashed = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            hashed.update(block)
    return hashed.hexdigest()


def rows_from_file(path: Path, adapter: str) -> Iterator[tuple[int, dict]]:
    if adapter == 'nflverse_csv':
        csv.field_size_limit(2_000_000)
        opener = gzip.open if path.name.endswith('.gz') else open
        with opener(path, 'rt', encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames is None or not {'game_id', 'play_id', 'posteam', 'defteam'}.issubset(reader.fieldnames):
                raise FamilyError('nflverse CSV lacks essential game/play/offense/defense fields.')
            for line, row in enumerate(reader, 2):
                yield line, row
    elif adapter == 'normalized_jsonl':
        opener = gzip.open if path.name.endswith('.gz') else open
        with opener(path, 'rt', encoding='utf-8-sig') as stream:
            for line, raw in enumerate(stream, 1):
                if raw.strip():
                    obj = json.loads(raw)
                    if not isinstance(obj, dict):
                        raise FamilyError('Every normalized play must be a JSON object.')
                    yield line, obj
    else:
        raise FamilyError('Only nflverse_csv and normalized_jsonl are supported.')


@dataclass(frozen=True)
class PBPManifest:
    adapter: str
    source_id: str
    original_path: str
    game_to_event: dict[str, str]
    team_aliases: dict[str, str]
    max_rows: int = 2_000_000
    max_decompressed_bytes: int = 750_000_000
    note: str = ''

    @classmethod
    def from_dict(cls, value: dict) -> 'PBPManifest':
        obj = cls(**value)
        identifier(obj.source_id)
        if obj.adapter not in ('nflverse_csv', 'normalized_jsonl'):
            raise FamilyError('Unsupported declared play adapter.')
        if not obj.game_to_event or not isinstance(obj.game_to_event, dict):
            raise FamilyError('Explicit game-to-event crosswalk required.')
        if len(set(obj.game_to_event.values())) != len(obj.game_to_event):
            raise FamilyError('Each canonical event must map to exactly one provider game.')
        for game, event in obj.game_to_event.items():
            identifier(game); identifier(event)
        if obj.max_rows <= 0 or obj.max_decompressed_bytes <= 0:
            raise FamilyError('Positive streaming resource limits required.')
        return obj


class HistoricalPlayIntake:
    """Write source-bound plays into outcomes, never the public feature database."""
    def __init__(self, repo: Repository, policy: Policy):
        self.repo = repo
        self.policy = policy

    def _normalize_nflverse(self, record: dict, event: dict, manifest: PBPManifest, line: int) -> dict:
        raw_offense = (record.get('posteam') or '').strip()
        raw_defense = (record.get('defteam') or '').strip()
        if not raw_offense or not raw_defense:
            # Kickoffs/administrative plays often have no possession. Preserve that absence.
            offense = defense = None
        else:
            if raw_offense not in manifest.team_aliases or raw_defense not in manifest.team_aliases:
                raise FamilyError(f'Row {line}: missing explicit team alias: {raw_offense}/{raw_defense}.')
            offense, defense = manifest.team_aliases[raw_offense], manifest.team_aliases[raw_defense]
            if {offense, defense} != {event['home'], event['away']}:
                raise FamilyError(f'Row {line}: team alias is inconsistent with registered event.')
        play_id = str(record.get('play_id') or '').strip()
        if not play_id: raise FamilyError(f'Row {line}: no play identifier.')
        row = {
            'event_id': event['id'], 'play_id': play_id, 'offense': offense, 'defense': defense,
            'play_type': record.get('play_type') or None,
            'clock': record.get('game_seconds_remaining') or None,
            'clock_source': 'game_seconds_remaining',
            'locator': f'csv-line:{line}',
            'score_timing': 'SOURCE_TOTAL_SCORE_INTERPRETATION_NOT_EXTERNALLY_VERIFIED',
            'pbp_adapter': 'nflverse_csv',
        }
        for old, new in BOOLEAN_COLUMNS.items():
            row[new] = optional_flag(record.get(old), old)
        for old, new in FLOAT_COLUMNS.items():
            row[new] = optional_number(record.get(old), old)
        for old, new in INT_COLUMNS.items():
            row[new] = optional_number(record.get(old), old, integer=True)
        if row['interception'] is True or row['fumble_lost'] is True:
            row['turnover'] = True
        elif row['interception'] is False and row['fumble_lost'] is False:
            row['turnover'] = False
        else:
            row['turnover'] = None  # Incomplete charting is not evidence of zero turnovers.
        row['season'] = optional_number(record.get('season'), 'season', integer=True)
        return row

    def _normalize_jsonl(self, record: dict, event: dict, line: int) -> dict:
        if record.get('event_id') != event['id']:
            raise FamilyError(f'Row {line}: event mismatches crosswalk.')
        play_id = str(record.get('play_id') or '').strip()
        if not play_id: raise FamilyError(f'Row {line}: missing play_id.')
        offense = record.get('offense')
        defense = record.get('defense')
        if offense is not None and offense not in (event['home'], event['away']):
            raise FamilyError('Normalized offense is not a team in this event.')
        if defense is not None and defense not in (event['home'], event['away']):
            raise FamilyError('Normalized defense is not a team in this event.')
        out = {
            'event_id': event['id'], 'play_id': play_id, 'offense': offense, 'defense': defense,
            'locator': record.get('locator') or f'jsonl-line:{line}',
            'play_type': record.get('play_type'), 'clock': record.get('clock'),
            'clock_source': record.get('clock_source', 'UNSPECIFIED'),
            'score_timing': record.get('score_timing', 'UNSPECIFIED'),
            'pbp_adapter': 'normalized_jsonl',
        }
        for field in ('period', 'down', 'drive', 'home_score_after', 'away_score_after', 'season'):
            out[field] = optional_number(record.get(field), field, integer=True)
        for field in ('yards_gained', 'epa', 'yardline_100', 'ydstogo'):
            out[field] = optional_number(record.get(field), field)
        for field in ('dropback', 'sack', 'interception', 'fumble_lost', 'turnover',
                      'touchdown', 'first_down', 'success', 'penalty', 'qb_hit'):
            out[field] = optional_flag(record.get(field), field)
        return out

    def ingest(self, manifest_value: dict) -> dict:
        manifest = PBPManifest.from_dict(manifest_value)
        source = self.repo.get('public', 'source:' + manifest.source_id)
        if not source:
            raise FamilyError('Capture the ORIGINAL authorized source bytes first; source id absent.')
        source_path = Path(manifest.original_path).expanduser()
        if source_path.is_symlink():
            raise FamilyError('Original file cannot be a symbolic link.')
        file = source_path.resolve()
        if not file.is_file():
            raise FamilyError('Provide a regular local original; no symbolic links.')
        if file.stat().st_size > self.policy.maximum_source_bytes:
            raise FamilyError('Original file exceeds existing source intake limit.')
        if sha256_file(file) != source['local_sha256']:
            raise FamilyError('Original source bytes do not match captured source receipt.')
        events = {}
        for provider_id, event_id in manifest.game_to_event.items():
            value = self.repo.get('public', 'event:' + event_id)
            if value is None: raise FamilyError(f'Unregistered crosswalk event: {event_id}')
            event = Event.load(value)
            self.policy.event_allowed(event, 'exploratory')
            if manifest.adapter == 'nflverse_csv' and event.league.upper() != 'NFL':
                raise FamilyError('nflverse adapter accepts registered NFL games only.')
            events[provider_id] = value
        # The manifest becomes a stable receipt. No reassigning a source to a different event.
        receipt = {'adapter': manifest.adapter, 'source_id': manifest.source_id,
                   'source_sha256': source['local_sha256'], 'crosswalk': manifest.game_to_event,
                   'team_aliases': manifest.team_aliases, 'status': 'POSTGAME_DATA_ONLY',
                   'source_identity': 'SUPPLIED_NOT_INDEPENDENTLY_AUTHENTICATED'}
        record_id = 'pbp-manifest:' + digest(receipt)
        self.repo.append('outcomes', 'pbp_manifest', record_id, receipt, now())
        imported = 0
        out_of_scope = 0
        expanded_budget = 0
        observed_ids: set[tuple[str, str]] = set()
        # Parse row-by-row: no expanded PBP file is loaded into memory.
        for line, record in rows_from_file(file, manifest.adapter):
            expanded_budget += sum(len(str(v)) for v in record.values() if v is not None)
            if expanded_budget > manifest.max_decompressed_bytes:
                raise FamilyError('Expanded data budget exceeded; partial imports remain source-attributed.')
            if imported + out_of_scope >= manifest.max_rows:
                raise FamilyError('Row budget exhausted; partial imports remain source-attributed.')
            raw_season = optional_number(record.get('season'), 'season', integer=True)
            if manifest.adapter == 'nflverse_csv' and raw_season is not None and raw_season >= 2025:
                raise FamilyError('NFL 2025+ holdout rows must not be imported, including unmapped rows.')
            provider_id = str(record.get('game_id') or '') if manifest.adapter == 'nflverse_csv' else str(record.get('provider_game_id') or '')
            if provider_id not in events:
                out_of_scope += 1
                continue
            event = events[provider_id]
            if raw_season is not None and raw_season != event['season']:
                raise FamilyError(f'Row {line}: season inconsistent with registered event.')
            normalized = (self._normalize_nflverse(record, event, manifest, line)
                          if manifest.adapter == 'nflverse_csv' else self._normalize_jsonl(record, event, line))
            pair = event['id'], normalized['play_id']
            if pair in observed_ids:
                raise FamilyError(f'Duplicate provider play id inside source: {pair}')
            observed_ids.add(pair)
            normalized.update({
                'source_id': manifest.source_id, 'source_hash': source['local_sha256'],
                'source_locator': normalized['locator'], 'manifest_id': record_id,
                'recorded_at': now(), 'kind': 'POSTGAME_PLAY_OBSERVATION',
                'pregame_eligible': False, 'causal_inference': 'NOT_ESTABLISHED',
                'game_clock_precision': 'SOURCE_DEFINED',
            })
            immutable_id = 'play:' + digest({'event': event['id'], 'source': manifest.source_id,
                                             'play_id': normalized['play_id']})
            self.repo.append('outcomes', 'play', immutable_id, normalized,
                             normalized['recorded_at'], event['id'])
            imported += 1
        summary = {'adapter': manifest.adapter, 'manifest_id': record_id,
                   'plays_imported': imported, 'rows_out_of_scope': out_of_scope,
                   'events_in_crosswalk': len(events), 'original_bytes_sha256': source['local_sha256'],
                   'meaning': 'authorized source-linked outcome-only plays; no model performance inferred',
                   'fortress': 'HOLD', 'vault': 'NO_PROMOTION'}
        self.repo.log('B6_PBP_IMPORT', summary)
        return summary
