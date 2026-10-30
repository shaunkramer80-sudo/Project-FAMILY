#!/usr/bin/env python3
"""Sync the recovered FAMILY record into a private, dedicated knowledge base."""
import contextlib
import io
import json
import os
from pathlib import Path
import time

from family_bridge import api, MODEL_ID
from publish_snapshot import TARGET, contains_expected

ROOT = Path(__file__).resolve().parent
NAME = 'PROJECT FAMILY — Full Record'
DESCRIPTION = 'family-github-managed/v1. Recovered FAMILY source history, current instructions and formulas. Private to its owner. Source: integrations/openwebui/knowledge.'
GUIDANCE = '''CURRENT FAMILY LIBRARY INSTRUCTIONS:
Your attached PROJECT FAMILY — Full Record knowledge base contains the recovered
full handoff, command state, original Formula Vault, organization, Tree/roots,
spirits, people, pets, project records and conversation excerpts. Use it before
asking SHAUN to repeat established information. Search exact terms and compare
source dates. 00_CURRENT_OPERATOR.md and current user instructions override
historical records. Preserve approved work and propose useful new ideas explicitly
as proposals. Do not claim every past chat or every original image is included.
Address him as SHOTIME in chat. The name on documents is exactly SHAUN.
Connected context is not proof of GitHub write tools, live browsing, code execution,
permanent host storage or an automatic compute stop. State actual capabilities.
'''


def run():
    from oikb.client import OikbClient
    from oikb.connectors.filesystem import FilesystemConnector
    from oikb.sync import run_sync

    key = os.environ['OPEN_WEBUI_API_KEY']
    corpus = ROOT / 'knowledge'
    expected = {p.name for p in corpus.iterdir() if p.is_file()}
    if not expected:
        raise RuntimeError('The recovered source corpus is empty')
    embedding = api(TARGET, key, '/api/v1/retrieval/embedding')
    engine = embedding.get('RAG_EMBEDDING_ENGINE')
    if engine != '':
        # This installation was selected for self-hosted operation. Do not add a
        # paid provider, pull a new embedding model, or change engine silently.
        raise RuntimeError('Existing local embedding engine must be verified before indexing')

    listing = api(TARGET, key, '/api/v1/knowledge/')
    items = listing.get('items', [])
    existing = [k for k in items if k.get('name') == NAME and k.get('description') == DESCRIPTION]
    if len(existing) > 1:
        raise RuntimeError('Multiple managed knowledge bases need reconciliation')
    kb = existing[0] if existing else api(TARGET, key, '/api/v1/knowledge/create', {
        'name': NAME, 'description': DESCRIPTION, 'access_grants': []}, timeout=120)
    kb_id = kb['id']

    with OikbClient(TARGET, key, timeout=120) as client:
        # The documented truthful application identifier avoids Cloudflare's
        # rejection of generic Python library clients. No browser impersonation.
        client._http.headers['User-Agent'] = 'Project-FAMILY-GitHub-Bridge/1.0'
        client._http.headers['x-api-key'] = key
        client._http.headers.pop('Authorization', None)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            result = run_sync(client, FilesystemConnector(corpus), kb_id,
                              quiet=True, concurrency=1)
    if result.errors or result.warnings:
        raise RuntimeError('Knowledge upload reported errors or skipped sources; complete indexing is not verified')
    print(json.dumps({'status': 'KNOWLEDGE_UPLOADED', 'knowledge_id': kb_id,
                      'expected_files': len(expected), 'added': result.added,
                      'modified': result.modified, 'unchanged': result.unmodified}), flush=True)

    deadline = time.monotonic() + 360
    files = []
    while time.monotonic() < deadline:
        response = api(TARGET, key, f'/api/v1/knowledge/{kb_id}/files?limit=1000')
        files = response.get('items', [])
        present = {f.get('filename') for f in files}
        if expected <= present:
            break
        time.sleep(5)
    else:
        raise RuntimeError('Sources uploaded but indexing is still incomplete; no ready claim')
    print(json.dumps({'status': 'ALL_FILES_INDEXED', 'indexed_files': len(expected)}), flush=True)

    matches = api(TARGET, key, '/api/v1/retrieval/query/collection', {
        'collection_names': [kb_id], 'query': 'FAMILY corpus receipt marker',
        'k': 5, 'hybrid': False}, timeout=120)
    if 'FAMILY-FULL-RECORD-20261029-ROOTS-7C9D' not in json.dumps(matches):
        raise RuntimeError('Indexed records exist but source retrieval check failed')
    print(json.dumps({'status': 'SOURCE_LOOKUP_VERIFIED'}), flush=True)

    models = api(TARGET, key, '/api/v1/models/export?ids=' + MODEL_ID)
    record = next(m for m in models if m.get('id') == MODEL_ID)
    # Open WebUI serializes an unset optional knowledge list as JSON null.
    sources = record.setdefault('meta', {}).get('knowledge') or []
    if not isinstance(sources, list):
        raise RuntimeError('Existing knowledge links have an unexpected format')
    sources = [s for s in sources if s.get('id') != kb_id]
    sources.append({'id': kb_id, 'name': NAME, 'type': 'collection'})
    record['meta']['knowledge'] = sources
    system = record.setdefault('params', {}).get('system', '')
    if not system.startswith('CURRENT FAMILY LIBRARY INSTRUCTIONS:'):
        record['params']['system'] = GUIDANCE + '\n' + system
    api(TARGET, key, '/api/v1/models/import', {'models': [record]})
    saved = api(TARGET, key, '/api/v1/models/export?ids=' + MODEL_ID)
    saved_record = next(m for m in saved if m.get('id') == MODEL_ID)
    if not contains_expected(saved_record.get('meta', {}), record['meta']):
        raise RuntimeError('Knowledge link was not confirmed in saved preset')
    print(json.dumps({'status': 'MODEL_KNOWLEDGE_LINK_SAVED'}), flush=True)

    # Create a private empty chat with this preset selected, for a direct phone link.
    chats = api(TARGET, key, '/api/v1/chats/?page=1')
    chat_items = chats if isinstance(chats, list) else chats.get('items', [])
    chat = next((c for c in chat_items if c.get('title') == 'PROJECT FAMILY — Start Here'), None)
    if chat is None:
        chat = api(TARGET, key, '/api/v1/chats/new', {'chat': {
            'title': 'PROJECT FAMILY — Start Here', 'models': [MODEL_ID],
            'params': {}, 'history': {'messages': {}, 'currentId': None},
            'messages': [], 'tags': [], 'timestamp': int(time.time() * 1000)},
            'folder_id': None})
    verified = api(TARGET, key, '/api/v1/chats/' + chat['id'])
    if MODEL_ID not in verified.get('chat', {}).get('models', []):
        raise RuntimeError('The phone chat did not retain the FAMILY preset')
    print(json.dumps({'status': 'FULL_RECORD_INDEXED_AND_LINKED',
                      'knowledge_id': kb_id, 'indexed_files': len(expected),
                      'retrieval_verified': True,
                      'chat_url': TARGET + '/c/' + chat['id'],
                      'source_scope': 'recovered records and excerpts, not every account transcript',
                      'inference_calls': 0}), flush=True)


if __name__ == '__main__':
    try:
        run()
    except Exception as exc:
        # Avoid emitting library HTTP errors that may contain private content.
        message = str(exc) if type(exc) is RuntimeError else type(exc).__name__
        import traceback
        frames = [{'file': Path(f.filename).name, 'line': f.lineno, 'function': f.name}
                  for f in traceback.extract_tb(exc.__traceback__)]
        print(json.dumps({'status': 'FULL_RECORD_NOT_VERIFIED', 'message': message,
                          'locations': frames}), flush=True)
        raise SystemExit(1)
