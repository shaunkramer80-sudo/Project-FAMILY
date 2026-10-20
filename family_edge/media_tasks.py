"""B6 evidence-first film desk: operator-supplied play-to-video alignments.

This module cannot watch footage by itself. It generates real research tasks
and only includes clip timestamps when an operator actually provided them.
It neither scrapes protected media nor asserts licensing or human approval.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .domain import FamilyError, digest, finite, identifier, now
from .game_flow import PlayFlow
from .storage import Repository


class FilmResearch:
    def __init__(self, repo: Repository):
        self.repo = repo

    def register_cues(self, manifest: dict) -> dict:
        event_id = identifier(manifest['event_id'])
        source_id = identifier(manifest['source_id'])
        event = self.repo.get('public', 'event:' + event_id)
        source = self.repo.get('public', 'source:' + source_id)
        if event is None or source is None:
            raise FamilyError('Source and event must be present in separate public intake.')
        if not manifest.get('permission_statement') or not manifest.get('media_locator'):
            raise FamilyError('Require declared media reference and supplied authorization scope.')
        mapping = manifest.get('cues')
        if not isinstance(mapping, list) or not mapping:
            raise FamilyError('Provide actual play-id/timecode associations; no invented clips.')
        seen = set()
        normal = []
        for cue in mapping:
            pid = str(cue.get('play_id') or '').strip()
            if not pid or pid in seen:
                raise FamilyError('Cue requires a unique nonempty play_id.')
            seen.add(pid)
            at = finite(cue['at_seconds'], 'cue seconds')
            if at < 0:
                raise FamilyError('Video seconds cannot be negative.')
            pad = finite(cue.get('window_seconds', 12), 'window seconds')
            if not 0 < pad <= 600:
                raise FamilyError('Clip duration outside operator research window.')
            normal.append({'play_id': pid, 'at_seconds': at,
                           'window_seconds': pad, 'evidence_note': cue.get('evidence_note', ''),
                           'timecode_authority': 'OPERATOR_SUPPLIED_NOT_INDEPENDENTLY_VERIFIED'})
        payload = {'event_id': event_id, 'source_id': source_id,
                   'source_sha256': source['local_sha256'],
                   'media_locator': str(manifest['media_locator']),
                   'permission_statement': manifest['permission_statement'],
                   'video_source_identity': 'SUPPLIED_NOT_AUTHENTICATED',
                   'cues': normal, 'recorded_at': now(),
                   'rights_note': 'The operator must hold viewing/processing rights; no media is copied here.',
                   'pregame_eligible': False, 'fortress': 'HOLD'}
        record_id = 'media-cues:' + digest({'event': event_id,'source': source_id,
                                           'media': payload['media_locator'], 'cues': normal})
        old = self.repo.get('film', record_id)
        if old is not None:
            return old
        payload['id'] = record_id
        return self.repo.append('film', 'media_cues', record_id, payload, payload['recorded_at'], event_id)

    def packet(self, triage_id: str, maximum_per_group: int = 8) -> dict:
        if not 1 <= maximum_per_group <= 30:
            raise FamilyError('Supply bounded number of comparable games.')
        triage = self.repo.get('film', identifier(triage_id))
        if triage is None or triage.get('id') != triage_id:
            raise FamilyError('Missing immutable EDGE triage dossier.')
        grouped = {
            'focal': [triage['focus']],
            'major_misses': [p['case_id'] for p in triage['closest_major_misses'][:maximum_per_group]],
            'nonfailure_controls': [p['case_id'] for p in triage['closest_nonmiss_controls'][:maximum_per_group]],
        }
        tasks = []
        for group, case_ids in grouped.items():
            for case_id in case_ids:
                case = self.repo.get('cases', case_id)
                if not case:
                    tasks.append({'group': group, 'case_id': case_id, 'status': 'CASE_MISSING'})
                    continue
                event_id = case['event']['id']
                sources = self.repo.rows('film', 'media_cues', event_id)
                cues_by_play = {}
                for source in sources:
                    for cue in source['cues']:
                        cues_by_play.setdefault(cue['play_id'], []).append({
                            'source_id': source['source_id'], 'media_locator': source['media_locator'],
                            'at_seconds': cue['at_seconds'], 'window_seconds': cue['window_seconds'],
                            'supplied_evidence_note': cue.get('evidence_note', ''),
                            'authority': cue['timecode_authority'],
                        })
                try:
                    plays, manifest_id = PlayFlow(self.repo).read(event_id)
                    play_error = None
                except FamilyError as exc:
                    # Multiple sources must be resolved before claiming play-level comparability.
                    plays, manifest_id, play_error = [], None, str(exc)
                prioritized = sorted(plays, key=lambda p: (
                    -int(p.get('turnover') is True), -int(p.get('sack') is True),
                    -int(p.get('touchdown') is True),
                    -int(isinstance(p.get('yards_gained'), (int, float)) and p['yards_gained'] >= 20),
                    str(p.get('play_id')),
                ))
                candidates = [dict(play_id=p.get('play_id'), locator=p.get('locator'),
                                   source_id=p.get('source_id'),
                                   play_type=p.get('play_type'), period=p.get('period'),
                                   charted_turnover=p.get('turnover'),
                                   charted_sack=p.get('sack'),
                                   charted_yards=p.get('yards_gained'),
                                   available_video_cues=cues_by_play.get(str(p.get('play_id')), []))
                              for p in prioritized[:20]]
                tasks.append({
                    'group': group, 'case_id': case_id,
                    'event_id': event_id, 'pregame_similarity_group': group,
                    'play_log_manifest': manifest_id,
                    'source_selection_error': play_error,
                    'play_candidates': candidates,
                    'film_cues_recorded': sum(len(v) for v in cues_by_play.values()),
                    'status': 'READY_FOR_AUTHORIZED_REVIEW' if any(c['available_video_cues'] for c in candidates)
                              else 'NEEDS_REAL_FILM_TIMECODES_OR_OPERATOR_REVIEW',
                    'operator_instruction': 'Watch offense, defense and game situation; '
                                            'compare same pregame matchups across success and failures. '
                                            'Record observations and counterexamples with real source IDs.',
                })
        result = {
            'triage_id': triage_id, 'created_at': now(), 'groups': grouped,
            'questions': triage['film_review_questions'], 'tasks': tasks,
            'route': 'EDGE/DAN -> RED TEAM/JONNY -> BILL/VALIDATION -> AYA feature request -> LENS proof gate -> future SHADOW',
            'pre_outcome_rewrite': 'FORBIDDEN', 'human_review': 'PENDING',
            'claims': 'SOURCE-ANCHORED_CUE_REQUESTS_NOT_VIDEO_MODEL_OBSERVATIONS',
            'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
        referenced_cues = [
            {'event_id': event_id,
             'record_ids': [r['id'] for r in self.repo.rows('film', 'media_cues', event_id)]}
            for event_id in sorted({t['event_id'] for t in tasks if 'event_id' in t})
        ]
        result['id'] = 'film-packet:' + digest({'triage': triage_id,
                                               'grouped': grouped, 'cues': referenced_cues})
        old = self.repo.get('film', result['id'])
        if old is not None:
            return old
        self.repo.append('film', 'review_packet', result['id'], result, result['created_at'])
        return result
