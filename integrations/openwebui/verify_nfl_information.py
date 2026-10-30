#!/usr/bin/env python3
"""One bounded recall check against the installed FAMILY record."""
import json
import os

from family_bridge import MODEL_ID, api
from publish_snapshot import TARGET


def main():
    key = os.environ['OPEN_WEBUI_API_KEY']
    record = api(TARGET, key, '/api/v1/models/export?ids=' + MODEL_ID)[0]
    collections = [item['id'] for item in (record.get('meta', {}).get('knowledge') or [])
                   if item.get('type') == 'collection' and item.get('name') == 'PROJECT FAMILY — Full Record']
    if len(collections) != 1:
        raise RuntimeError('One attached full-record collection is required')
    matches = api(TARGET, key, '/api/v1/retrieval/query/collection', {
        'collection_names': collections, 'query': 'NFL INFO RECEIPT MARKER',
        'k': 5, 'hybrid': False})
    documents = matches.get('documents', [[]])[0]
    print(json.dumps({'status': 'RECALL_SOURCE_PROBE',
                      'marker_hit_ranks': [i + 1 for i, doc in enumerate(documents)
                                           if 'FAMILY-NFL-INFORMATION-20261029-MISMATCH-36' in doc]}), flush=True)
    response = api(TARGET, key, '/api/chat/completions', {
        'model': MODEL_ID,
        'messages': [{'role': 'user', 'content': (
            'What is the NFL INFO RECEIPT MARKER? '
            'Retrieve it from the attached knowledge and return its exact value only. '
            'If it is unavailable, say UNKNOWN.'
        )}],
        'stream': False,
        'max_tokens': 2048,
        # API callers do not receive the UI-only native knowledge tools.
        # The documented legacy path injects the attached knowledge as RAG.
        'params': {'num_predict': 2048, 'think': 'low',
                   'function_calling': 'legacy'},
        'background_tasks': {'title_generation': False, 'tags_generation': False,
                             'follow_up_generation': False},
    }, timeout=120)
    choice = response.get('choices', [{}])[0]
    message = choice.get('message', {})
    content = message.get('content', '')
    content = content if isinstance(content, str) else ''
    normalized = ' '.join(content.lower().split())
    checks = {
        'retrieved_unique_marker': 'FAMILY-NFL-INFORMATION-20261029-MISMATCH-36' in content,
    }
    print(json.dumps({'status': 'NFL_INFORMATION_RECALL_VERIFIED' if all(checks.values())
                      else 'NFL_INFORMATION_RECALL_INCOMPLETE',
                      'checks': checks, 'completion_requests': 1,
                      'answer_characters': len(content),
                      'finish_reason': choice.get('finish_reason'),
                      'reasoning_characters': len(str(message.get('reasoning_content')
                                                       or message.get('reasoning') or '')),
                      'response_fields': sorted(response.keys()),
                      'message_fields': sorted(message.keys()),
                      'retrieved_source_count': len(response.get('sources') or []),
                      'marker_in_retrieved_sources': 'FAMILY-NFL-INFORMATION-20261029-MISMATCH-36' in json.dumps(response.get('sources') or []),
                      'usage': response.get('usage')}), flush=True)
    return 0 if all(checks.values()) else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as error:
        print(json.dumps({'status': 'NFL_INFORMATION_RECALL_INCOMPLETE',
                          'error_type': type(error).__name__}), flush=True)
        raise SystemExit(1)
