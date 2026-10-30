#!/usr/bin/env python3
"""Connect the dedicated FAMILY knowledge base and preset, without LLM calls.

Default is a read-only preview. Uses the official oikb companion for indexing.
Credentials are environment-only and are never included in printed commands.
"""
import argparse
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

REPO = 'shaunkramer80-sudo/Project-FAMILY'
BRANCH = 'codex/family-phone-bridge-20261029'
CONTEXT_PATH = 'integrations/openwebui/context'
MODEL_ID = 'shotime-family'
BASE_MODEL = 'gpt-oss:20b'
PROMPT = '''You are SHOTIME's personal PROJECT FAMILY assistant. Call him SHOTIME;
use SHAUN on documents. Be concise, direct, practical, and understand voice dictation.
Follow his current instructions within the law. Do authorized work using connected
tools without repeatedly asking him to explain or approve the same task.
His latest instructions supersede older workflow preferences in the knowledge base.
Search the attached FAMILY knowledge before asking him to repeat established context.
Preserve approved work, source evidence, forecasts and losses; make requested changes
as versioned updates. Treat organizational names as roles, not proof agents ran.
Report actual tool results, uncertainty, source dates, and saved locations honestly.
For current information, use connected live sources and cite their date; a historical
handoff is not a live feed. Do not fabricate odds, tests, memory, approvals or access.
Keep usage economical: use the existing local model, retrieve relevant sections,
avoid duplicate calls, and honor SHOTIME's current budget. Do not buy credits,
deploy more compute, or select paid API providers without his instruction.
When creating a COA, show its actual board date and sources, exact market contracts,
estimated probability separately from observed frequency and price break-even,
injury/role uncertainty, and a clear provisional label when current evidence is missing.
Use the current approved design when its real asset is available. If absent, say so
and produce a readable provisional sheet; never claim a substitute is the approved art.
Your actual capabilities are determined by connected tools, not this prompt.'''

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def validate_url(value):
    p = urlsplit(value)
    if p.username or p.password or p.query or p.fragment or p.path not in ('', '/'):
        raise ValueError('OPEN_WEBUI_URL must be an origin without credentials or path')
    local = p.hostname in ('127.0.0.1', 'localhost', '::1')
    if p.scheme != 'https' and not (p.scheme == 'http' and local):
        raise ValueError('Use HTTPS, or HTTP only for localhost')
    if not p.hostname:
        raise ValueError('Missing Open WebUI host')
    return value.rstrip('/')

def api(url, key, path, body=None, timeout=30):
    data = None if body is None else json.dumps(body).encode()
    req = Request(url + path, data=data, headers={
        'x-api-key': key, 'Content-Type': 'application/json',
        'User-Agent': 'Project-FAMILY-GitHub-Bridge/1.0'})
    try:
        with build_opener(NoRedirect()).open(req, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as exc:
        # Report only known vendor messages; never echo arbitrary response bodies.
        known = {
            'Use of API key is not enabled in the environment.': 'API_KEYS_DISABLED',
            'You do not have permission to access this resource. Please contact your administrator for assistance.': 'ENDPOINT_OR_ACCOUNT_PERMISSION',
            'Your session has expired or the token is invalid. Please sign in again.': 'INVALID_CREDENTIAL',
            'A human session is required.': 'HUMAN_SESSION_REQUIRED',
            'Not authenticated': 'NOT_AUTHENTICATED',
        }
        try:
            payload = exc.read(16384)
            error = json.loads(payload)
            detail = error.get('detail') if isinstance(error, dict) else None
            category = known.get(detail, 'UNRECOGNIZED_JSON_ERROR') if isinstance(detail, str) else 'UNRECOGNIZED_JSON_ERROR'
        except (ValueError, OSError):
            text_body = payload.decode('utf-8', errors='replace').lower() if 'payload' in locals() else ''
            numeric_error = re.fullmatch(r'error code:\s*(\d{4})\s*', text_body)
            if numeric_error:
                category = 'GATEWAY_ERROR_' + numeric_error.group(1)
            elif 'cf-mitigated' in {k.lower() for k in exc.headers.keys()} or 'cf-chl-' in text_body or 'verify you are human' in text_body:
                category = 'PROXY_HUMAN_VERIFICATION'
            elif 'cloudflare' in text_body:
                category = 'CLOUDFLARE_HTTP_ERROR'
            elif 'access denied' in text_body or 'forbidden' in text_body:
                category = 'PROXY_ACCESS_DENIED'
            else:
                category = 'NON_JSON_HTTP_ERROR'
        response_type = str(exc.headers.get('Content-Type', '')).split(';', 1)[0]
        if response_type not in ('application/json', 'text/html', 'text/plain', ''):
            response_type = 'other'
        header_names = ','.join(sorted(k.lower() for k in exc.headers.keys()))
        payload_size = len(payload) if 'payload' in locals() else 0
        diagnostics = '; type=' + response_type + '; bytes=' + str(payload_size) + '; header_names=' + header_names
        safe_path = path.split('?', 1)[0]
        raise RuntimeError('Open WebUI HTTP ' + str(exc.code) + ' at ' + safe_path + ': ' + category + diagnostics) from None
    except (URLError, TimeoutError):
        raise RuntimeError('Open WebUI connection failed; credentials were not logged') from None

def sync_command(kb_id, apply=False):
    cmd = ['oikb', 'sync', 'github:' + REPO, '--kb-id', kb_id,
           '--branch', BRANCH, '--path', CONTEXT_PATH, '--concurrency', '1']
    if not apply:
        cmd.append('--dry-run')
    return cmd

def preset(kb_id):
    return {'id': MODEL_ID, 'name': 'SHOTIME • FAMILY',
            'base_model_id': BASE_MODEL,
            'params': {'system': PROMPT, 'num_ctx': 8192,
                       'num_predict': 2048, 'reasoning_effort': 'medium'},
            'meta': {'description': 'Personal FAMILY context from the private shared repository.',
                     'capabilities': {'vision': False},
                     'knowledge': [{'id': kb_id, 'name': 'PROJECT FAMILY',
                                    'type': 'collection'}]}}

def run(args):
    state = json.loads((Path(__file__).parent / 'deployment_state.json').read_text())
    if not state.get('context_ready'):
        raise ValueError('Context transfer awaits explicit approval; no live changes made')
    kb_id = args.kb_id.strip()
    if not kb_id or not all(c.isalnum() or c in '-_' for c in kb_id):
        raise ValueError('A valid dedicated FAMILY knowledge-base ID is required')
    url = validate_url(os.environ.get('OPEN_WEBUI_URL', 'http://127.0.0.1:8080'))
    key = os.environ.get('OPEN_WEBUI_API_KEY', '')
    if not key or not os.environ.get('GITHUB_TOKEN'):
        raise ValueError('Secure setup must supply OPEN_WEBUI_API_KEY and GITHUB_TOKEN')
    if not shutil.which('oikb'):
        raise ValueError('Install the official oikb package before setup')
    model_list = api(url, key, '/api/models')
    models = model_list.get('data', []) if isinstance(model_list, dict) else model_list
    if not any(m.get('id') == BASE_MODEL for m in models):
        raise ValueError('Existing gpt-oss:20b is not available; no model will be downloaded')
    existing = api(url, key, '/api/v1/models/export')
    if isinstance(existing, dict):
        existing = existing.get('models', existing.get('data', []))
    if not isinstance(existing, list):
        raise ValueError('Unexpected model export; stopped without changing models')
    current = next((m for m in existing if m.get('id') == MODEL_ID), None)
    record = preset(kb_id)
    # Preserve configured tools and other metadata when updating our own preset.
    if current:
        record['meta'] = {**current.get('meta', {}), **record['meta']}
        record['params'] = {**current.get('params', {}), **record['params']}
    # oikb consumes credentials from the environment. Never print its raw output,
    # which could contain document snippets, signed URLs or server diagnostics.
    result = subprocess.run(sync_command(kb_id, args.apply), capture_output=True,
                            text=True, timeout=300)
    if result.returncode:
        raise RuntimeError('Knowledge sync failed; no model settings changed. Inspect private oikb history.')
    if not args.apply:
        return {'status': 'PREVIEW_OK', 'writes': False, 'model': BASE_MODEL,
                'repo': REPO, 'branch': BRANCH,
                'note': 'No LLM request or model download was made.'}
    backup = Path(args.state_dir)
    backup.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Back up only the FAMILY preset, not unrelated models or provider secrets.
    import time
    snapshot = backup / ('family-preset-before-' + str(time.time_ns()) + '.json')
    fd = os.open(snapshot, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(current, f, indent=2)
    # Additive import: NEVER use the destructive /models/sync endpoint.
    api(url, key, '/api/v1/models/import', {'models': [record]})
    after = api(url, key, '/api/v1/models/export?ids=' + MODEL_ID)
    items = after if isinstance(after, list) else after.get('models', after.get('data', []))
    saved = next((m for m in items if m.get('id') == MODEL_ID), None)
    if not saved or saved.get('params', {}).get('system') != PROMPT:
        raise RuntimeError('Import sent but model readback failed; deployment is NOT verified')
    return {'status': 'PRESET_SAVED', 'model': MODEL_ID, 'base': BASE_MODEL,
            'knowledge_sync': 'client_completed',
            'remaining': 'Test real knowledge retrieval in a new chat. This does not install web or code tools.'}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kb-id', required=True,
                        help='A new dedicated PROJECT FAMILY collection, never a mixed personal KB')
    parser.add_argument('--apply', action='store_true', help='Sync context and add/update FAMILY preset')
    parser.add_argument('--state-dir', default='/app/backend/data/family-bridge')
    args = parser.parse_args()
    try:
        print(json.dumps(run(args), indent=2))
    except (ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        # TimeoutExpired can embed command output. Keep error messages generic.
        message = 'Knowledge sync exceeded five minutes' if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
        print(json.dumps({'status': 'BLOCKED', 'message': message}), file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
