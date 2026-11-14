"""FL09 executable preference handoffs. Local load receipts are not remote delivery.

This module does not modify ChatGPT account settings, memory, or other chats.
An explicitly invoked receiving session loads an exact versioned profile.
"""
from pathlib import Path
from datetime import datetime, timezone
import json

from .availability_guard import digest, moment
from .breakthrough.intelligence import identity, json_native
from .exact_market_replay import read_seal, write_once


def load_profile(path=None):
    use_current_registry = path is None
    path = Path(path) if path else Path(__file__).with_name('operator_profile.json')
    profile = json.loads(path.read_text())
    required = {'version', 'parent_policy_sha256', 'authority', 'profile',
                'mission', 'working_rules', 'document_contract', 'organization',
                'response_contract', 'scope'}
    if not isinstance(profile, dict) or set(profile) != required or not json_native(profile):
        raise ValueError('Exact finite operator profile required')
    identity(profile['version'])
    if profile['scope'] != 'EXPLICITLY_LOADED_FAMILY_SESSIONS':
        raise ValueError('No implicit cross-chat activation')
    if profile['profile'].get('timezone') != 'America/New_York':
        raise ValueError('Commander timezone missing')
    if not profile['working_rules'] or not profile['response_contract'].get('next_action_command'):
        raise ValueError('Working preferences and next-action contract required')
    if use_current_registry:
        from .sitrep import load_registry
        historical_hash = digest(profile)
        profile['organization'] = load_registry()
        profile['version'] = 'FAMILY_FL18_ORG_RUNTIME_V1'
        profile['parent_policy_sha256'] = historical_hash
        profile['profile']['document_name'] = 'SHAUN'
        from .continuity_contract import apply_current_contract
        profile = apply_current_contract(profile)
        profile['parent_policy_sha256'] = digest({'archived_profile_sha256': historical_hash,
            'current_organization': profile['organization'],
            'current_design': profile['document_contract']['current_v2_contract']})
    return profile


def handoff_text(profile, task, checkpoint, next_mode="Work"):
    from .development_closeout import render_closeout
    if not all(isinstance(v, str) and v.strip() for v in (task, checkpoint)):
        raise ValueError('Concrete task and checkpoint reference required')
    contract = profile['response_contract']
    command = '\n'.join([
        'PROJECT FAMILY — EXECUTE',
        'Operator profile: ' + profile['version'],
        'Checkpoint: ' + checkpoint,
        ('In chat, rotate naturally among ' + ', '.join(profile['profile']['chat_addresses']) + '.'
         if profile['profile'].get('chat_addresses') else 'Call me ' + profile['profile']['preferred_address'] + '.'),
        profile['mission'],
        *['• ' + rule for rule in profile['working_rules']],
        'Documents: ' + profile['document_contract']['summary'],
        'Preserve approved organization using the latest canonical handoff; older profile role snapshots are not current authority.',
        'Finish: ' + contract['summary'],
        'Next task: ' + task,
        'Read the referenced source first. If it is unavailable, name the exact gap. '
        'Do not claim account-wide activation or delivery to another chat.',
        'EXECUTE.'
    ])
    return render_closeout(status='MODE_HANDOFF',
        done='Prepared a local handoff for '+checkpoint+'; the next task has not been executed.',
        blocker='Receiving execution and cross-chat adoption are not established by this local receipt.',
        next_action=task, mode=next_mode, command=command)


class OperatorSessions:
    def __init__(self, root, profile_path=None):
        self.root = Path(root)
        self.profile_path = profile_path

    def _path(self, kind, key):
        return self.root / kind / (identity(key) + '.json')

    def _save(self, path, body):
        request_hash = digest(body)
        if path.exists():
            old = read_seal(path)
            if old['body']['request_hash'] != request_hash:
                raise ValueError('Immutable session/handoff identity already used')
            return old
        return write_once(path, {**body, 'request_hash': request_hash,
            'execution_at': datetime.now(timezone.utc).isoformat()})

    def start(self, session_id, model_label, as_of, checkpoint, task,
              expected_profile_hash=None):
        profile = load_profile(self.profile_path)
        if expected_profile_hash is not None and expected_profile_hash != digest(profile):
            raise ValueError('Requested profile differs from current operator profile')
        if not isinstance(model_label, str) or not model_label.strip():
            raise ValueError('Explicit receiving model label required')
        moment(as_of)
        body = {'session_id': identity(session_id), 'model_label_as_supplied': model_label,
                'as_of': as_of, 'profile': profile, 'profile_sha256': digest(profile),
                'checkpoint': checkpoint, 'task': task,
                'prompt': handoff_text(profile, task, checkpoint),
                'receipt_kind': 'LOCAL_SOFTWARE_PROFILE_LOADED',
                'remote_model_understanding_verified': False,
                'account_settings_changed': False, 'other_chats_changed': False}
        return self._save(self._path('sessions', session_id), body)

    def handoff(self, session_id, handoff_id, as_of, next_task, next_mode):
        original = read_seal(self._path('sessions', session_id))
        current = load_profile(self.profile_path)
        if original['body']['profile_sha256'] != digest(current):
            raise ValueError('Session profile is stale; explicitly start a new receipt')
        if moment(as_of) < moment(original['body']['as_of']):
            raise ValueError('Handoff precedes session load')
        if not isinstance(next_mode, str) or not next_mode.strip():
            raise ValueError('Next mode recommendation required')
        return self._save(self._path('handoffs', handoff_id), {
            'handoff_id': identity(handoff_id), 'parent_session_hash': original['sha256'],
            'profile_sha256': digest(current), 'as_of': as_of,
            'checkpoint': original['body']['checkpoint'], 'next_mode': next_mode,
            'next_task': next_task,
            'prompt': handoff_text(current, next_task, original['body']['checkpoint'], next_mode),
            'delivery_status': 'PREPARED_NOT_REMOTE_ACKNOWLEDGED',
            'account_settings_changed': False})

    def receive(self, handoff_id, session_id, model_label, as_of, expected_handoff_hash):
        packet = read_seal(self._path('handoffs', handoff_id))
        if packet['sha256'] != expected_handoff_hash:
            raise ValueError('Wrong handoff version')
        if moment(as_of) < moment(packet['body']['as_of']):
            raise ValueError('Receipt precedes handoff')
        receipt = self.start(session_id, model_label, as_of,
            packet['body']['checkpoint'], packet['body']['next_task'],
            expected_profile_hash=packet['body']['profile_sha256'])
        return self._save(self._path('receipts', session_id), {
            'handoff_hash': packet['sha256'], 'session_hash': receipt['sha256'],
            'profile_sha256': packet['body']['profile_sha256'],
            'receipt_kind': 'LOCAL_SOFTWARE_HANDOFF_LOADED',
            'remote_chat_delivery_verified': False, 'as_of': as_of})
