import os,json,base64,time,urllib.request,urllib.error
from family_bridge import api,MODEL_ID
from publish_snapshot import TARGET
REPO='shaunkramer80-sudo/Project-FAMILY'
def main():
    app=os.environ.get('OPEN_WEBUI_API_KEY','')
    token=os.environ.get('FAMILY_GITHUB_TOKEN','')
    if not app or not token: raise RuntimeError('Required repository secret is missing')
    def call(path,body=None): return api(TARGET,app,path,body,timeout=120)
    def gh(path,body=None):
        req=urllib.request.Request('https://api.github.com/repos/'+REPO+path,
            data=None if body is None else json.dumps(body).encode(),
            method=('GET' if body is None else ('PUT' if path.startswith('/contents/') else 'POST')),
            headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','User-Agent':'FAMILY-Connection-Installer','Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(req,timeout=30) as r: return json.load(r)
        except urllib.error.HTTPError as e: raise RuntimeError('GitHub request failed at '+path.split('?')[0]+': HTTP '+str(e.code)) from None
    info=gh('')
    if not info.get('private'): raise RuntimeError('Expected private Project-FAMILY repository')
    server={'url':'https://api.githubcopilot.com/mcp/','path':'','type':'mcp','auth_type':'bearer','key':token,
      'headers':{'X-MCP-Toolsets':'repos,pull_requests','X-MCP-Lockdown':'true'},
      'config':{'enable':True},'info':{'id':'family_github','name':'FAMILY GitHub'}}
    verified=call('/api/v1/configs/tool_servers/verify',server)
    specs=verified.get('specs') or []
    if not verified.get('status') or not specs: raise RuntimeError('GitHub MCP did not return working tools')
    configuration=call('/api/v1/configs/tool_servers')
    connections=configuration.get('TOOL_SERVER_CONNECTIONS') or []
    connections=[c for c in connections if (c.get('info') or {}).get('id')!='family_github']
    connections.append(server)
    call('/api/v1/configs/tool_servers',{'TOOL_SERVER_CONNECTIONS':connections})
    model=next(m for m in call('/api/v1/models/export?ids='+MODEL_ID) if m['id']==MODEL_ID)
    meta=model.setdefault('meta',{})
    meta['toolIds']=list(dict.fromkeys((meta.get('toolIds') or [])+['server:mcp:family_github']))
    instructions='GITHUB CONNECTION: Use the connected FAMILY GitHub tools for shaunkramer80-sudo/Project-FAMILY. Preserve existing work and make requested code changes on a separate branch. Read relevant files before edits, test changes, and report actual results. Never claim a tool action happened without a successful tool result. Do not modify secrets or expose credentials.\n'
    if not model['params'].get('system','').startswith('GITHUB CONNECTION:'):
        model['params']['system']=instructions+model['params'].get('system','')
    call('/api/v1/models/import',{'models':[model]})
    saved=call('/api/v1/models/export?ids='+MODEL_ID)[0]
    if 'server:mcp:family_github' not in saved['meta'].get('toolIds',[]): raise RuntimeError('Model connection was not saved')
    call('/api/models?refresh=true')
    branch='family-connection-check-'+str(int(time.time()))
    base=gh('/git/ref/heads/codex/family-phone-bridge-20261029')['object']['sha']
    gh('/git/refs',{'ref':'refs/heads/'+branch,'sha':base})
    path='integration-checks/GITHUB_CONNECTION.txt'
    content='FAMILY GitHub read/write connection verified. This is a disposable connection-test branch.\n'
    gh('/contents/'+path,{'message':'Verify authorized FAMILY GitHub connection','branch':branch,'content':base64.b64encode(content.encode()).decode()})
    read=gh('/contents/'+path+'?ref='+branch)
    if base64.b64decode(read['content']).decode()!=content: raise RuntimeError('Test file did not read back correctly')
    print(json.dumps({'status':'GITHUB_CONNECTED','repo':REPO,'private':True,'mcp_tools_verified':len(specs),'model_attached':True,'repository_read_write_verified':True,'test_branch':branch,'background_worker_installed':False}),flush=True)
if __name__=='__main__':
    try: main()
    except Exception as e:
        print(json.dumps({'status':'GITHUB_NOT_VERIFIED','error':str(e) if type(e) is RuntimeError else type(e).__name__}),flush=True)
        raise SystemExit(1)
