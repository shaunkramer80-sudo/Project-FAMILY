"""Execute retained historical research, original EDGE and RED TEAM, with receipts.

This route never selects future wagers or changes the preserved models. Historical
discovery and replay are labelled separately from prospective validation.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import gzip
import json

from family_edge.domain import canonical, digest, moment, now
from family_edge.edge_discovery import discover
from family_edge.red_team import challenge
from family_edge.storage import Repository
from .execution_footer import render_footer
from .mining import ARCHIVE_SHA256, replay


def file_hash(path):
    h=sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def ordering_bound(game):
    """Retrospective ordering only: never invent an authenticated kickoff time."""
    if game.get('start'):
        moment(game['start'])
        return game['start'],'SOURCE_START'
    day=game['date']
    if len(day)!=10:raise ValueError('ISO source date required for day-granular ordering')
    bound=day+'T00:00:00+00:00'
    moment(bound)
    return bound,'CONSERVATIVE_DAY_ORDER_NOT_VERIFIED_KICKOFF'


def verify_mining(directory):
    directory=Path(directory).resolve()
    receipt=json.loads((directory/'EXECUTION.json').read_text())
    required=['restore_inputs.py','score_study.py','verify_study.py']
    stages=receipt.get('stages',[])
    if receipt.get('archive_sha256')!=ARCHIVE_SHA256 or [s.get('script') for s in stages]!=required:
        raise ValueError('Original historical stages or archive identity changed')
    if any(s.get('exit_code')!=0 for s in stages):raise ValueError('Historical worker stage failed')
    if file_hash(directory/'MINING_REPORT.json')!=receipt.get('report_sha256'):
        raise ValueError('Historical report changed after execution')
    if receipt.get('network')!='DISABLED_FOR_REPLAY':raise ValueError('Replay network isolation not recorded')
    return receipt,json.loads((directory/'MINING_REPORT.json').read_text())


def historical_discovery(directory, output):
    """All eligible player/stat/season histories, original functions, no target leakage."""
    source=Path(directory)/'source'
    logs_path=source/'vault/NORMALIZED_PLAYER_LOGS.json'
    games_path=source/'vault/NORMALIZED_GAMES.json'
    logs=json.loads(logs_path.read_text());games={g['game_id']:g for g in json.loads(games_path.read_text())}
    groups=defaultdict(list)
    for index,r in enumerate(logs):
        if r['sport']=='NFL' and r['season']>=2025:raise ValueError('Protected NFL cohort')
        groups[(r['sport'],r['season'],r['player_id'],r['stat'])].append((index,r))
    counts=Counter();objections=Counter();exclusions=[];started=now()
    log_hash=file_hash(logs_path);game_hash=file_hash(games_path)
    with gzip.open(output,'wt',encoding='utf-8') as stream:
        for key,items in sorted(groups.items()):
            items.sort(key=lambda p:(ordering_bound(games[p[1]['game_id']])[0],p[1]['game_id']))
            index,target=items[-1];event=games[target['game_id']]
            cutoff,clock_kind=ordering_bound(event)
            prior=[(i,r) for i,r in items[:-1] if moment(r['available_at'])<moment(cutoff)]
            if len(prior)<4:
                exclusions.append({'group':key,'reason':'FEWER_THAN_FOUR_KNOWN_PRIOR_APPEARANCES','n':len(prior)})
                continue
            rows=[];starts={}
            def opponent(r):
                g=games[r['game_id']]
                if r['team'] not in [g['home'],g['away']]:raise ValueError('Player/team identity mismatch: '+r['game_id'])
                return g['away'] if r['team']==g['home'] else g['home']
            for i,r in prior:
                starts[r['game_id']]=ordering_bound(games[r['game_id']])[0]
                ref={'source_sha256':log_hash,'row':i}
                rows.append({'game_id':r['game_id'],'ended_at':r['available_at'],'value':r['value'],
                             'exposure':r.get('exposure'),'opponent_id':opponent(r),
                             'value_refs':[ref],'exposure_refs':[ref],'game_id_ref':ref,
                             'starts_at_ref':{'source_sha256':game_hash,'game_id':r['game_id']}})
            candidate={'event_id':target['game_id'],'starts_at':cutoff,'opponent_id':opponent(target)}
            edge=discover(rows,candidate,starts)
            signals=[{'pattern_id':h['id'],'training_ids':h['selected']['game_ids'],
                      'usable_after':started,'forward_eligible':False,
                      'counterexample_ids':h['counterexample_game_ids'],'q_exploratory':1,
                      'all_prospective':False} for h in edge['hypotheses']]
            red=challenge({'event':{'id':target['game_id']},'cutoff':cutoff,'missing':[]},signals)
            for o in red:objections[o['code']]+=1
            packet={'group':key,'candidate':candidate,'prior_n':len(rows),
                    'edge':edge,'red_team':red,'target_actual_not_used':True,
                    'ordering_clock':clock_kind,
                    'status':'RETROSPECTIVE_EXPLORATION_NOT_FORWARD_VALIDATION'}
            stream.write(json.dumps(packet,separators=(',',':'),allow_nan=False)+'\n')
            counts['histories']+=1;counts['hypotheses']+=len(signals);counts['red_team_objections']+=len(red)
    return {'started_at':started,'ended_at':now(),'groups':len(groups),**counts,
            'excluded_groups':len(exclusions),'exclusions':exclusions,'objection_codes':dict(objections),
            'source_log_sha256':log_hash,'source_games_sha256':game_hash,
            'artifact_sha256':file_hash(output),'artifact':str(output),
            'edge_function':'family_edge.edge_discovery.discover',
            'red_team_function':'family_edge.red_team.challenge',
            'numeric_forecast_adjustment':None,'prospective_validation':False}


def run_family(archive, output_root, store, *, verified_mining_run=None):
    run_id='FAMILY_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder=Path(output_root).resolve()/run_id;folder.mkdir(parents=True,exist_ok=False)
    receipt={'schema':1,'run_id':run_id,'scope':'HISTORICAL_REPLAY_AND_DISCOVERY',
             'started_at':now(),'status':'RUNNING','stages':[],'coverage':{},
             'future_selections':False,'betting_authorization':False,
             'receipt_path':str(folder/'EXECUTION.json')}
    def save():
        body=canonical(receipt)
        (folder/'EXECUTION.json').write_bytes(body+b'\n')
    save()
    try:
        if file_hash(archive)!=ARCHIVE_SHA256:raise ValueError('Original archive hash does not match')
        start=now()
        if verified_mining_run is None:
            result=replay(Path(archive),folder/'mining',Path(store));mining_dir=Path(result['run_directory'])
        else:mining_dir=Path(verified_mining_run).resolve()
        execution,report=verify_mining(mining_dir)
        receipt['stages'].append({'name':'ORIGINAL_WORKERS','status':'SUCCEEDED',
                                 'started_at':execution['stages'][0]['started_utc'],
                                 'ended_at':execution['stages'][-1]['ended_utc'],
                                 'reused_verified_stage':verified_mining_run is not None,
                                 'games':report['historical_games'],'frozen_packets':report['sealed_daily_packets'],
                                 'source_receipt':str(mining_dir/'EXECUTION.json'),
                                 'source_receipt_sha256':file_hash(mining_dir/'EXECUTION.json')})
        save()
        d=historical_discovery(mining_dir,folder/'EDGE_RED_TEAM.jsonl.gz')
        (folder/'DISCOVERY_SUMMARY.json').write_bytes(canonical(d)+b'\n')
        for name in ['EDGE','RED_TEAM']:
            receipt['stages'].append({'name':name,'status':'SUCCEEDED','started_at':d['started_at'],
                                     'ended_at':d['ended_at'],'histories':d['histories'],
                                     'artifact':d['artifact'],'artifact_sha256':d['artifact_sha256']})
        repo=Repository(store);repo.initialize()
        learning={'run_id':run_id,'source_report_sha256':file_hash(mining_dir/'MINING_REPORT.json'),
                  'discovery_sha256':d['artifact_sha256'],'recorded_at':now(),
                  'changes':['Restored original research modules and connected actual EDGE/RED TEAM execution.',
                             'Added one run command, durable receipts and exhaustive execution footer.'],
                  'historical_findings':report['comparisons'],
                  'do_not_infer':'Execution and historical associations do not establish next-game accuracy.',
                  'models_retuned':False,'all_failures_preserved':True}
        repo.append('patterns','execution_learning',run_id,learning,learning['recorded_at'])
        if repo.get('patterns',run_id)!=learning:raise ValueError('Learning record readback mismatch')
        (folder/'LEARNING.json').write_bytes(canonical(learning)+b'\n')
        receipt['stages'].append({'name':'LEARNING','status':'SUCCEEDED','ended_at':now(),
                                 'artifact':str(folder/'LEARNING.json'),'artifact_sha256':file_hash(folder/'LEARNING.json')})
        for ident,stage,detail in [('PROJECT_FAMILY','LEARNING','Historical workflow executed'),
                                 ('HISTORICAL_WORKERS','ORIGINAL_WORKERS','Original frozen workers replayed'),
                                 ('EDGE','EDGE','Original discovery function executed'),
                                 ('RED_TEAM','RED_TEAM','Original challenge function executed'),
                                 ('GENESIS','LEARNING','Learning saved and read back'),
                                 ('TREE_OF_KNOWLEDGE','LEARNING','Historical learning retained'),
                                 ('COMMAND_RECORDS','LEARNING','Execution receipts saved')]:
            receipt['coverage'][ident]={'status':'EXECUTED','stage':stage,'detail':detail}
        receipt.update(status='EXECUTED',ended_at=now(),historical_games=report['historical_games'],
                       frozen_packets=report['sealed_daily_packets'],discovery_histories=d['histories'],
                       hypotheses=d['hypotheses'],red_team_objections=d['red_team_objections'],
                       model_accuracy_validated=False)
        save()
        verify_receipt(folder/'EXECUTION.json')
    except Exception as exc:
        receipt.update(status='FAILED',ended_at=now(),error_type=type(exc).__name__,error=str(exc));save();raise
    registry=json.loads((Path(__file__).resolve().parents[1]/'family_edge/organization_registry.json').read_text())
    (folder/'EXECUTION_FOOTER.txt').write_text(render_footer(receipt,registry))
    return receipt


def verify_receipt(path):
    receipt=json.loads(Path(path).read_text())
    expected={'ORIGINAL_WORKERS','EDGE','RED_TEAM','LEARNING'}
    stages=receipt.get('stages',[])
    if receipt.get('status')!='EXECUTED' or len(stages)!=4 or {s.get('name') for s in stages}!=expected:
        raise ValueError('Required execution stages did not finish')
    for s in stages:
        if s.get('status')!='SUCCEEDED':raise ValueError('Failed execution stage')
        if 'artifact' in s and file_hash(s['artifact'])!=s['artifact_sha256']:
            raise ValueError('Execution artifact changed: '+s['name'])
        if 'source_receipt' in s:
            if file_hash(s['source_receipt'])!=s['source_receipt_sha256']:raise ValueError('Original receipt changed')
            verify_mining(Path(s['source_receipt']).parent)
    if receipt.get('future_selections') or receipt.get('betting_authorization'):
        raise ValueError('Historical research receipt mislabelled')
    return receipt
