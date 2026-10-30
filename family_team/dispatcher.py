"""Finite FAMILY mission dispatcher. Separate role calls share a base model.

This coordinates the existing worker; it does not create human approvals,
statistical independence, or a security boundary between agent identities.
"""
import json
import os
from datetime import datetime, timezone
from family_worker.runner import GitHub, MAX_DAILY_JOBS, http, APP
from family_worker.budget import can_run, remaining, sprint_ids
from family_team.runtime import role_path, validate_role_context_paths


def validate_mission(mission):
    tasks=mission.get('tasks',[])
    if not 1 <= len(tasks) <= 6:
        raise ValueError('A mission needs one to six finite tasks')
    ids=[t['id'] for t in tasks]
    if len(set(ids))!=len(ids): raise ValueError('Duplicate task ID')
    known=set()
    for task in tasks:
        if not set(task.get('depends_on',[])) <= known:
            raise ValueError('Dependencies must reference earlier tasks; cycles and unknown dependencies are rejected')
        if task.get('mode') not in ('code','report') or not task.get('agent'):
            raise ValueError('Agent and valid mode are required')
        known.add(task['id'])
    return tasks


def next_stage(mission, receipts):
    tasks=validate_mission(mission)
    if any(receipts.get(t['job_id'],{}).get('status')=='running' for t in tasks): return None
    by_id={t['id']:t for t in tasks}
    for task in tasks:
        if task['job_id'] in receipts: continue
        deps=[receipts.get(by_id[d]['job_id'],{}) for d in task.get('depends_on',[])]
        if all(d.get('status')=='completed' for d in deps): return task
    return None


def mission_state(mission,receipts):
    tasks=validate_mission(mission)
    if any(receipts.get(t['job_id'],{}).get('status')=='failed' for t in tasks):return 'BLOCKED_ON_FAILED_STAGE'
    if all(receipts.get(t['job_id'],{}).get('status')=='completed' for t in tasks):return 'REVIEW_READY_NOT_RELEASED'
    if any(receipts.get(t['job_id'],{}).get('status')=='running' for t in tasks):return 'RUNNING'
    return 'QUEUED_OR_READY'


def make_job(mission,task,receipts):
    context=list(task.get('context_paths',[]))
    if task.get('role_id'):
        context.insert(0,role_path(task['role_id']))
    for dependency in task.get('depends_on',[]):
        previous=next(t for t in mission['tasks'] if t['id']==dependency)
        receipt=receipts[previous['job_id']]
        if receipt.get('status')!='completed':raise ValueError('Dependency not completed')
        names=task.get('dependency_files',{}).get(dependency,['README.md'])
        if any(name not in receipt.get('files',[]) for name in names):raise ValueError('Required dependency output missing')
        context += ['family_worker/projects/'+previous['job_id']+'/'+name for name in names]
    if len(context)>4:raise ValueError('At most four source files fit one task')
    validate_role_context_paths(task.get('role_id'),context)
    return {**{k:task[k] for k in ('role_id','max_requests','max_output_tokens') if k in task}, 'id':task['job_id'],'title':task['agent']+' — '+task['title'],
            'mode':task['mode'],'use_web':False,'context_paths':context,
            'task':'FAMILY AI ROLE: '+task['agent']+'. '+task['role_instruction']+'\n\nMISSION: '+mission['objective']+'\n\nASSIGNMENT: '+task['task']+'\n\nYou are a software role using the same local model as other roles. Only your supplied context is available. Do not claim human approval, independent model validation, live source access, or deployment. Preserve disagreements and missing data.'}


def publish_status(gh,states):
    key=os.environ.get('OPEN_WEBUI_API_KEY')
    if not key:return None
    lines=['# FAMILY — mission control','','Current build: preserve FAMILY intent, expand creative directions, challenge the work and return a concrete build order.','','| AI role | Status | Output |','|---|---|---|']
    for mission in states:
        for t in mission['tasks']:
            url=t.get('chat_url') or t.get('output_url')
            output='[Open result]('+url+')' if url else 'Pending'
            lines.append('| '+t['agent']+' | '+t['status']+' | '+output+' |')
    lines+=['','One existing GPU. Finite staged work; the new intent sprint permits one model call per stage. Failed stages block their dependents.','',
            'REILEY connects GENESIS and the TREE OF KNOWLEDGE. NED explores new directions from GENESIS. CLINT challenges and SHAY coordinates. [Full 40-role context roster](https://github.com/shaunkramer80-sudo/Project-FAMILY/blob/main/family_team/agents.json). A configured role is not a completed job.','',
            'Completed software and reports still require review. This is not a calibrated prediction engine or a production release.','',
            '[Read the primary review and corrections](https://github.com/shaunkramer80-sudo/Project-FAMILY/blob/main/family_team/PRIMARY_REVIEW.md)', '', 'Refresh this page for the latest recorded status. Use the normal FAMILY chat for new instructions.']
    content='\n'.join(lines)
    try: saved=json.loads(gh.read('family_team/chat.json'))
    except Exception: saved=None
    if saved:
        http(APP+'/api/v1/chats/'+saved['chat_id']+'/messages/mission-status',{'x-api-key':key},{'content':content})
    else:
        stamp=int(datetime.now(timezone.utc).timestamp())
        m={'id':'mission-status','parentId':None,'childrenIds':[],'role':'assistant','model':'shotime-family','content':content,'done':True,'timestamp':stamp}
        r=http(APP+'/api/v1/chats/new',{'x-api-key':key},{'chat':{'title':'FAMILY — MISSION CONTROL','models':['shotime-family'],'params':{},'history':{'messages':{'mission-status':m},'currentId':'mission-status'},'messages':[m],'timestamp':stamp*1000},'folder_id':None})
        saved={'chat_id':r['id'],'url':APP+'/c/'+r['id']}
        gh.put('family_team/chat.json',json.dumps(saved,indent=2),'Save FAMILY mission control link')
    return saved['url']


def run():
    gh=GitHub(os.environ['FAMILY_GITHUB_TOKEN'])
    control=json.loads(gh.read('family_worker/control.json'))
    if control.get('enabled') is not True:
        print('TEAM_PAUSED');return
    files=gh.listing('family_worker/receipts')
    receipts={}
    for f in files:
        if f.get('type')=='file' and f['name'].endswith('.json'):
            receipt=json.loads(gh.read(f['path']))
            receipts[receipt['id']]=receipt
    pending=[f for f in gh.listing('family_worker/queue') if f.get('type')=='file' and f['name'].endswith('.json') and f['name'][:-5] not in receipts]
    today=datetime.now(timezone.utc).date().isoformat()
    available=remaining(control,files,today)
    queued=[];states=[]
    for f in gh.listing('family_team/missions'):
        if f.get('type')!='file' or not f['name'].endswith('.json'):continue
        mission=json.loads(gh.read(f['path']))
        if not mission.get('enabled'):continue
        task=next_stage(mission,receipts)
        state=mission_state(mission,receipts)
        if task and not pending and can_run(control,files,task['job_id'],today):
            job=make_job(mission,task,receipts)
            gh.put('family_worker/queue/'+job['id']+'.json',json.dumps(job,indent=2),'Queue FAMILY team stage '+job['id'])
            queued.append(job['id']);pending.append({'name':job['id']+'.json'});available-=1
        states.append({'mission':mission['id'],'state':state,'tasks':[{'id':t['id'],'agent':t['agent'],'job_id':t['job_id'],'status':receipts.get(t['job_id'],{}).get('status','queued' if any(p['name']==t['job_id']+'.json' for p in pending) else 'waiting_for_dependency'),'output_url':receipts.get(t['job_id'],{}).get('output_url'),'chat_url':receipts.get(t['job_id'],{}).get('chat_url')} for t in mission['tasks']]})
    body=json.dumps({'missions':states,'daily_jobs_remaining':available,'limits':{'maximum_jobs_per_day':MAX_DAILY_JOBS+len(sprint_ids(control,today)),'ordinary_jobs_per_day':MAX_DAILY_JOBS,'date_scoped_sprint_jobs':len(sprint_ids(control,today)),'maximum_model_requests_per_job':2,'concurrent_gpu_jobs':1},'meaning':'REVIEW_READY is not production release or calibrated forecasting.'},indent=2)+'\n'
    try:previous=gh.read('family_team/STATUS.json')
    except Exception:previous=''
    if previous!=body:gh.put('family_team/STATUS.json',body,'Update finite FAMILY mission status')
    chat=publish_status(gh,states)
    print(json.dumps({'status':'DISPATCH_CHECKED','queued':queued,'missions':states,'chat_url':chat}),flush=True)


if __name__=='__main__':run()

