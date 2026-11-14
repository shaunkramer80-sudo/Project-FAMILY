"""B7: route postgame film mechanisms into proposals for future PUBLIC observables.

Film observations NEVER become retroactive features of their original game.
This module stores a human-/tool-supplied research question, not an approved
feature, causal truth, source authentication, or permission to change an engine.
Written without execution or validation per owner directive.
"""
from __future__ import annotations

from .domain import Event, FamilyError, digest, identifier, moment, now, stamp
from .storage import Repository


class LensRequests:
    def __init__(self, repo: Repository):
        self.repo = repo

    def propose(self, request: dict) -> dict:
        note_id = identifier(request['film_note_id'])
        note = self.repo.get('film', note_id)
        if note is None or note.get('kind') != 'RETROSPECTIVE_OBSERVATION':
            raise FamilyError('Feature proposal requires an actual recorded retrospective film note.')
        event_id = identifier(note['event_id'])
        event_dict = self.repo.get('public', 'event:' + event_id)
        if event_dict is None:
            raise FamilyError('Film proposal references an unknown game.')
        event = Event.load(event_dict)
        # Isolated feature proposals must not open the sealed NFL historical holdout.
        if event.league.upper() == 'NFL' and event.season >= 2025:
            raise FamilyError('2025+ NFL historical research holdout remains sealed.')
        target_feature = identifier(request['proposed_feature'])
        for name in ('observable_proxy', 'candidate_public_source', 'measurement_method',
                     'hypothesis', 'limitations', 'unit'):
            if not isinstance(request.get(name), str) or not request[name].strip():
                raise FamilyError('Missing proposed-feature research detail: ' + name)
        observed_at = stamp(note['recorded_at'])
        proposal_time = now()
        if moment(observed_at) > moment(proposal_time):
            raise FamilyError('Film note appears to come from the future.')
        # A possible proxy may be discovered later, but never earlier than the film note.
        future = request.get('earliest_future_eligible_at')
        if future:
            future = stamp(future)
            if moment(future) < moment(proposal_time):
                raise FamilyError('Future feature eligibility cannot be backdated.')
        else:
            future = proposal_time
        data = {
            'film_note_id': note_id, 'origin_event_id': event_id,
            'origin_event_start': event.starts_at, 'origin_play_locator': note['locator'],
            'origin_source_id': note['source_id'], 'origin_source_hash': note['source_hash'],
            'mechanism': note['mechanism'], 'film_recorded_at': observed_at,
            'proposed_feature': target_feature, 'hypothesis': request['hypothesis'].strip(),
            'observable_proxy': request['observable_proxy'].strip(),
            'candidate_public_source': request['candidate_public_source'].strip(),
            'measurement_method': request['measurement_method'].strip(),
            'unit': request['unit'].strip(), 'limitations': request['limitations'].strip(),
            'requested_at': proposal_time, 'discovered_at': proposal_time,
            'earliest_future_eligible_at': future,
            'status': 'PENDING_LENS_REVIEW', 'feature_fact_created': False,
            'causal_confirmation': False, 'human_approval': 'NOT_REQUESTED_OR_VERIFIED',
            'review_owner': 'PAULA_LENS_ROLE', 'strategic_owner': 'DAN_EDGE_ROLE',
            'pregame_backfill': 'PROHIBITED', 'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
        # Identical hypothesis / film origin is one proposal. The actual discovery time
        # is a stored field and can never be edited back to an earlier historical cutoff.
        key = 'lens-request:' + digest({
            'film_note_id': note_id, 'proposed_feature': target_feature,
            'proxy': data['observable_proxy'], 'method': data['measurement_method'],
        })
        existing = self.repo.get('film', key)
        if existing is not None:
            return existing
        data['id'] = key
        return self.repo.append('film', 'feature_request', key, data,
                                data['discovered_at'], event_id)

    def queue(self) -> dict:
        proposals = self.repo.rows('film', 'feature_request')
        return {
            'requests': proposals,
            'review_required': 'Independent LENS methodological review; no human action claimed.',
            'activation': 'NEVER_AUTOMATIC: create a NEW feature schema and future pregame sources.',
            'retroactive_replay': 'PROHIBITED', 'fortress': 'HOLD',
        }

    def brief(self, request_id: str) -> dict:
        proposal = self.repo.get('film', identifier(request_id))
        if proposal is None or proposal.get('status') != 'PENDING_LENS_REVIEW':
            raise FamilyError('Unknown pending LENS request.')
        return {
            'proposal': proposal,
            'potential_new_feature_spec': {
                'name': proposal['proposed_feature'], 'kind': 'numeric',
                'required': False, 'discover': True, 'similarity': True,
                'description': proposal['observable_proxy'],
            },
            'requirements': [
                'Obtain an independently timestamped public pregame measurement source.',
                'Predeclare measure, scale and allowed missingness for future games.',
                'Review confounding and comparison with failed AND successful analogs.',
                'Create a new prospective research version; do not mutate prior sealed plans.',
                'Keep film observations and original-game outcomes in their old compartments.',
            ],
            'feature_active': False, 'feature_historically_eligible': False,
            'authority': 'SOURCE_CLAIMS_NOT_INDEPENDENTLY_VERIFIED',
            'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
