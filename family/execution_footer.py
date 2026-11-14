"""Render every registered system and person without inventing execution."""
from pathlib import Path
import json


def execution_roster(receipt, registry):
    systems = {n['id']: n.get('label', n['id']) for n in registry['nodes']}
    systems.update({x.replace(' ', '_'): x for n in registry['nodes']
                    if n['id'] == 'INFRASTRUCTURE' for x in n.get('members', [])})
    systems.update(PROJECT_FAMILY='PROJECT FAMILY', COMMAND_CENTER='COMMAND CENTER', FORTRESS='FORTRESS')
    systems['HISTORICAL_WORKERS']='HISTORICAL WORKERS'
    person_nodes={'SHAUN','CLINT','SHAY','REILEY','NED','BILL','NOAH','BRANDON','NANDO','KELLAN','MYKENNA'}
    people = sorted({x for n in registry['nodes'] for x in n.get('members', [])
                     if x.replace(' ', '_') not in systems or x in person_nodes})
    checks = receipt.get('coverage', {})
    rows=[]
    for kind, items in [('SYSTEM', sorted(systems.items())), ('PERSON/ROLE', [(x,x) for x in people])]:
        for ident,label in items:
            check=checks.get(ident)
            proved=bool(check and check.get('status')=='EXECUTED' and check.get('stage') in
                        {s['name'] for s in receipt.get('stages',[]) if s.get('status')=='SUCCEEDED'})
            rows.append({'kind':kind,'id':ident,'label':label,'color':'GREEN' if proved else 'GRAY',
                         'status':check['detail'] if proved else 'No execution receipt',
                         'stage':check.get('stage') if proved else None})
    return rows


def render_footer(receipt, registry):
    rows=execution_roster(receipt,registry)
    lines=['PROJECT FAMILY — WHAT ACTUALLY RAN',
           'Scope: '+receipt['scope']+' | Run: '+receipt['run_id'],
           'GREEN = recorded software execution; not human approval or predictive validation.']
    for kind in ['SYSTEM','PERSON/ROLE']:
        lines.append(kind+'S:')
        lines.extend(r['label']+' — '+r['color']+' — '+r['status'] for r in rows if r['kind']==kind)
    lines.append('Receipt: '+receipt['receipt_path'])
    return '\n'.join(lines)+'\n'
