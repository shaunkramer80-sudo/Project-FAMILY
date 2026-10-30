"""Compile evidence-linked FAMILY role contexts, never simulated execution."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SECRET = re.compile(r"(?:sk-[A-Za-z0-9]{24,}|github_pat_[A-Za-z0-9_]{15,}|ghp_[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)")


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def identities(registry):
    people = {}
    for node in registry['nodes']:
        for name in node.get('members', []):
            if name in people:
                raise ValueError('Ambiguous duplicate identity: ' + name)
            people[name] = {'name': name, 'node': node['id'], 'sector': node['sector'],
                            'reports_to': node.get('direct_reporting', [node.get('parent')]),
                            'assignment': node.get('role', node.get('label', node['id']))}
    for name in ('SHAUN', 'CLINT', 'SHAY'):
        people.setdefault(name, {'name':name,'node':name,'sector':name,
                                 'reports_to':[], 'assignment':'Command and coordination'})
    return people


def context_for(name, registry, intent, tasks):
    roster = identities(registry)
    if name not in roster:
        raise ValueError('Unknown FAMILY identity')
    person = roster[name]
    card = tasks.get(name, {})
    responsibility = card.get('task', person['assignment'])
    status = 'ASSIGNMENT_UNRESOLVED' if name in ('SCOUT','KELLAN','MYKENNA') else 'CONTEXT_READY'
    text = '\n'.join([
        '# FAMILY role context: ' + name, '', intent.rstrip(), '',
        '## This software role',
        'Identity: ' + name,
        'Established node: ' + person['node'],
        'Command sector: ' + person['sector'],
        'Reporting: ' + ', '.join(x for x in person['reports_to'] if x),
        'Work: ' + responsibility,
        'Context status: ' + status,
        'Do not invent personal memories, messages from a person or pet, or human approval.',
        'This context being written is not evidence that this role has executed.',
        'Read only your supplied evidence and record actual sources, results, failures and unknowns.',
        'For ORACLE, the other forecast branch output must not be included before both are frozen.',
        'Return a useful artifact with a concrete result; do not send Shaun a setup checklist.',
    ]) + '\n'
    if SECRET.search(text):
        raise ValueError('Credential-like data must not enter role memory')
    if len(text.encode()) > 12000:
        raise ValueError('Role memory exceeds the finite context budget')
    return text


def compile_contexts(root=ROOT):
    registry = json.loads((root/'organization_registry.json').read_text())
    intent = (root/'INTENT.md').read_text()
    tasks = json.loads((root/'role_tasks.json').read_text())
    roster = identities(registry)
    directory = root/'role_contexts'
    directory.mkdir(exist_ok=True)
    compiled = []
    for name in sorted(roster):
        filename = name.lower().replace(' ', '_') + '.md'
        body = context_for(name, registry, intent, tasks)
        (directory/filename).write_text(body)
        compiled.append({**roster[name], 'context_path':'family_team/role_contexts/'+filename,
                         'context_sha256':digest(body),
                         'assignment_status':'UNRESOLVED' if name in ('SCOUT','KELLAN','MYKENNA') else 'READY',
                         'execution_status':'NOT_CLAIMED_BY_CONTEXT_COMPILER'})
    result = {'schema':'FAMILY_ROLE_CONTEXTS_V2', 'base_model':'gpt-oss:20b',
              'meaning':'Versioned software role contexts, not people, omniscience or independent models.',
              'intent_sha256':digest(intent),
              'registry_sha256':digest((root/'organization_registry.json').read_text()),
              'roles':compiled, 'model_calls':0}
    (root/'agents.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


def validate_role_context_paths(role_id, paths):
    """A forecast branch may read its own packet, never the other blind branch."""
    if not role_id:
        return
    if not re.fullmatch(r'[a-z][a-z0-9_]{0,40}', role_id):
        raise ValueError('Invalid role identity')
    for path in paths:
        if path.startswith('family_team/role_contexts/') and path != 'family_team/role_contexts/'+role_id+'.md':
            raise ValueError('Another role context cannot replace this role')
        if role_id in ('vernon','jonny'):
            other = 'jonny' if role_id == 'vernon' else 'vernon'
            if other in path.lower():
                raise ValueError('Blind ORACLE branches cannot receive the peer output')


def role_path(role_id):
    validate_role_context_paths(role_id, [])
    return 'family_team/role_contexts/'+role_id+'.md'


if __name__ == '__main__':
    result=compile_contexts()
    print(json.dumps({'status':'CONTEXTS_COMPILED','roles':len(result['roles']), 'model_calls':0}))
