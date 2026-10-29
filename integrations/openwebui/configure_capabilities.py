import json,os
from family_bridge import api,MODEL_ID
from publish_snapshot import TARGET
key=os.environ['OPEN_WEBUI_API_KEY']
def call(path,body=None):
    return api(TARGET,key,path,body,timeout=90)
def main():
    call('/api/v1/retrieval/config/update',{'web':{'ENABLE_WEB_SEARCH':True,'WEB_SEARCH_ENGINE':'duckduckgo','WEB_SEARCH_RESULT_COUNT':3,'WEB_SEARCH_CONCURRENT_REQUESTS':1}})
    cfg=call('/api/v1/configs/code_execution')
    cfg.update(ENABLE_CODE_EXECUTION=True,ENABLE_CODE_INTERPRETER=True)
    # Use the included browser sandbox, with no new server or paid service.
    cfg.update(CODE_EXECUTION_ENGINE='pyodide',CODE_INTERPRETER_ENGINE='pyodide')
    call('/api/v1/configs/code_execution',cfg)
    checked=call('/api/v1/configs/code_execution')
    assert checked['ENABLE_CODE_EXECUTION'] and checked['ENABLE_CODE_INTERPRETER']
    assert checked['CODE_INTERPRETER_ENGINE']=='pyodide'
    record=next(x for x in call('/api/v1/models/export?ids='+MODEL_ID) if x['id']==MODEL_ID)
    meta=record.setdefault('meta',{})
    caps=meta.get('capabilities') or {}
    caps.update(web_search=True,code_interpreter=True,builtin_tools=True,file_context=True)
    meta['capabilities']=caps
    meta['defaultFeatureIds']=list(dict.fromkeys((meta.get('defaultFeatureIds') or [])+['web_search','code_interpreter']))
    call('/api/v1/models/import',{'models':[record]})
    call('/api/models?refresh=true')
    saved=call('/api/v1/models/export?ids='+MODEL_ID)[0]
    assert all(saved['meta']['capabilities'].get(k) for k in ('web_search','code_interpreter'))
    results={'status':'CAPABILITIES_CONFIGURED','web_search_enabled':True,'browser_python_configured':True,'server_terminal_installed':False,'github_write_connected':False}
    try:
        search=call('/api/v1/retrieval/process/web/search',{'queries':['Open WebUI official documentation']})
        results['web_search_test_response_type']=type(search).__name__
        results['web_search_test_fields']=list(search.keys()) if isinstance(search,dict) else []
        results['web_search_status']=search.get('status')
        results['web_search_loaded_count']=search.get('loaded_count')
        results['web_search_items_count']=len(search.get('items') or [])
        results['web_search_test_nonempty']=bool(search.get('items') or search.get('loaded_count'))
    except Exception as e:
        results['web_search_test_error_type']=type(e).__name__
    for name in ('tool_servers','terminal_servers'):
        try:
            value=call('/api/v1/configs/'+name)
            results[name+'_configured_count']=len(value) if isinstance(value,list) else len(value.get('TOOL_SERVER_CONNECTIONS',value.get('TERMINAL_SERVER_CONNECTIONS',[])))
        except Exception as e: results[name+'_inspection_error']=type(e).__name__
    print(json.dumps(results))
if __name__=='__main__':
    try: main()
    except Exception as e:
        print(json.dumps({'status':'CAPABILITIES_NOT_VERIFIED','error_type':type(e).__name__,'message':str(e) if type(e) is RuntimeError else ''}))
        raise SystemExit(1)
