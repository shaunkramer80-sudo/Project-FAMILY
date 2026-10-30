"""Update only the existing FAMILY preset; read back and preserve its tools/history."""
import copy
import hashlib
import json
import os
from pathlib import Path
from family_worker.runner import APP, GitHub, http

MARKER='\n\nFAMILY CONTINUITY CONTEXT V2\n'
MODEL='shotime-family'
def run():
    gh=GitHub(os.environ['FAMILY_GITHUB_TOKEN'])
    key=os.environ['OPEN_WEBUI_API_KEY']
    headers={'x-api-key':key}
    value=http(APP+'/api/v1/models/export?ids='+MODEL,headers)
    models=value if isinstance(value,list) else value.get('models',value.get('data',[]))
    if len(models)!=1 or models[0].get('id')!=MODEL or models[0].get('base_model_id')!='gpt-oss:20b':
        raise ValueError('Expected existing dedicated FAMILY model; no other model changed')
    original=models[0]
    updated=copy.deepcopy(original)
    memory=Path(__file__).with_name('PHONE_CONTEXT.md').read_text()
    base=updated['params']['system'].split(MARKER,1)[0]
    updated['params']['system']=base+MARKER+memory.removeprefix('FAMILY CONTINUITY CONTEXT V2\n').lstrip()
    http(APP+'/api/v1/models/import',headers,{'models':[updated]})
    value=http(APP+'/api/v1/models/export?ids='+MODEL,headers)
    saved=(value if isinstance(value,list) else value.get('models',value.get('data',[])))[0]
    if saved['params']['system']!=updated['params']['system'] or saved.get('meta')!=original.get('meta'):
        raise ValueError('Preset readback differed; no success claimed')
    for k,v in original['params'].items():
        if k!='system' and saved['params'].get(k)!=v:
            raise ValueError('Unrelated model setting changed')
    receipt={'status':'SAVED_AND_READ_BACK','model':MODEL,'base_model':'gpt-oss:20b','model_calls':0,
             'system_sha256':hashlib.sha256(saved['params']['system'].encode()).hexdigest(),
             'knowledge_collections_preserved':len(saved.get('meta',{}).get('knowledge') or []),
             'tools_preserved':saved.get('meta',{}).get('toolIds',[]),
             'role_contexts':len(json.loads(Path(__file__).with_name('agents.json').read_text())['roles'])}
    gh.put('family_team/CONTINUITY_RECEIPT.json',json.dumps(receipt,indent=2)+'\n','Record FAMILY intent preset readback')
    print(json.dumps(receipt),flush=True)

if __name__=='__main__':run()
