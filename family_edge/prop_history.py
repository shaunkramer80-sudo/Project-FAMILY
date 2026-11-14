"""Descriptive alternate-threshold frequencies from captured NBA boxscore CSVs.

Recorded appearances are not a complete schedule. Frequencies are not future
probabilities. Missing/DNP/disputed records never silently become zero stats.
"""
from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path
import re

from .domain import FamilyError, digest, finite, identifier, moment, now, stamp
from .statistics import wilson


COUNT_STATS = {'points', 'assists', 'rebounds_total', 'three_pointers_made', 'steals', 'blocks', 'turnovers'}
REQUIRED = {'person_id', 'first_name', 'family_name', 'game_id', 'season', 'season_type_id', 'minutes', 'comment'} | COUNT_STATS


def classify(row, stat):
    """Classify source claims conservatively before constructing a denominator."""
    comment = row['comment'].strip().upper()
    inactive = comment.startswith(('DNP', 'DND', 'NWT'))
    raw_minutes = row['minutes'].strip()
    match = re.fullmatch(r'(\d+):([0-5]\d)', raw_minutes)
    seconds = int(match[1]) * 60 + int(match[2]) if match else None
    if inactive and seconds and seconds > 0:
        return 'DISPUTED_PARTICIPATION', None
    if inactive:
        return 'REPORTED_NON_PARTICIPATION', None
    if seconds is None or seconds == 0:
        return 'PARTICIPATION_UNKNOWN', None
    try:
        value = float(row[stat])
        value = finite(value, stat)
        if value < 0 or value != int(value):
            raise FamilyError('Count stat must be a nonnegative integer.')
    except (ValueError, TypeError, FamilyError):
        return 'APPEARANCE_STAT_MISSING_OR_INVALID', None
    return 'MEASURED_APPEARANCE', value


class PropHistory:
    def __init__(self, repo):
        self.repo = repo

    def capture(self, manifest, path):
        source_id = identifier(manifest['id'])
        if manifest.get('league') != 'NBA':
            raise FamilyError('This declared adapter is NBA-only; do not open protected NFL data.')
        for key in ('source_locator', 'attribution', 'rights_note'):
            if not isinstance(manifest.get(key), str) or not manifest[key].strip():
                raise FamilyError('Source manifest requires ' + key)
        expected = manifest.get('expected_sha256')
        if not isinstance(expected, str) or not re.fullmatch(r'[a-f0-9]{64}', expected):
            raise FamilyError('An exact expected source SHA-256 is required.')
        p = Path(path)
        if p.is_symlink() or not p.is_file():
            raise FamilyError('Captured CSV must be an existing regular file.')
        with p.open('rb') as f:
            raw = f.read(20_000_001)
        if not raw or len(raw) > 20_000_000:
            raise FamilyError('Captured CSV exceeds the 20 MB bounded source contract.')
        sha = hashlib.sha256(raw).hexdigest()
        if sha != expected:
            raise FamilyError('Captured CSV does not match the declared source bytes.')
        reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
        if not REQUIRED <= set(reader.fieldnames or []):
            raise FamilyError('CSV lacks this adapter’s explicit identity/stat columns.')
        # Verify field shape on each row before accepting the source. No model run.
        rows = list(reader)
        if any(None in r or any(r[k] is None for k in REQUIRED) for r in rows):
            raise FamilyError('Malformed CSV field counts require evidence repair.')
        key = 'prop-history-source:' + source_id
        definition = {k: manifest[k] for k in ('id', 'league', 'source_locator', 'attribution', 'rights_note', 'expected_sha256')}
        old = self.repo.get('genesis', key)
        if old:
            if old['definition'] != definition:
                raise FamilyError('Source identity is immutable.')
            return old
        self.repo.put_raw(raw)
        source = {'definition': definition, 'captured_at': now(), 'row_count': len(rows),
                  'local_sha256': sha, 'byte_count': len(raw),
                  'game_dates_available': 'game_date' in (reader.fieldnames or []),
                  'publisher_identity_independently_verified': False,
                  'pregame_publication_timestamps_verified': False,
                  'fortress': 'HOLD', 'vault': 'NO_PROMOTION'}
        return self.repo.append('genesis', 'prop_history_source', key, source, source['captured_at'])

    def report(self, manifest):
        source = self.repo.get('genesis', 'prop-history-source:' + identifier(manifest['source_id']))
        if not source:
            raise FamilyError('Capture the original source before computing frequencies.')
        as_of = stamp(manifest.get('as_of') or now())
        if not moment(source['captured_at']) <= moment(as_of) <= moment(now()):
            raise FamilyError('Do not backdate a source or request a future report.')
        stat = manifest['stat']; side = manifest['side']
        if stat not in COUNT_STATS or side not in ('over', 'under'):
            raise FamilyError('Choose a supported count stat and explicit over/under direction.')
        thresholds = manifest.get('thresholds')
        if not isinstance(thresholds, list) or len(thresholds) != 3:
            raise FamilyError('Declare exactly three research thresholds.')
        thresholds = [finite(x, 'threshold') for x in thresholds]
        if thresholds != sorted(set(thresholds)) or thresholds[0] < 0:
            raise FamilyError('Thresholds must be distinct, nonnegative and strictly increasing.')
        for key in ('person_id', 'season', 'season_type_id'):
            if not isinstance(manifest.get(key), str) or not manifest[key].strip():
                raise FamilyError('Explicit source cohort field required: ' + key)
        if manifest.get('window', 'full_source_cohort') != 'full_source_cohort' and not manifest.get('schedule_source_id'):
            raise FamilyError('Chronological last-N windows require a verified schedule/date join; not inferred from CSV row order.')
        sha = source['local_sha256']; raw = self.repo.root / 'raw' / sha
        if raw.is_symlink() or not raw.is_file() or hashlib.sha256(raw.read_bytes()).hexdigest() != sha:
            raise FamilyError('Source original bytes are missing or changed.')
        rows = list(csv.DictReader(io.StringIO(raw.read_text(encoding='utf-8-sig'))))
        cohort = [r for r in rows if all(r[k] == manifest[k] for k in ('person_id', 'season', 'season_type_id'))]
        groups = {}
        malformed = []
        for index, row in enumerate(cohort):
            if not row['game_id'].strip():
                malformed.append({'row_in_selected_cohort': index, 'reason': 'Missing game identity; retained outside denominator.'})
            else:
                groups.setdefault(row['game_id'], []).append(row)
        full_cohort_count = len(cohort)
        full_game_count = len(groups)
        date_audit = None
        if manifest.get('schedule_source_id'):
            from .prop_dates import PropDates
            groups, date_audit = PropDates(self.repo).select(groups, manifest, as_of)
            if malformed and manifest.get('window', 'full_source_cohort') != 'full_source_cohort':
                raise FamilyError('Unidentified player rows prevent reliable chronological selection.')
            cohort = [r for versions in groups.values() for r in versions]
        counts = {}; measured = []; unresolved = []; duplicate_rows = 0
        for game_id, versions in groups.items():
            unique = {digest(v): v for v in versions}
            duplicate_rows += len(versions) - len(unique)
            if len(unique) != 1:
                status, value = 'DISPUTED_PLAYER_GAME_VERSIONS', None
            else:
                status, value = classify(next(iter(unique.values())), stat)
            counts[status] = counts.get(status, 0) + 1
            if status == 'MEASURED_APPEARANCE':
                measured.append(value)
            elif status != 'REPORTED_NON_PARTICIPATION':
                unresolved.append({'game_id': game_id, 'reason': status, 'source_versions': len(unique),
                                   'retained_for_investigation': True})
        n = len(measured); unknown = len(unresolved); tiers = []
        for label, threshold in zip(('lower', 'middle', 'higher'), thresholds):
            wins = sum(x > threshold if side == 'over' else x < threshold for x in measured)
            pushes = sum(x == threshold for x in measured); losses = n - wins - pushes
            denominator = n + unknown
            tiers.append({'tier': label, 'threshold': threshold, 'side': side, 'wins': wins, 'losses': losses,
                          'pushes': pushes, 'measured_appearances': n,
                          'hit_frequency_all_measured_appearances': wins / n if n else None,
                          'win_frequency_excluding_pushes': wins / (wins + losses) if wins + losses else None,
                          'conditional_binomial_wilson_interval': wilson(wins, n),
                          'missing_record_sensitivity_bounds': [wins / denominator, (wins + unknown) / denominator] if denominator else None,
                          'sensitivity_scope': 'Identified source-recorded player-games only; absent or unidentified games are not bounded.',
                          'future_probability': None, 'current_Hard_Rock_price': None, 'grade': None})
        result = {'source_id': manifest['source_id'], 'source_sha256': sha, 'as_of': as_of,
                  'person_id': manifest['person_id'], 'source_player_names': sorted({r['first_name']+' '+r['family_name'] for r in cohort}),
                  'stat': stat, 'cohort': {k: manifest[k] for k in ('season', 'season_type_id')},
                  'cohort_row_count': len(cohort), 'unique_source_recorded_games': len(groups),
                  'identical_duplicate_rows_collapsed': duplicate_rows, 'participation_counts': counts,
                  'unresolved_records': unresolved, 'unidentified_rows': malformed, 'tiers': tiers,
                  'threshold_source': 'RESEARCH_PARAMETERS_NOT_VERIFIED_CURRENT_BOOK_LINES',
                  'recommended_threshold': None, 'chronological_last_N': date_audit if date_audit and date_audit.get('window') else 'NOT_ESTABLISHED',
                  'date_join_audit': date_audit, 'full_source_cohort_rows': full_cohort_count, 'full_source_recorded_games': full_game_count,
                  'complete_player_schedule_verified': False, 'pregame_model_input_eligible': False,
                  'source_attribution': source['definition']['attribution'],
                  'limitations': ['Historical source-recorded frequencies, not calibrated future probabilities.',
                    'Known DNP/DND/NWT reports excluded from appearance denominators, not counted as zero.',
                    'Unknown/conflicting participation and missing measured stats remain unresolved.',
                    'Player-games absent from the entire source cannot be counted without a schedule join.',
                    'Wilson interval assumes independent Bernoulli observations; role/opponent/season changes are not adjusted.',
                    'Source season-type code retained literally; no unverified competition-stage relabeling.',
                    'No specific current player-prop quote or player appearance is verified.'],
                  'fortress': 'HOLD', 'vault': 'NO_PROMOTION'}
        return self.repo.append('genesis', 'prop_history_report', 'prop-history-report:' + digest(result), result, as_of)
