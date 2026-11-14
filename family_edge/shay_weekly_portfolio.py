"""FL25 extension: evidence-linked priorities and bounded weekly allocation.

Consumes the parallel FL25 cash engine and existing shared decision/revenue
interfaces. Estimates and proposed actions never become money or approvals.
"""
from pathlib import Path
from datetime import date, timedelta
import copy, hashlib, json
from .availability_guard import digest
from .domain import moment
from .breakthrough.intelligence import identity, json_native
from .dependency_scenarios import validate_graph, downstream
from .evidence_scenarios import EvidenceScenarios
from .exact_market_replay import write_once, read_seal
from .shay_weekly import assess, record, cents


def allocate_week(start_date, tasks, capacities):
    start = date.fromisoformat(start_date)
    if start.weekday() != 0 or len(capacities) != 7 or any(type(v) is not int or not 0 <= v <= 240 for v in capacities):
        raise ValueError('Monday start and seven bounded daily capacities required')
    days = [dict(date=str(start+timedelta(days=i)), capacity_minutes=v, used_minutes=0,
                 tasks=[], new_commitment_limit_cents=0) for i,v in enumerate(capacities)]
    seen = set()
    fields = {'id','day','minutes','cost_cents','external_action','title','priority','basis','depends_on'}
    for t in sorted(tasks, key=lambda t:(t['day'],t['priority'],t['id'])):
        if set(t) != fields or not json_native(t):
            raise ValueError('Exact finite planning-task schema required')
        identity(t['id'])
        if t['id'] in seen or type(t['day']) is not int or not 0 <= t['day'] <= 6:
            raise ValueError('Duplicate task or day outside the week')
        seen.add(t['id']); cents(t['cost_cents'])
        if type(t['minutes']) is not int or not 1 <= t['minutes'] <= 240 or type(t['external_action']) is not bool:
            raise ValueError('Explicit effort and action boundary required')
        if not t['basis'] or not t['depends_on']:
            raise ValueError('Effort assumptions and dependencies required')
        d = days[t['day']]
        status = 'PLANNED_NOT_EXECUTED'
        if t['external_action'] or t['cost_cents']:
            status = 'PREPARATION_ONLY_REQUIRES_SHAUN_AUTHORIZATION'
        if d['used_minutes'] + t['minutes'] > d['capacity_minutes']:
            status = 'DEFERRED_TIME_LIMIT'
        else:
            d['used_minutes'] += t['minutes']
        d['tasks'].append({**copy.deepcopy(t),'status':status})
    return dict(days=days,total_minutes=sum(d['used_minutes'] for d in days),
        capacity_status='PROPOSED_CEILINGS_NOT_CONFIRMED_AVAILABILITY',
        task_completion_claimed=False,essential_spending_limit_cents=None,
        new_business_commitment_limit_cents=0)


def rank_opportunities(rows, source_ids):
    fields={'id','rank','route','evidence_status','source_ids','time_to_cash','proposed_price_cents',
            'assumed_cost_low_cents','assumed_cost_high_cents','effort_minutes','fit','downside','condition'}
    seen=set();result=[]
    for row in rows:
        if set(row)!=fields or not json_native(row):
            raise ValueError('Exact finite opportunity schema required')
        identity(row['id'])
        if row['id'] in seen or type(row['rank']) is not int or row['rank']<1:
            raise ValueError('Unique opportunities and explicit ranks required')
        seen.add(row['id'])
        if not row['source_ids'] or not set(row['source_ids'])<=set(source_ids):
            raise ValueError('Opportunity must reference captured evidence')
        if row['evidence_status'] not in {'USER_REPORTED','PUBLIC_SIGNAL_UNCONFIRMED_OPEN','PROPOSED_SERVICE','VERIFIED_PLATFORM_TERMS'}:
            raise ValueError('Opportunity evidence cannot imply a qualified buyer')
        for k in ('proposed_price_cents','assumed_cost_low_cents','assumed_cost_high_cents'):
            if row[k] is not None:cents(row[k])
        if row['assumed_cost_low_cents'] is not None and row['assumed_cost_high_cents'] is not None and row['assumed_cost_low_cents']>row['assumed_cost_high_cents']:
            raise ValueError('Ordered cost assumptions required')
        if type(row['effort_minutes']) is not int or not 1<=row['effort_minutes']<=480:
            raise ValueError('Bounded effort assumption required')
        result.append({**copy.deepcopy(row),'buyer_qualified':False,'revenue_booked_cents':0,
            'price_status':'PLANNING_ASSUMPTION_NOT_ACCEPTED_QUOTE',
            'revenue_this_week_cents':None,'forecast_probability':None})
    return sorted(result,key=lambda r:(r['rank'],r['id']))


def execute_portfolio(repo,center,revenue_engine,root,request):
    fields={'id','case_id','as_of','financial_source_id','planning_source_id','source_ids',
            'revenue_case_ids','week_start_date','tasks','capacities','opportunities','dependencies','scenario_labels'}
    if set(request)!=fields or not json_native(request):
        raise ValueError('Exact finite portfolio request required')
    identity(request['id']);identity(request['case_id']);moment(request['as_of'])
    sources=EvidenceScenarios(repo);captured={};pins={}
    for sid in request['source_ids']:
        if sid in captured:raise ValueError('Duplicate portfolio source')
        packet,meta=sources.source(sid,request['as_of']);captured[sid]=packet;pins[sid]=meta['local_sha256']
    if captured.get(request['planning_source_id'])!={'request':request}:
        raise ValueError('Planning request must match captured assumptions exactly')
    financial=captured[request['financial_source_id']]
    if financial.get('schema')!='family.shay.weekly.v1':
        raise ValueError('Existing FL25 cash input required')
    if financial['as_of']!=request['as_of'] or moment(financial['week_start']).astimezone(__import__('zoneinfo').ZoneInfo('America/New_York')).date().isoformat()!=request['week_start_date']:
        raise ValueError('Cash assessment clock and planning week must match request')
    root_packet=center.cycle.read(request['case_id'],'ROOT')
    if root_packet['body']['lane']!='RETAINED_EVIDENCE_RESEARCH':
        raise ValueError('Recorded portfolio cannot consume synthetic case')
    if not set(request['source_ids'])<={e['id'] for e in root_packet['body']['evidence']}:
        raise ValueError('Every portfolio source must be present in central case')
    registry=center.registry;nodes={n['id']:n for n in registry['nodes']}
    if any(nodes[n]['parent']!='SHAY' for n in ('KELLAN','MYKENNA')):
        raise ValueError('Direct SHAY reporting must be preserved')
    graph=request['dependencies'];validate_graph(graph['nodes'],graph['recommendations'],[])
    known={n['id'] for n in graph['nodes']}
    if any(not set(t['depends_on'])<=known for t in request['tasks']):
        raise ValueError('Unknown task dependency')
    result=record(Path(root)/'cash_records',request['id'],financial)
    finance=assess(financial)
    if result['body']!=finance:raise ValueError('Retained cash result differs from current engine')
    plan=allocate_week(request['week_start_date'],request['tasks'],request['capacities'])
    ranked=rank_opportunities(request['opportunities'],captured)
    dashboards=[]
    for cid in request['revenue_case_ids']:
        d=revenue_engine.dashboard(cid)
        if d['lane']!='RECORDED':raise ValueError('Synthetic ledger cannot become recorded revenue')
        dashboards.append(d)
    scenario_labels=request['scenario_labels']
    if set(scenario_labels)!= {'CONSERVATIVE','BASE','UPSIDE'}:
        raise ValueError('Three explicit weekly scenario assumptions required')
    scenarios=[]
    for label in ('CONSERVATIVE','BASE','UPSIDE'):
        s=scenario_labels[label]
        if set(s)!={'income_cents','cost_cents','assumptions'} or not s['assumptions']:
            raise ValueError('Source-labelled scenario assumptions required')
        cents(s['income_cents']);cents(s['cost_cents'])
        scenarios.append(dict(scenario=label,**s,incremental_net_cents=s['income_cents']-s['cost_cents'],
            ending_headroom_cents=None if finance['planning_headroom_cents'] is None else finance['planning_headroom_cents']+s['income_cents']-s['cost_cents'],
            probability=None,classification='CONDITIONAL_ARITHMETIC_NOT_FORECAST',changes_current_cash=False))
    impl={n:hashlib.sha256(Path(__file__).with_name(n).read_bytes()).hexdigest()
          for n in ('shay_weekly_portfolio.py','shay_weekly.py','revenue.py','storage.py','inside_out.py','dependency_scenarios.py')}
    body=dict(schema='FAMILY_FL25_WEEKLY_PORTFOLIO_02',owner='SHAY',prepared_for='SHAUN',
        request_sha256=digest(request),case_root_sha256=root_packet['sha256'],source_sha256=pins,
        registry_sha256=digest(registry),implementation_sha256=impl,as_of=request['as_of'],
        finance=finance,weekly_plan=plan,ranked_opportunities=ranked,scenarios=scenarios,
        business_dashboards=dashboards,source_accesses=sources.accesses,
        financial_dependency_impact=downstream(graph['nodes'],['CASH']),
        controls=registry['release_controls'],independent_review='NOT_PERFORMED',
        operational_release=False,named_agent_execution=False,external_actions=0,
        automatic_payments=False,automatic_wagering=False)
    path=Path(root)/(request['id']+'.json')
    if path.exists():
        old=read_seal(path)
        if old['body']!=body:raise ValueError('Immutable plan or bound input changed')
        return old
    sealed=write_once(path,body)
    repo.append('genesis','fl25_portfolio','fl25-portfolio:'+request['id'],
                {'sha256':sealed['sha256'],'root_sha256':root_packet['sha256'],'operational_release':False},request['as_of'])
    return sealed
