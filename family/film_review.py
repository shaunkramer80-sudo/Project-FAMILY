"""Retrospective, source-bound film review; no forecasts or automatic video analysis.

Reviewer views are separate API views, not an authentication/security boundary.
Matching codes never imply semantic agreement, causation or independent sources.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from family_edge.domain import FamilyError, digest, finite, identifier, moment, now
from family_edge.storage import Repository

CATEGORIES = {
    'decision_quality': 'Decision quality versus play outcome',
    'off_ball_execution': 'Screens, cuts, spacing and blocking',
    'second_effort': 'Observable second and third actions',
    'transition_organization': 'Transition routes and assignments',
    'pressure_execution': 'Execution under clock or defensive pressure',
    'assignment_communication': 'Visible communication and responsibility',
    'coaching_adjustment': 'Personnel and tactical changes',
    'lineup_interaction': 'How players and units interact',
    'timeout_sequence': 'Timeout context and before/after sequence',
    'counterexample': 'Footage that challenges the proposed explanation',
}
VISUAL_ONLY = {'off_ball_execution', 'second_effort', 'transition_organization',
               'pressure_execution', 'assignment_communication'}
STATES = {'OBSERVED', 'INTERPRETATION', 'NOT_OBSERVABLE'}
FINDINGS = {'PRESENT', 'ABSENT', 'UNCLEAR', 'NOT_APPLICABLE'}
CONFIDENCE = {'HIGH', 'MEDIUM', 'LOW', 'NOT_ASSESSED'}
QUALITY = {'SUPPORTED', 'QUESTIONABLE', 'UNASSESSABLE'}


def _schema(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys():
        raise FamilyError('Missing required review fields: ' + ', '.join(required))
    extra = value.keys() - set(required) - set(optional)
    if extra:
        raise FamilyError('Unknown review fields: ' + ', '.join(sorted(extra)))


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 6000:
        raise FamilyError(name + ' must be nonempty text, at most 6000 characters.')
    return value.strip()


def _clock(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{1,2}:[0-5]\d(?:\.\d{1,3})?', value):
        raise FamilyError('Game clock must be MM:SS, optionally with milliseconds.')
    minutes, seconds = value.split(':')
    return int(minutes) * 60 + float(seconds)


def _file_hash(path):
    p = Path(path)
    if not p.is_file():
        raise FamilyError('Review source is not a local file: ' + str(p))
    h = hashlib.sha256()
    with p.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


class FilmReview:
    """Uses the existing append-only film compartment; originals stay intact."""

    def __init__(self, root):
        self.repo = Repository(root)
        self.repo.initialize()

    @staticmethod
    def _key(case_id, kind, suffix=''):
        identifier(case_id)
        if suffix:
            identifier(suffix)
        return 'filmreview:' + digest([case_id, kind, suffix])

    def create(self, value, base_path=None):
        _schema(value, ['case_id', 'event_id', 'title', 'sport', 'season', 'lane',
                        'event_ended_at', 'reviewers', 'sources', 'items'])
        identifier(value['case_id']); identifier(value['event_id'])
        _text(value['title'], 'title')
        if value['sport'] not in {'NBA', 'NFL', 'CFB', 'NHL'}:
            raise FamilyError('Declare NBA, NFL, CFB or NHL.')
        if type(value['season']) is not int:
            raise FamilyError('Season must be an integer.')
        lane = value['lane']
        if lane not in {'SYNTHETIC_TEST', 'RETROSPECTIVE_REVIEW'}:
            raise FamilyError('Declare a synthetic test or retrospective review.')
        if lane != 'SYNTHETIC_TEST' and value['sport'] == 'NFL' and value['season'] >= 2025:
            raise FamilyError('Protected NFL 2025+ holdout remains closed.')
        if moment(value['event_ended_at']) >= moment(now()):
            raise FamilyError('Film review requires a completed event.')
        reviewers = value['reviewers']
        if not isinstance(reviewers, list) or len(reviewers) != 2:
            raise FamilyError('Exactly two distinct reviewer labels are required.')
        for reviewer in reviewers:
            identifier(reviewer)
        if len(set(reviewers)) != 2:
            raise FamilyError('Exactly two distinct reviewer labels are required.')
        if not isinstance(value['sources'], list) or not value['sources']:
            raise FamilyError('At least one source is required.')
        sources = {}
        for src in value['sources']:
            _schema(src, ['source_id', 'kind', 'path', 'protected'], ['duration_seconds'])
            sid = identifier(src['source_id'])
            if sid in sources or src['protected'] is not False:
                raise FamilyError('Source IDs must be unique; protected sources remain closed.')
            if src['kind'] not in {'VIDEO', 'PLAY_LOG', 'SYNTHETIC'}:
                raise FamilyError('Unknown source kind.')
            if (lane == 'SYNTHETIC_TEST') != (src['kind'] == 'SYNTHETIC'):
                raise FamilyError('Synthetic sources and real footage must remain separate.')
            path = Path(src['path'])
            if not path.is_absolute():
                path = Path(base_path or Path.cwd()) / path
            path = path.resolve()
            if 'duration_seconds' in src and finite(src['duration_seconds'], 'duration') <= 0:
                raise FamilyError('Declared source duration must be positive.')
            if src['kind'] in {'VIDEO', 'SYNTHETIC'} and 'duration_seconds' not in src:
                raise FamilyError('Timecoded source requires declared duration_seconds.')
            sources[sid] = dict(src, path=str(path), sha256=_file_hash(path),
                               duration_basis='OPERATOR_DECLARED_NOT_MEDIA_PROBED')
        if not isinstance(value['items'], list) or not value['items']:
            raise FamilyError('At least one review item is required.')
        seen = set()
        for item in value['items']:
            _schema(item, ['item_id', 'source_id', 'possession_id', 'category', 'question',
                           'period', 'clock_start', 'clock_end', 'start_seconds', 'end_seconds',
                           'context'], ['clock_status'])
            iid = identifier(item['item_id']); identifier(item['possession_id'])
            if iid in seen or item['source_id'] not in sources or item['category'] not in CATEGORIES:
                raise FamilyError('Duplicate item, missing source or unknown category.')
            seen.add(iid)
            _text(item['question'], 'question'); _text(item['period'], 'period')
            _text(item['context'], 'context')
            if item.get('clock_status', 'OPERATOR_PROVIDED') not in {
                    'VISIBLE', 'SOURCE_LOG', 'OPERATOR_PROVIDED', 'UNAVAILABLE'}:
                raise FamilyError('Unknown game-clock evidence status.')
            if item.get('clock_status') == 'UNAVAILABLE':
                if item['clock_start'] is not None or item['clock_end'] is not None:
                    raise FamilyError('Unavailable game clocks must be null, not invented.')
            elif _clock(item['clock_end']) > _clock(item['clock_start']):
                raise FamilyError('Game clock must count down within a review item.')
            start = finite(item['start_seconds'], 'start_seconds')
            end = finite(item['end_seconds'], 'end_seconds')
            if start < 0 or end <= start:
                raise FamilyError('Clip time range must be positive and ordered.')
            duration = sources[item['source_id']].get('duration_seconds')
            if duration is not None and end > duration:
                raise FamilyError('Clip exceeds declared source duration.')
        body = dict(value, sources=list(sources.values()))
        config_hash = digest(body)
        key = self._key(value['case_id'], 'case')
        old = self.repo.get('film', key)
        if old:
            if old['configuration_hash'] != config_hash:
                raise FamilyError('Case is frozen; create a new case ID for changed inputs.')
            return old
        body.update(configuration_hash=config_hash, created_at=now(), schema='PF_FILM_REVIEW_V1',
                    identity_status='REVIEWER_LABELS_NOT_AUTHENTICATED',
                    forecast_eligible=False, automatic_video_analysis=False)
        return self.repo.append('film', 'review_case', key, body, body['created_at'], value['event_id'])

    def case(self, case_id):
        row = self.repo.get('film', self._key(case_id, 'case'))
        if row is None:
            raise FamilyError('Unknown film review case.')
        for src in row['sources']:
            if _file_hash(src['path']) != src['sha256']:
                raise FamilyError('Source bytes changed: ' + src['source_id'])
        return row

    def _reviewer(self, case, reviewer):
        if reviewer not in case['reviewers']:
            raise FamilyError('Reviewer is not assigned to this case.')

    def _observations(self, case_id, reviewer):
        return [r for r in self.repo.rows('film', 'review_observation')
                if r['case_id'] == case_id and r['reviewer'] == reviewer]

    @staticmethod
    def _active(rows):
        replaced = {r.get('supersedes') for r in rows}
        return sorted([r for r in rows if r['observation_id'] not in replaced], key=lambda r: r['item_id'])

    def _seal(self, case_id, reviewer):
        return self.repo.get('film', self._key(case_id, 'seal', reviewer))

    def submit(self, case_id, reviewer, value):
        case = self.case(case_id); self._reviewer(case, reviewer)
        _schema(value, ['observation_id', 'item_id', 'evidence_state', 'finding', 'description',
                        'confidence', 'decision_quality', 'outcome', 'alternative_explanation',
                        'contrary_evidence_item_ids'], ['supersedes'])
        identifier(value['observation_id'])
        key = self._key(case_id, 'note:' + reviewer, value['observation_id'])
        old = self.repo.get('film', key)
        input_hash = digest(value)
        if old:
            if old['input_hash'] != input_hash:
                raise FamilyError('Observation is immutable; append an explicit correction.')
            return old
        if self._seal(case_id, reviewer):
            raise FamilyError('Reviewer submission is sealed; open a new case for another round.')
        items = {i['item_id']: i for i in case['items']}
        if value['item_id'] not in items:
            raise FamilyError('Unknown review item.')
        item = items[value['item_id']]
        if value['evidence_state'] not in STATES or value['finding'] not in FINDINGS:
            raise FamilyError('Unknown evidence state or finding.')
        if value['confidence'] not in CONFIDENCE or value['decision_quality'] not in QUALITY:
            raise FamilyError('Unknown confidence or decision-quality label.')
        for name in ['description', 'outcome', 'alternative_explanation']:
            _text(value[name], name)
        refs = value['contrary_evidence_item_ids']
        if not isinstance(refs, list) or any(not isinstance(r, str) or r not in items for r in refs):
            raise FamilyError('Contrary evidence must reference existing review items.')
        if len(refs) != len(set(refs)):
            raise FamilyError('Duplicate contrary-evidence reference.')
        source = next(s for s in case['sources'] if s['source_id'] == item['source_id'])
        if (source['kind'] == 'PLAY_LOG' and item['category'] in VISUAL_ONLY
                and value['evidence_state'] != 'NOT_OBSERVABLE'):
            raise FamilyError('Play logs do not establish off-ball visual actions.')
        if value['evidence_state'] == 'NOT_OBSERVABLE' and (value['finding'] != 'UNCLEAR'
                or value['confidence'] != 'NOT_ASSESSED' or value['decision_quality'] != 'UNASSESSABLE'):
            raise FamilyError('Unobservable evidence cannot receive a finding or quality grade.')
        active = self._active(self._observations(case_id, reviewer))
        prior = next((r for r in active if r['item_id'] == value['item_id']), None)
        if prior and value.get('supersedes') != prior['observation_id']:
            raise FamilyError('A changed item must supersede its current observation explicitly.')
        if not prior and 'supersedes' in value:
            raise FamilyError('Correction must target the same reviewer and review item.')
        body = dict(value, case_id=case_id, reviewer=reviewer, input_hash=input_hash,
                    case_hash=case['configuration_hash'], source_sha256=source['sha256'],
                    recorded_at=now(), source_id=source['source_id'], locator={k: item[k] for k in
                    ['possession_id', 'period', 'clock_start', 'clock_end', 'start_seconds', 'end_seconds']},
                    forecast_eligible=False, causal_status='NOT_ESTABLISHED',
                    review_basis=case['lane'])
        return self.repo.append('film', 'review_observation', key, body, body['recorded_at'], case['event_id'])

    def view(self, case_id, reviewer):
        case = self.case(case_id); self._reviewer(case, reviewer)
        notes = self._observations(case_id, reviewer)
        return dict(case=case, reviewer=reviewer, observations=self._active(notes), history=notes,
                    sealed=self._seal(case_id, reviewer) is not None, other_review_visible=False,
                    separation='API_VIEW_ONLY_NOT_AUTHENTICATION_OR_OS_ISOLATION')

    def seal(self, case_id, reviewer):
        view = self.view(case_id, reviewer)
        notes = view['observations']; case = view['case']
        if {n['item_id'] for n in notes} != {i['item_id'] for i in case['items']}:
            raise FamilyError('Every item needs an observation, including explicit visibility gaps.')
        body = dict(case_id=case_id, reviewer=reviewer, case_hash=case['configuration_hash'],
                    notes_hash=digest(notes), observation_ids=[n['observation_id'] for n in notes])
        old = self._seal(case_id, reviewer)
        if old:
            if old['notes_hash'] != body['notes_hash']:
                raise FamilyError('Sealed observations changed.')
            return old
        body['sealed_at'] = now()
        return self.repo.append('film', 'review_seal', self._key(case_id, 'seal', reviewer),
                                body, body['sealed_at'], case['event_id'])

    def compare(self, case_id):
        case = self.case(case_id)
        submissions = []
        for reviewer in case['reviewers']:
            seal = self._seal(case_id, reviewer)
            if seal is None:
                raise FamilyError('Comparison is locked until both reviewers seal their notes.')
            notes = self._active(self._observations(case_id, reviewer))
            if digest(notes) != seal['notes_hash'] or seal['case_hash'] != case['configuration_hash']:
                raise FamilyError('Sealed review failed its integrity check.')
            submissions.append({n['item_id']: n for n in notes})
        result = []
        for item in case['items']:
            a, b = (s[item['item_id']] for s in submissions)
            flags = []
            if 'NOT_OBSERVABLE' in {a['evidence_state'], b['evidence_state']}:
                flags.append('VISIBILITY_GAP')
            for field, flag in [('finding', 'FINDING_DISAGREEMENT'),
                                ('evidence_state', 'EVIDENCE_STATUS_DISAGREEMENT'),
                                ('decision_quality', 'DECISION_QUALITY_DISAGREEMENT'),
                                ('confidence', 'CONFIDENCE_DIFFERENCE')]:
                if a[field] != b[field]:
                    flags.append(flag)
            if a['evidence_state'] == b['evidence_state'] == 'INTERPRETATION':
                flags.append('SHARED_INTERPRETATION_NOT_VERIFIED')
            if not flags:
                flags.append('MATCHING_CODES_REQUIRES_TEXT_RECONCILIATION')
            result.append(dict(item=item, reviews=[a, b], flags=flags,
                               review_status='AWAITING_RECONCILIATION', confirmed_fact=False))
        return dict(schema='PF_FILM_COMPARISON_V1', case=case, items=result,
                    source_count=len(case['sources']), independent_source_confirmation=False,
                    automatic_video_analysis=False, forecast_eligible=False,
                    reconciliation='Matching labels do not verify prose, causation or reviewer independence.')
