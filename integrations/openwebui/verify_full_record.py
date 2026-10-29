#!/usr/bin/env python3
"""One bounded recall check against the installed FAMILY record."""
import json
import os

from family_bridge import MODEL_ID, api
from publish_snapshot import TARGET


def main():
    response = api(TARGET, os.environ['OPEN_WEBUI_API_KEY'], '/api/chat/completions', {
        'model': MODEL_ID,
        'messages': [{'role': 'user', 'content': (
            'Setup verification: use your attached PROJECT FAMILY knowledge. '
            'Find the unique corpus receipt marker in 01_RECALL_AND_SOURCE_GUIDE.md. '
            'Reply with only three lines: the exact corpus receipt marker; the '
            'uppercase name to use on documents; and the exact FAMILY motto. '
            'If you cannot retrieve the marker, say UNKNOWN. Do not guess it.'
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
        'retrieved_unique_marker': 'FAMILY-FULL-RECORD-20261029-ROOTS-7C9D' in content,
        'document_name': 'shaun' in normalized,
        'motto': 'forget about me' in normalized and 'i love you' in normalized,
    }
    print(json.dumps({'status': 'FULL_RECORD_RECALL_VERIFIED' if all(checks.values())
                      else 'FULL_RECORD_RECALL_INCOMPLETE',
                      'checks': checks, 'completion_requests': 1,
                      'answer_characters': len(content),
                      'finish_reason': choice.get('finish_reason'),
                      'reasoning_characters': len(str(message.get('reasoning_content')
                                                       or message.get('reasoning') or '')),
                      'response_fields': sorted(response.keys()),
                      'message_fields': sorted(message.keys()),
                      'usage': response.get('usage')}), flush=True)
    return 0 if all(checks.values()) else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as error:
        print(json.dumps({'status': 'FULL_RECORD_RECALL_INCOMPLETE',
                          'error_type': type(error).__name__}), flush=True)
        raise SystemExit(1)
