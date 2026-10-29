"""Attach queue instructions without changing existing FAMILY tools or knowledge."""
import json
import os
from runner import APP, Failure, http

INSTRUCTIONS = '''FAMILY BACKGROUND WORKER:
You have a real queued worker in shaunkramer80-sudo/Project-FAMILY on branch main.
When SHOTIME asks for ongoing work, coding/research while away, or work with his
phone closed, use your connected GitHub tools to create a new file on main:
family_worker/queue/<unique-lowercase-id>.json
The file must contain JSON with id matching the filename, title, mode (code or
report), and task (10-8000 characters). Use a unique time-based ID. Include the
relevant context and acceptance requirements from this conversation/knowledge
in the task; the worker does not inherit this conversation automatically.
Code jobs create standard-library Python and real tests. Report jobs can use
configured web search; insist on dated sources for current factual claims.
The queue runs on new requests, and checks every15minutes as a fallback. Closing
the phone does not cancel queued work. GitHub schedules can be delayed.
Read family_worker/STATUS.md and matching receipts for actual progress/results.
Do not say finished until status=completed. Failed jobs are not automatically
retried; fix the request and create a new ID when the user wants another attempt.
Results are saved under family_worker/projects/<id> and delivered to a new
FAMILY WORKER chat when possible. Never fabricate tests or claim that generated
code was deployed into production. To pause, update family_worker/control.json
to {"enabled":false} on main and verify readback; to resume set true.
Limits: one job/run,8jobs/UTCday,2completion requests/job,7minute workflow timeout.
Never put credentials in task files. Preserve the user's existing project.
END FAMILY BACKGROUND WORKER.
'''

def main():
    key = os.environ.get('OPEN_WEBUI_API_KEY')
    if not key:
        raise Failure('Existing Open WebUI key is required')
    def call(path, body=None):
        return http(APP + path, {'x-api-key':key}, body, timeout=45)
    model = next(x for x in call('/api/v1/models/export?ids=shotime-family') if x['id']=='shotime-family')
    system = model.get('params', {}).get('system', '')
    if system.startswith('FAMILY BACKGROUND WORKER:'):
        system = system.split('END FAMILY BACKGROUND WORKER.\n', 1)[-1]
    model['params']['system'] = INSTRUCTIONS + '\n' + system
    call('/api/v1/models/import', {'models':[model]})
    saved = call('/api/v1/models/export?ids=shotime-family')[0]
    if not saved['params']['system'].startswith(INSTRUCTIONS):
        raise Failure('Worker instructions did not save')
    call('/api/models?refresh=true')
    print(json.dumps({'status':'CHAT_QUEUE_INSTRUCTIONS_INSTALLED', 'model':'shotime-family'}))

if __name__=='__main__':
    try:
        main()
    except Failure as exc:
        print(json.dumps({'status':'BLOCKED', 'error':str(exc)}))
        raise SystemExit(1)
