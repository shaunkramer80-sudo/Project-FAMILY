"""FL325: explicit retain/replace/defer revisions within existing work blocks."""
import copy
from pathlib import Path
from .domain import digest
from .deadline_priorities import prioritize
from .shay_weekly_portfolio import allocate_week
from .exact_market_replay import read_seal,write_once


def decide(intake,impact,priorities,schedule,claims,evidence_root,classifications,choices):
    if prioritize(intake,impact,schedule,claims,evidence_root,classifications)!=priorities:
        raise ValueError('Current priority queue must reproduce')
    pages=impact['weekly_views'][1:];all_tasks={t['id']:t for p in pages for t in p['tasks']}
    if len(all_tasks)!=sum(len(p['tasks']) for p in pages):raise ValueError('Unique existing task IDs required')
    edits={x['task_id']:x for x in choices}
    if len(edits)!=len(choices) or set(edits)-set(all_tasks):raise ValueError('Duplicate or unknown task choice')
    output=[];decisions=[];carried=[];seen=set(all_tasks)
    for day in pages:
        for original in day['tasks']:
            edit=edits.get(original['id'],{'task_id':original['id'],'decision':'RETAIN','expected_task_sha256':digest(original),'reason':'Keep existing zero-cost internal block; no supported replacement specified','priority_ref':None})
            if edit['expected_task_sha256']!=digest(original):raise ValueError('Stale task choice')
            if not isinstance(edit['reason'],str) or not edit['reason'].strip():raise ValueError('Decision reason required')
            kind=edit['decision'];ref=edit.get('priority_ref')
            if kind not in {'RETAIN','REPLACE','DEFER'}:raise ValueError('Explicit retain/replace/defer required')
            if ref is not None and (type(ref)is not int or not 0<=ref<len(priorities['first_actions'])):raise ValueError('Invalid priority reference')
            if kind!='RETAIN' and ref is None:raise ValueError('Changed work requires a current priority reference')
            target=None
            if kind=='RETAIN':target={k:copy.deepcopy(v) for k,v in original.items() if k!='status'}
            elif kind=='REPLACE':
                target=copy.deepcopy(edit['replacement'])
                if target['id'] in seen:raise ValueError('Replacement needs unique task ID')
                seen.add(target['id'])
                if target['day']!=original['day'] or type(target['minutes'])is not int or not 1<=target['minutes']<=original['minutes']:raise ValueError('Replacement must fit the same existing block')
            if target is not None:
                if target['external_action'] is not False or target['cost_cents']!=0:raise ValueError('Only zero-cost internal planning tasks allowed')
                output.append(target)
            if kind!='RETAIN':carried.append({'task':copy.deepcopy(original),'displaced_minutes':original['minutes'],'reason':edit['reason'],'reschedule_at':None,'status':'DEFERRED_NOT_COMPLETED'})
            decisions.append({'task_id':original['id'],'title':original['title'],'day':original['day'],'decision':kind,'old_minutes':original['minutes'],'new_minutes':target['minutes'] if target else 0,'replacement':target,'reason':edit['reason'],'priority_ref':priorities['first_actions'][ref] if ref is not None else None,'status':'PROPOSED_NOT_HUMAN_EXECUTION'})
    capacities=[d['time_ceiling_minutes']-d['buffer_minutes'] for d in pages]
    result=allocate_week(pages[0]['date'],output,capacities)
    for old,new in zip(pages,result['days']):
        if new['used_minutes']+old['buffer_minutes']>old['time_ceiling_minutes']:raise ValueError('Protected buffer exceeded')
        if any(t['status']!='PLANNED_NOT_EXECUTED' for t in new['tasks']):raise ValueError('Replacement unexpectedly deferred or requires external action')
        new['protected_buffer_minutes']=old['buffer_minutes'];new['total_capacity_minutes']=old['time_ceiling_minutes'];new['remaining_unknowns']=copy.deepcopy(priorities['remaining_unknowns'])
    return {'schema':'family.schedule.choices.v1','intake_sha256':digest(intake),'impact_sha256':digest(impact),'priority_sha256':digest(priorities),'choices':decisions,'days':result['days'],
            'old_planned_minutes':sum(d['planned_minutes'] for d in pages),'new_planned_minutes':result['total_minutes'],
            'newly_displaced_original_work':carried,'newly_displaced_original_minutes':sum(x['displaced_minutes'] for x in carried),
            'parent_partial_deferrals':'Retained in the prior FL317 brief; not counted as new displacement',
            'remaining_unknowns':copy.deepcopy(priorities['remaining_unknowns']),
            'protected_reserve_cents':priorities['funding']['protected_reserve_cents'],'new_spending_authorized_cents':0,
            'original_schedule_modified':False,'calendar_changed':False,'actual_task_completion':False,'independent_reviews':0,'operational_release':False,'external_actions':0}


def record(root,run_id,intake,impact,priorities,schedule,claims,evidence_root,classifications,choices):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run ID required')
    p=Path(root)/run_id;i={'intake':intake,'impact':impact,'priorities':priorities,'schedule':schedule,'claims':claims,'classifications':classifications,'choices':choices}
    r=decide(intake,impact,priorities,schedule,claims,evidence_root,classifications,choices)
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=i:raise ValueError('Run immutable; use new ID')
        if read_seal(p/'RESULT.json')['body']!=r:raise ValueError('Replay differs')
        return r
    write_once(p/'INPUT.json',i);write_once(p/'RESULT.json',r);return r


def render_text(r):
    lines=['# SHAUN — Weekly retain / replace / defer choices','','Proposed work revision. Original schedule retained; no calendar or human completion changed.','',f"Planned internal work: **{r['old_planned_minutes']} → {r['new_planned_minutes']} minutes**. Buffers unchanged.",'','| Day | Choice | Work | Minutes |','|---|---|---|---:|']
    for c in r['choices']:
        day=r['days'][c['day']]['date'];title=c['replacement']['title'] if c['decision']=='REPLACE' else c['title']
        lines.append(f"| {day} | {c['decision']} | {title} | {c['old_minutes']} → {c['new_minutes']} |")
    lines+=['','## Why the plan changes','']
    for c in r['choices']:
        if c['decision']!='RETAIN':lines.append(f"- {c['title']}: {c['reason']} Priority: {c['priority_ref']}.")
    lines+=['',f"Displaced original work: **{r['newly_displaced_original_minutes']} minutes**, retained without a new deadline or completion claim. Earlier partial-task remainders remain in their original checkpoint.",'','## Daily limits','', '| Day | Planned | Buffer | Capacity |','|---|---:|---:|---:|']
    for d in r['days']:lines.append(f"| {d['date']} | {d['used_minutes']} | {d['protected_buffer_minutes']} | {d['total_capacity_minutes']} |")
    lines+=['','Cash, bills, reserve and checkout gaps remain open. Nothing has been paid, booked, moved or marked complete.','']
    return '\n'.join(lines)
