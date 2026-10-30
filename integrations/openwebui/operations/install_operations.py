"""Install the scoped FAMILY toolset and test real reads, calculations and writes."""
import base64
import copy
import csv
import io
import json
import os
import time
import uuid
from pathlib import Path
from urllib.request import Request, build_opener
from family_bridge import api, MODEL_ID, NoRedirect
from publish_snapshot import TARGET

ROOT=Path(__file__).parent
KEY=os.environ['OPEN_WEBUI_API_KEY']
GITHUB=os.environ['FAMILY_GITHUB_TOKEN']
REPO='shaunkramer80-sudo/Project-FAMILY'
TOOL='family_operations'


def gh(path, body=None, method=None):
    data=None if body is None else json.dumps(body).encode()
    request=Request('https://api.github.com/repos/'+REPO+path,data=data,method=method,headers={'Authorization':'Bearer '+GITHUB,'Accept':'application/vnd.github+json','Content-Type':'application/json','User-Agent':'Project-FAMILY-Operations-Installer/1.0'})
    with build_opener(NoRedirect()).open(request,timeout=30) as r:return json.load(r)


def backup(record):
    stamp=str(int(time.time()))+'-'+uuid.uuid4().hex[:6]
    # This is only the preset; no server connection keys or credential exports.
    path='integrations/openwebui/backups/preset-before-operations-'+stamp+'.json'
    gh('/contents/'+path,{'message':'Preserve FAMILY preset before tool upgrade','branch':'main','content':base64.b64encode(json.dumps(record).encode()).decode()},'PUT')
    print('PRESET_BACKUP',path,flush=True)


def tool_value(message, name):
    out=message.get('output',[])
    calls={x.get('call_id'):x for x in out if x.get('type')=='function_call'}
    for x in out:
        if x.get('type')!='function_call_output' or not calls.get(x.get('call_id'),{}).get('name','').endswith(name):continue
        values=x.get('output',[])
        if isinstance(values,str):values=[{'text':values}]
        for v in values:
            s=v.get('text','') if isinstance(v,dict) else str(v)
            try:
                obj=json.loads(s)
                if isinstance(obj,dict) and 'status' in obj:return obj
            except (ValueError,TypeError):pass
    raise AssertionError('No structured result from '+name)


def test_chat(title, question, max_seconds=100):
    stamp=int(time.time());uid=uuid.uuid4().hex;aid=uuid.uuid4().hex
    msgs=[{'id':uid,'role':'user','content':question,'parentId':None,'childrenIds':[aid],'timestamp':stamp}, {'id':aid,'role':'assistant','content':'','parentId':uid,'childrenIds':[],'model':MODEL_ID,'done':False,'timestamp':stamp}]
    c=api(TARGET,KEY,'/api/v1/chats/new',{'chat':{'title':title,'models':[MODEL_ID],'params':{},'history':{'messages':{m['id']:m for m in msgs},'currentId':aid},'messages':msgs,'timestamp':stamp*1000},'folder_id':None})
    chat_id=c['id']
    api(TARGET,KEY,'/api/chat/completions',{'model':MODEL_ID,'messages':[{'role':'user','content':question}],'stream':True,'chat_id':chat_id,'id':aid,'session_id':'family-ops-'+uuid.uuid4().hex,'tool_ids':[TOOL],'params':{'num_predict':1000,'num_ctx':32768,'think':'low','function_calling':'native'},'features':{'web_search':False,'code_interpreter':False},'background_tasks':{'title_generation':False,'tags_generation':False,'follow_up_generation':False}},timeout=30)
    deadline=time.time()+max_seconds;message={}
    while time.time()<deadline:
        state=api(TARGET,KEY,'/api/v1/chats/'+chat_id)
        message=state.get('chat',state).get('history',{}).get('messages',{}).get(aid,{})
        calls=[x for x in message.get('output',[]) if x.get('type')=='function_call']
        if message.get('done') or len(calls)>7:break
        time.sleep(2)
    if not message.get('done'):
        api(TARGET,KEY,'/api/tasks/chat/'+chat_id+'/stop',{})
        raise AssertionError('Bounded test stopped at time/call limit: '+title)
    print('TEST_CHAT',title,TARGET+'/c/'+chat_id,flush=True)
    print('CALLS',json.dumps([{'name':x.get('name'),'status':x.get('status')} for x in calls]),flush=True)
    print('ANSWER',message.get('content','')[:1700],flush=True)
    return message,chat_id


def main():
    old=api(TARGET,KEY,'/api/v1/models/export?ids='+MODEL_ID)[0]
    backup(old)
    source=(ROOT/'family_operations.py').read_text()
    listed=api(TARGET,KEY,'/api/v1/tools/list')
    existing=next((x for x in listed if x.get('id')==TOOL),None)
    form={'id':TOOL,'name':'FAMILY Operations','content':source,'meta':{'description':'Project files, verified calculations, live game context, real downloads and evidence-backed learning.'},'access_grants':[]}
    api(TARGET,KEY,'/api/v1/tools/id/'+TOOL+'/update' if existing else '/api/v1/tools/create',form,timeout=60)
    tool=api(TARGET,KEY,'/api/v1/tools/id/'+TOOL)
    assert tool['content']==source
    names=[x.get('name') for x in tool.get('specs',[])]
    assert all(x in names for x in ['read_project','save_report','analyze_csv','current_games','game_details','queue_research','record_lesson'])
    record=copy.deepcopy(old)
    record['params']['system']=(ROOT.parent/'OPERATIONS_PROMPT.md').read_text()
    record['meta']['toolIds']=[TOOL]
    api(TARGET,KEY,'/api/v1/models/import',{'models':[record]})
    after=api(TARGET,KEY,'/api/v1/models/export?ids='+MODEL_ID)[0]
    assert after['params']['system']==record['params']['system'] and after['meta']['toolIds']==[TOOL]
    assert after['meta'].get('knowledge')==old['meta'].get('knowledge')
    print('INSTALLED',json.dumps({'tool_specs':names,'system_chars':len(record['params']['system']),'knowledge_preserved':True}),flush=True)
    calculated,csv_chat=test_chat('FAMILY — CSV calculation and real download','Use analyze_csv on family_research/nfl_information_v1/phone_repair/SF_USAGE_TREND_2023_2024.csv, value_column next_game_receiving_yards, group_by season. Give the actual calculated counts and means plus its download link. Do not queue a research job or ask me questions.')
    calc=tool_value(calculated,'analyze_csv')
    assert calc['status']=='CALCULATED' and calc['total_rows']==46 and calc['selected_rows']==46
    assert sum(x['row_count'] for x in calc['results'])==46
    assert calc['artifact']['status']=='SAVED'
    url=calc['artifact']['download_url']
    assert url.startswith(TARGET+'/api/v1/files/')
    with build_opener(NoRedirect()).open(Request(url,headers={'x-api-key':KEY,'User-Agent':'Project-FAMILY-Operations-Installer/1.0'}),timeout=30) as r:
        rows=list(csv.DictReader(io.StringIO(r.read().decode())))
    assert len(rows)==2 and sum(int(x['row_count']) for x in rows)==46
    print('CSV_DOWNLOAD_VERIFIED',json.dumps(calc['artifact']),flush=True)
    current,live_chat=test_chat('FAMILY — complete live schedule','Use current_games for sport nba, date 20261030. State its exact game_count and provide its complete_schedule download link. Keep this response to three short lines; do not enumerate the games or give probabilities.')
    live=tool_value(current,'current_games')
    assert live['status']=='FETCHED' and live['sport']=='nba' and live['date']=='2026-10-30'
    assert live['game_count']==len(live['games']) and live['complete_schedule']['status']=='SAVED'
    assert str(live['game_count']) in current.get('content','') and live['complete_schedule']['download_url'] in current.get('content','')
    print('LIVE_SOURCE_VERIFIED',json.dumps({'games':len(live['games']),'source':live['source_url'],'fetched':live['fetched_at_utc']}),flush=True)
    lesson,learning_chat=test_chat('FAMILY — persistent lesson saved','Use record_lesson to save this candidate: title Missing routes stay unknown; lesson The captured SF CSV has empty snap_count, routes_run and first_quarter_targets columns. Keep these unknown; a season-average table cannot establish first-quarter usage. evidence_path family_research/nfl_information_v1/phone_repair/SF_USAGE_TREND_2023_2024.csv. Save it once, then give the saved path. Do not queue work.')
    saved=tool_value(lesson,'record_lesson')
    assert saved['status']=='CANDIDATE_SAVED' and saved['indexed']
    obj=gh('/contents/'+saved['path']+'?ref=main')
    assert json.loads(base64.b64decode(obj['content']))['status']=='CANDIDATE_REQUIRES_VERIFICATION'
    print('LEARNING_SAVE_VERIFIED',json.dumps(saved),flush=True)
    print('OPERATIONS_TESTS_PASSED',json.dumps({'csv_chat':TARGET+'/c/'+csv_chat,'live_chat':TARGET+'/c/'+live_chat,'learning_chat':TARGET+'/c/'+learning_chat}),flush=True)


if __name__=='__main__':main()
