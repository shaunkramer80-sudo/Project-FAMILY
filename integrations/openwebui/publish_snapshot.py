#!/usr/bin/env python3
"""Publish current approved FAMILY text from GitHub without a Pod terminal.

Read-only preview is the default. No model inference or model downloads.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import sys

from family_bridge import api, validate_url, BASE_MODEL, MODEL_ID

ROOT = Path(__file__).resolve().parent
TARGET = 'https://l21ah9yj21o9in-8080.proxy.runpod.net'
SOURCES = (
    'LATEST_OPERATOR_DIRECTION.md',
    'CURRENT_CHECKPOINT_2026-10-29.md',
    'PROJECT_FAMILY_MASTER_HANDOFF.txt',
    'FAMILY_SHAUN_OPERATOR_PROFILE.json',
)
MARKER = '\n\nThe following is supplied project context.'


def build_record(root=ROOT):
    state = json.loads((root / 'deployment_state.json').read_text())
    if state.get('context_ready') is not True:
        raise ValueError('Selected context is not approved; no connection attempted')
    items = json.loads((root / 'SHOTIME_FAMILY_IMPORT.json').read_text())
    if len(items) != 1 or items[0].get('id') != MODEL_ID:
        raise ValueError('Expected exactly the dedicated FAMILY preset')
    record = copy.deepcopy(items[0])
    if record.get('base_model_id') != BASE_MODEL:
        raise ValueError('This publisher uses the existing local model only')
    operations_prompt = root / 'OPERATIONS_PROMPT.md'
    if operations_prompt.exists():
        data = operations_prompt.read_bytes()
        record['params']['system'] = data.decode('utf-8')
        return record, {'OPERATIONS_PROMPT.md': hashlib.sha256(data).hexdigest()}
    system = record.get('params', {}).get('system', '')
    if MARKER not in system:
        raise ValueError('Snapshot instruction boundary is missing')
    parts = [system.split(MARKER, 1)[0],
             'The following is supplied project context. Latest current-user '
             'directions govern over historical records. This is a dated snapshot, '
             'not live sports data, executable agents, or proof of a connected '
             'external service.']
    hashes = {}
    for name in SOURCES:
        data = (root / 'context' / name).read_bytes()
        hashes[name] = hashlib.sha256(data).hexdigest()
        parts.append('SOURCE: ' + name + '\n' + data.decode('utf-8'))
    repair_path = root / 'REPAIR_RULES.md'
    if repair_path.exists():
        repair_data = repair_path.read_bytes()
        hashes['REPAIR_RULES.md'] = hashlib.sha256(repair_data).hexdigest()
        parts.append(repair_data.decode('utf-8'))
    record['params']['system'] = '\n\n'.join(parts)
    return record, hashes


def model_items(response):
    items = response if isinstance(response, list) else response.get(
        'models', response.get('data', []))
    if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
        raise ValueError('Unexpected API response; no model import attempted')
    return items


def contains_expected(actual, expected):
    """Allow server-added defaults while verifying every intended value."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and contains_expected(actual[key], value)
            for key, value in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(actual) == len(expected) and all(
            contains_expected(a, e) for a, e in zip(actual, expected))
    return actual == expected

def publish(apply=False, root=ROOT, backup_dir=None):
    record, hashes = build_record(root)
    receipt = {'status': 'PREVIEW_OK', 'writes': False, 'model': MODEL_ID,
               'source_sha256': hashes,
               'system_sha256': hashlib.sha256(
                   record['params']['system'].encode()).hexdigest(),
               'inference_calls': 0, 'model_downloads': 0}
    if not apply:
        return receipt
    url = validate_url(os.environ.get('OPEN_WEBUI_URL', TARGET))
    if url != TARGET:
        raise ValueError('Target differs from the approved existing AI Pod')
    key = os.environ.get('OPEN_WEBUI_API_KEY', '')
    if not key:
        raise ValueError('FAMILY_OPEN_WEBUI_API_KEY is not configured in GitHub')
    available = model_items(api(url, key, '/api/models'))
    if not any(m.get('id') == BASE_MODEL for m in available):
        raise ValueError('Existing local model unavailable; nothing downloaded or changed')
    current = next((m for m in model_items(api(
        url, key, '/api/v1/models/export'))
        if m.get('id') == MODEL_ID), None)
    if current:
        if current.get('base_model_id') != BASE_MODEL:
            raise ValueError('FAMILY base model was changed; existing selection preserved')
        record['params'] = {**record['params'], **current.get('params', {}),
                            'system': record['params']['system']}
        record['meta'] = {**record.get('meta', {}), **current.get('meta', {})}
        record['is_active'] = current.get('is_active', record.get('is_active', True))
    if backup_dir is not None:
        directory = Path(backup_dir)
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        import time
        backup = directory / ('family-before-' + str(time.time_ns()) + '.json')
        fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(current, stream)
    # Additive import updates this ID only. Never call destructive model sync.
    api(url, key, '/api/v1/models/import', {'models': [record]})
    saved = next((m for m in model_items(api(
        url, key, '/api/v1/models/export?ids=' + MODEL_ID))
        if m.get('id') == MODEL_ID), None)
    if not saved or any(not contains_expected(saved.get(k), record.get(k))
                        for k in ('base_model_id', 'params', 'meta')):
        raise RuntimeError('Import attempted but readback differs; deployment NOT verified')
    receipt.update(status='PRESET_SAVED_AND_READ_BACK', writes=True)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--backup-dir')
    args = parser.parse_args()
    try:
        print(json.dumps(publish(args.apply, backup_dir=args.backup_dir), indent=2))
        return 0
    except (ValueError, RuntimeError, OSError, json.JSONDecodeError) as error:
        # API errors are already redacted by family_bridge.api. Never print bodies.
        message = str(error) if isinstance(error, (ValueError, RuntimeError)) else 'Snapshot read failed'
        print(json.dumps({'status': 'BLOCKED', 'message': message}), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
