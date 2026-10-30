#!/usr/bin/env python3
"""One explicitly requested real reply check; no recurring inference."""
import json
import os
from family_bridge import api, MODEL_ID
from publish_snapshot import TARGET

response = api(TARGET, os.environ['OPEN_WEBUI_API_KEY'], '/api/chat/completions', {
    'model': MODEL_ID,
    'messages': [{'role': 'user', 'content':
        'According to your supplied PROJECT FAMILY context, reply only with the '
        'exact PROJECT FAMILY motto, followed by the uppercase name to put on '
        'documents. Do not call tools.'}],
    'stream': False,
    'max_tokens': 512,
    'params': {'num_predict': 512, 'reasoning_effort': 'low'},
    'background_tasks': {'title_generation': False, 'tags_generation': False,
                         'follow_up_generation': False},
}, timeout=90)
content = response.get('choices', [{}])[0].get('message', {}).get('content', '')
if not isinstance(content, str):
    content = ''
normalized = ' '.join(content.lower().split())
checks = {'motto': 'forget about me' in normalized and 'i love you' in normalized,
          'document_name': 'shaun' in normalized}
print(json.dumps({'status': 'REAL_REPLY_VERIFIED' if all(checks.values()) else 'REPLY_CHECK_FAILED',
                  'model': MODEL_ID, 'checks': checks,
                  'inference_calls': 1}, indent=2))
raise SystemExit(0 if all(checks.values()) else 1)
