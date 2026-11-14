"""Small shared closeout renderer; enforces exports, never claims remote adoption.

This validates response structure and retained command content, not scientific
truth or arbitrary natural-language instructions. Research results are never
changed when a response fails validation. No UI actions or mode switches occur.
"""
from __future__ import annotations
from pathlib import Path
import hashlib
import json
import re

STATUSES = frozenset({'COMPLETED', 'PARTIAL', 'BLOCKED', 'MODE_HANDOFF'})
PLACEHOLDER = re.compile(r'\b(?:TODO|TBD|PLACEHOLDER)\b|<[^>]+>|\.{3}', re.I)

class IncompleteCloseout(ValueError):
    """The presentation is incomplete, not the underlying research."""

def _text(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or PLACEHOLDER.search(value):
        raise IncompleteCloseout(f'{label}: concrete non-placeholder text required')
    return value.strip()

def make_command(checkpoint: str, task: str, mode: str = 'Work') -> str:
    checkpoint, task, mode = (_text(v, k) for v,k in [(checkpoint,'checkpoint'),(task,'task'),(mode,'mode')])
    if task.lower() in {'next', 'copy', 'execute'}:
        raise IncompleteCloseout('Task must name work, not a button label')
    return ('EXECUTE — PROJECT FAMILY\n'
            f'CHECKPOINT: {checkpoint}\n'
            f'TASK: {task}\n'
            f'MODE: {mode} (recommendation; no automatic switch)\n'
            'CONSTRAINTS: Read the latest FAMILY_MODE_HANDOFF_START_HERE.md first; '
            'latest commander corrections govern. Preserve original losses, protected holdouts, '
            'approved graphics and independent controls. No screenshots or manual collection from SHAUN. '
            'No financial actions or invented evidence, approvals, prices or remote execution.\n'
            'RETURN: Actual results and tests, biggest blocker, one next action, recommended mode, '
            'and one complete copy-ready command. No new framework or unsupported success claims.')

def validate_command(command: str) -> str:
    command = _text(command, 'command')
    if '```' in command or len(command) < 100:
        raise IncompleteCloseout('Command must be complete plain text, not a label or nested fence')
    if not re.search(r'^(?:EXECUTE\b|PROJECT FAMILY\s*[—-]\s*EXECUTE\b)', command):
        raise IncompleteCloseout('Command must start with an execution instruction')
    if not re.search(r'^Checkpoint:\s*\S.+$', command, re.I | re.M):
        raise IncompleteCloseout('Exact checkpoint/source reference missing')
    if not re.search(r'^(?:Next task|Task):\s*\S.+$', command, re.I | re.M):
        raise IncompleteCloseout('Full next task missing')
    if not re.search(r'^(?:RETURN|Finish):\s*\S.+$', command, re.I | re.M):
        raise IncompleteCloseout('Required deliverable missing')
    if not re.search(r'preserve|protected|constraints', command, re.I):
        raise IncompleteCloseout('Preservation constraints missing')
    return command

def render_closeout(*, status: str, done: str, blocker: str, next_action: str,
                    mode: str, command: str) -> str:
    if status not in STATUSES:
        raise IncompleteCloseout('Unknown completion status')
    values = {k:_text(v,k) for k,v in [('done',done),('blocker',blocker),('next_action',next_action),('mode',mode)]}
    command=validate_command(command)
    text=(f'DONE — {status}\n{values["done"]}\n\n'
          f'BLOCKER — {values["blocker"]}\n\n'
          f'NEXT — {values["next_action"]}\n\n'
          f'MODE — {values["mode"]} (recommended; not switched automatically)\n\n'
          f'COPY —\n```text\n{command}\n```\n')
    validate_rendered(text,command)
    return text

def validate_rendered(text: str, expected_command: str) -> None:
    """Require exact, non-truncated command bytes, not just four keywords."""
    matches=re.findall(r'^COPY —\n```text\n(.*?)\n```\s*$', text, re.S|re.M)
    if len(matches)!=1 or matches[0]!=validate_command(expected_command):
        raise IncompleteCloseout('Copy block absent, duplicated, truncated or changed')
    for label in ['DONE —','BLOCKER —','NEXT —','MODE —']:
        if not re.search(r'^'+re.escape(label)+r'\s*\S',text,re.M):
            raise IncompleteCloseout('Missing '+label)

def write_receipt(path: Path, body: str, **closeout) -> dict:
    """Write response and separate validation receipt; preserve results on failure."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    result={'response_complete':False,'research_invalidated':False,
            'remote_chats_updated':False,'mode_switched':False}
    try:
        suffix=render_closeout(**closeout)
        result.update(response_complete=True,command_sha256=hashlib.sha256(closeout['command'].strip().encode()).hexdigest())
    except (IncompleteCloseout,TypeError) as exc:
        suffix='CLOSEOUT INCOMPLETE — '+str(exc)+'\nResearch results are retained unchanged.\n'
        result['error']=str(exc)
    path.write_text(body.rstrip()+'\n\n'+suffix,encoding='utf-8')
    path.with_suffix(path.suffix+'.closeout.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
