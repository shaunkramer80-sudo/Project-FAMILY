"""EDGE -> RED TEAM -> Oracle scenario review, with source-bound observations.

Research-only bootstrap/workload sensitivities, not game-film viewing, fitted
coefficients, calibrated game simulation, or authorization to bet. Preserves
all claims and failures. Frozen forecasting engines are not modified.
"""
import hashlib,json,math,random,re
from datetime import timedelta
from statistics import mean,median
from pathlib import Path
from .domain import FamilyError,digest,finite,identifier,moment,now

ENGINE='ORACLE_EVIDENCE_SCENARIOS_B36_V1'
CLASSES={'SOURCE_CLAIM','SUPPORTED_ASSUMPTION','KNOWN_UNKNOWN','DISPUTED','NOT_APPLICABLE'}
STATS={'NFL':{'passing_yards','rushing_yards','receiving_yards','receptions','carries'},
       'CFB':{'total_points'},'NBA':{'points','assists','rebounds_total','three_pointers_made'},
       'NHL':{'shots_on_goal','goals','total_goals'}}
OBS={'game_id','ended_at','available_at','season','stage','value','exposure','opponent_id','value_refs','exposure_refs','game_id_ref','starts_at_ref'}
INPUT={'schema','candidate','observations','findings','baseline_source_id','plan'}
CANDIDATE={'id','event_id','league','starts_at','season','stage','subject_id','opponent_id','family','stat','side','line','period','overtime','line_status'}
FINDING={'id','topic','classification','stance','claim','source_ids','available_at','applicability'}


def pointer(obj,path):
    if not isinstance(path,str) or not path.startswith('/') or len(path)>1000:raise FamilyError('Explicit bounded JSON pointer required.')
    for token in path[1:].split('/'):
        token=token.replace('~1','/').replace('~0','~')
        obj=obj[int(token)] if isinstance(obj,list) else obj[token]
    return obj


def measured(raw,ref):
    if set(ref)!={'source_id','pointer','transform'}:raise FamilyError('Strict numeric measurement source reference required.')
    value=pointer(raw,ref['pointer']);method=ref['transform']
    if method=='number':
        if isinstance(value,bool):raise FamilyError('Boolean is not a measurement.')
        if isinstance(value,str):value=float(value.replace(',',''))
    elif method in ('fraction_numerator','fraction_denominator'):
        parts=re.fullmatch(r'(\d+)\s*[-/]\s*(\d+)',str(value))
        if not parts:raise FamilyError('Expected explicit completed/attempted measurement.')
        value=float(parts[1 if method=='fraction_numerator' else 2])
    else:raise FamilyError('Unsupported measurement transform; no guessed coefficient.')
    return finite(value,'source measurement')


def choose_cohorts(rows,candidate=None):
    """Declared selections use clocks, season or exposure, never outcome value."""
    ordered=sorted(rows,key=lambda r:(moment(r['ended_at']),r['game_id']))
    cohorts={'all_source_observations':ordered,'recent_three':ordered[-3:]}
    current=max(r['season'] for r in ordered);cohorts['latest_source_season']=[r for r in ordered if r['season']==current]
    exposed=[r for r in ordered if r['exposure'] is not None and r['exposure']>0]
    if len(exposed)>=3:
        target=mean(r['exposure'] for r in exposed[-3:])
        cohorts['comparable_recorded_role']=sorted(exposed,key=lambda r:(abs(r['exposure']-target),r['game_id']))[:max(3,math.ceil(len(exposed)/2))]
    if candidate:
        direct=[r for r in ordered if r['opponent_id']==candidate['opponent_id']]
        if len(direct)>=2:cohorts['recorded_team_head_to_head']=direct
    return cohorts


def simulate(rows,candidate,*,draws,seed,exposure=None):
    if type(draws)is not int or not 1000<=draws<=100000:raise FamilyError('At least 1,000 and at most 100,000 draws per scenario.')
    if type(seed)is not int or not 0<=seed<2**64:raise FamilyError('Bounded fixed seed required.')
    rng=random.Random(seed);values=[];win=push=loss=0
    for _ in range(draws):
        row=rows[rng.randrange(len(rows))];value=row['value']
        if exposure is not None:
            if row['exposure'] is None or row['exposure']<=0:raise FamilyError('Workload needs paired measured exposure.')
            scaled=value*exposure/row['exposure'];lo=math.floor(scaled)
            value=lo+(rng.random()<scaled-lo) # mean-preserving stochastic rounding
        values.append(value)
        if value==candidate['line']:push+=1
        elif (value>candidate['line'])==(candidate['side']=='over'):win+=1
        else:loss+=1
    values.sort();p=win/draws
    quant=lambda q:values[min(draws-1,max(0,math.ceil(q*draws)-1))]
    return dict(draws=draws,seed=seed,source_observations=len(rows),distinct_source_games=len({r['game_id']for r in rows}),
        simulated_mean=mean(values),simulated_median=median(values),range_p10_p90=[quant(.1),quant(.9)],
        win_count=win,push_count=push,loss_count=loss,win_probability=p,push_probability=push/draws,loss_probability=loss/draws,
        monte_carlo_standard_error_only=math.sqrt(p*(1-p)/draws),
        uncertainty_note='Monte Carlo error excludes source uncertainty, model bias and future role uncertainty. Draws are resamples, not additional observed games.',
        requested_exposure=exposure,simulation_sha256=digest(values))


class EvidenceScenarios:
    def __init__(self,repo):self.repo=repo;self.accesses=[]

    def source(self,sid,when):
        identifier(sid);s=self.repo.get('public','source:'+sid) or self.repo.get('genesis','source:'+sid)
        if not s:raise FamilyError('Captured source absent.')
        sha=s['local_sha256']
        if not isinstance(sha,str)or not re.fullmatch('[0-9a-f]{64}',sha):raise FamilyError('Invalid source digest.')
        path=self.repo.root/'raw'/sha
        if path.is_symlink()or not path.is_file()or path.stat().st_size>15000000:raise FamilyError('Original unavailable or oversized.')
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=sha:raise FamilyError('Captured original changed.')
        capture=moment(s['captured_at']);available=moment(s['public_available_at'])
        if available>capture or capture>moment(when):raise FamilyError('Source clocks inconsistent or future.')
        for parent in s.get('parent_originals',[]):
            original=self.repo.root/'raw'/parent['sha256']
            if not re.fullmatch('[0-9a-f]{64}',parent['sha256']) or original.is_symlink() or not original.is_file() or hashlib.sha256(original.read_bytes()).hexdigest()!=parent['sha256']:
                raise FamilyError('Derived observation parent original changed or missing.')
        self.accesses.append(dict(source_id=sid,sha256=sha,captured_at=s['captured_at']))
        return json.loads(raw),s

    def edge(self,source_id,when):
        packet,source=self.source(source_id,when)
        if set(packet)!=INPUT or packet['schema']!='family.edge.scenarios.v1':raise FamilyError('Strict EDGE scenario packet required; target results are not inputs.')
        c=packet['candidate']
        if set(c)!=CANDIDATE:raise FamilyError('Exact candidate scope required.')
        for key in ('id','event_id','subject_id','opponent_id'):identifier(c[key])
        if c['league']not in STATS or c['stat']not in STATS[c['league']]:raise FamilyError('Unsupported sport/stat scope.')
        if c['family']!=('game_total'if c['league']=='CFB'else'player_prop')or c['side']not in ('over','under')or c['period']!='full_game':raise FamilyError('Supported full-game prop/college-total scope required; no college player props.')
        if c['stage']not in ('regular-season','preseason','playoffs')or type(c['season'])is not int:raise FamilyError('Explicit season/stage required.')
        if c['line_status']not in ('SOURCE_QUOTED_THRESHOLD_ONLY','RESEARCH_THRESHOLD_NOT_QUOTED'):raise FamilyError('Declare whether threshold was actually quoted.')
        finite(c['line'],'line')
        if moment(when)>=moment(c['starts_at'])-timedelta(minutes=60):raise FamilyError('Pregame cutoff passed; no backdating or target outcomes.')
        if moment(when)-moment(source['captured_at'])>timedelta(minutes=60):raise FamilyError('Current EDGE envelope stale; historical observations alone do not expire.')
        plan=packet['plan']
        if set(plan)!={'draws_per_scenario','seed','selection_protocol'}or plan['selection_protocol']!='ALL_RECENT_SEASON_ROLE_AND_WORKLOAD_V1':raise FamilyError('Freeze the supported selection protocol before simulation.')
        if type(plan['draws_per_scenario'])is not int or not 1000<=plan['draws_per_scenario']<=100000 or type(plan['seed'])is not int or not 0<=plan['seed']<2**64:raise FamilyError('Fixed seed and >=1,000 draws required.')
        if not isinstance(packet['observations'],list)or not 1<=len(packet['observations'])<=100000:raise FamilyError('Bounded observed history required.')
        valid=[];retained=[];seen={};cache={}
        def values(refs):
            if not isinstance(refs,list)or not 1<=len(refs)<=2:raise FamilyError('One or two additive source measurements required.')
            total=0.
            for ref in refs:
                sid=ref['source_id']
                if sid not in cache:cache[sid]=self.source(sid,when)
                raw,meta=cache[sid]
                total+=measured(raw,ref)
            return total
        for i,row in enumerate(packet['observations']):
            try:
                if set(row)!=OBS:raise FamilyError('Unknown observation fields; outcomes/grades are forbidden extras.')
                if row['game_id']==c['event_id']:raise FamilyError('Target game is never a prior observation.')
                if row['stage']!=c['stage']:raise FamilyError('Different stage retained as a separate unresolved cohort.')
                if type(row['season'])is not int or row['season']>c['season']:raise FamilyError('Invalid source season.')
                if c['league']=='NFL' and (row['season']==2020 or (row['season']>=2025 and row['season']!=c['season'])):raise FamilyError('Protected NFL archived season is not opened by this route.')
                if c['league']=='CFB'and row['season']>=2026 and row['season']!=c['season']:raise FamilyError('Protected college archived season retained.')
                end,available=moment(row['ended_at']),moment(row['available_at'])
                if not end<=available<=moment(when)or end>=moment(c['starts_at']):raise FamilyError('Unfinished/future/unavailable measurement.')
                identity=row['game_id_ref'];date_ref=row['starts_at_ref']
                for ref in (identity,date_ref):
                    if set(ref)!={'source_id','pointer'}:raise FamilyError('Strict game/date identity reference required.')
                    if ref['source_id']not in cache:cache[ref['source_id']]=self.source(ref['source_id'],when)
                original=cache[identity['source_id']][0]
                if str(pointer(original,identity['pointer']))!=row['game_id']:raise FamilyError('Declared game identity differs from original source.')
                date_original=cache[date_ref['source_id']][0];source_start=moment(pointer(date_original,date_ref['pointer']))
                if date_ref['source_id']!=identity['source_id'] or not source_start<end:raise FamilyError('Source game date does not precede end boundary.')
                inferred_season=(source_start.year+1 if source_start.month>=7 else source_start.year) if c['league']in ('NBA','NHL') else (source_start.year-1 if source_start.month<=3 else source_start.year)
                if row['season']!=inferred_season:raise FamilyError('Declared season differs from source game calendar; protected seasons cannot be relabelled.')
                ancestor=identity['pointer'].rsplit('/',1)[0]+'/'
                if any(ref['source_id']!=identity['source_id']or not ref['pointer'].startswith(ancestor) for ref in row['value_refs']+row['exposure_refs']):raise FamilyError('Measurement belongs to another source/game object.')
                value=finite(row['value'],'observed value')
                if not math.isclose(values(row['value_refs']),value,abs_tol=1e-8):raise FamilyError('Declared value differs from captured source locations.')
                if row['exposure']is None:
                    if row['exposure_refs']:raise FamilyError('Exposure references disagree with missing value.')
                elif row['exposure']<=0 or not math.isclose(values(row['exposure_refs']),finite(row['exposure'],'exposure'),abs_tol=1e-8):raise FamilyError('Exposure must match positive captured measurement.')
                if abs(value)>10000:raise FamilyError('Extreme measurement requires a separate model.')
                # Conflicting versions quarantine the game rather than inflate n.
                gid=row['game_id']
                if gid in seen:
                    equivalent=seen[gid] is not None and all(row[k]==seen[gid][k] for k in ('value','exposure','ended_at','season','stage'))
                    if not equivalent:
                        valid=[r for r in valid if r['game_id']!=gid];seen[gid]=None
                        raise FamilyError('Conflicting duplicate game; both versions retained outside denominator.')
                    retained.append(dict(row=row,reason='Duplicate does not multiply evidence.',candidate_retained=True));continue
                seen[gid]=row;valid.append(row)
            except (FamilyError,KeyError,TypeError,ValueError)as exc:retained.append(dict(source_row=i,row=row,reason=str(exc),candidate_retained=True))
        findings=[]
        if not isinstance(packet['findings'],list)or len(packet['findings'])>300:raise FamilyError('Bounded explicit findings list required.')
        for finding in packet['findings']:
            try:
                if set(finding)!=FINDING or finding['classification']not in CLASSES or finding['stance']not in ('SUPPORT','COUNTER','NEUTRAL'):raise FamilyError('Strict classified support/counter finding required; no implicit coefficients.')
                if not finding['claim']or not finding['applicability']:raise FamilyError('Claim and applicability required.')
                if moment(finding['available_at'])>moment(when):raise FamilyError('Future claim knowledge.')
                if finding['topic']in ('ROLE','CONTEXT','INJURY','SOCIAL','TRAVEL','WORKLOAD') and moment(when)-moment(finding['available_at'])>timedelta(minutes=60):raise FamilyError('Current context claim is stale; retain disputed pending refresh.')
                for sid in finding['source_ids']:self.source(sid,when)
                if finding['classification']in ('SOURCE_CLAIM','SUPPORTED_ASSUMPTION','DISPUTED')and not finding['source_ids']:raise FamilyError('Evidentiary claim requires captured source; use KNOWN_UNKNOWN otherwise.')
                findings.append(dict(finding,numeric_effect='NO_UNVALIDATED_COEFFICIENT_APPLIED'))
            except (FamilyError,KeyError,TypeError,ValueError)as exc:findings.append(dict(original=finding,classification='DISPUTED',reason=str(exc),numeric_effect='NONE',candidate_retained=True))
        edge=dict(engine='EDGE_SCENARIO_HANDOFF_V1',candidate=c,source_id=source_id,source_sha256=source['local_sha256'],issued_at=when,
                  observations=valid,retained=retained,findings=findings,plan=plan,baseline_source_id=packet['baseline_source_id'],
                  comparable_definition='Nearest recorded exposure to recent-three mean within the same subject/stage; no unmeasured opponent archetype is inferred.',
                  evidence_scope='All source-supplied history retained; coverage is not automatically complete career history.')
        edge['seal_hash']=digest(edge);return edge

    def redteam(self,edge,when):
        c=edge['candidate'];rows=edge['observations'];challenges=[]
        def add(code,claim,status='OPEN',source_ids=None):challenges.append(dict(code=code,claim=claim,status=status,source_ids=source_ids or [],numeric_effect='NO_FITTED_ADJUSTMENT'))
        if not edge['baseline_source_id']:add('FROZEN_BASELINE_ABSENT','This review resamples source evidence; no frozen pattern forecast is silently substituted or claimed.')
        if len(rows)<20:add('SPARSE_HISTORY','Observed games are fewer than 20; simulation count cannot replace evidence.')
        if any(r['season']!=c['season']for r in rows):add('SEASON_TRANSFER','Older seasons form a separate sensitivity; role stability is unproven.')
        if c['stage']=='preseason':add('PRESEASON_WORKLOAD','Regular roles cannot be assumed; preseason observations and workloads remain uncertain.')
        if not rows or any(r['exposure']is None for r in rows):add('ROLE_EXPOSURE_UNKNOWN','Some measured opportunities are missing; do not fabricate comparable-role or workload scenarios.')
        add('APPEARANCE_AND_ROLE_UNCONFIRMED','Source history does not confirm participation or target workload.')
        add('SOCIAL_CONTEXT_NOT_VALIDATED','Social/fan claims need current corroboration; no sentiment coefficient is installed.')
        add('OPPONENT_ARCHETYPE_COVERAGE','Recorded-role similarity and team head-to-head are not proof of the same opposing player or defensive scheme.')
        add('FILM_NOT_VIEWED','No authorized timecoded film analysis was supplied; simulations are not footage review.')
        add('CAREER_COVERAGE_LIMITS','All supplied history is used, but protected-season gaps and missing player matchups prevent a complete-career claim.')
        add('CALIBRATION_UNPROVEN','Scenario resampling is an unvalidated research model, not a calibrated probability.')
        if c['line_status']=='RESEARCH_THRESHOLD_NOT_QUOTED':add('MARKET_NOT_PRICED','Research threshold is not a quoted two-sided market; no value claim.')
        if c['overtime']=='UNKNOWN':add('SETTLEMENT_UNKNOWN','Overtime/settlement must match the actual market contract.')
        for finding in edge['findings']:
            if finding.get('stance')=='COUNTER' or finding.get('classification')in ('DISPUTED','KNOWN_UNKNOWN'):
                add('COUNTEREVIDENCE:'+finding.get('id','UNRESOLVED'),finding.get('claim')or finding.get('reason','Unresolved claim'),source_ids=finding.get('source_ids',[]))
        if edge['retained']:add('RETAINED_OBSERVATION_CONFLICTS','Excluded/conflicting observations remain available for investigation.')
        result=dict(engine='RED_TEAM_SCENARIO_CHALLENGE_V1',candidate_id=c['id'],edge_seal=edge['seal_hash'],issued_at=when,challenges=challenges,
                    independent_agent_review=False,human_review_claimed=False,mode='DETERMINISTIC_CODE_CHECKS_AND_RETAINED_COUNTEREVIDENCE')
        result['seal_hash']=digest(result);return result

    def oracle(self,edge,red,when):
        for packet in (edge,red):
            body=dict(packet);seal=body.pop('seal_hash',None)
            if digest(body)!=seal:raise FamilyError('Handoff seal changed.')
        if red['edge_seal']!=edge['seal_hash']:raise FamilyError('RED TEAM challenges a different EDGE packet.')
        c=edge['candidate'];rows=edge['observations'];plan=edge['plan'];scenarios=[];baseline=None
        if edge['baseline_source_id']:
            baseline,meta=self.source(edge['baseline_source_id'],when);body=dict(baseline);seal=body.pop('seal_hash',None)
            if digest(body)!=seal or baseline.get('status')!='PERFORMANCE_SEALED' or baseline.get('event_id')!=c['event_id']or baseline.get('candidate_id')!=c['id']:raise FamilyError('Frozen baseline seal/candidate identity mismatch.')
            if baseline.get('league')!=c['league'] or moment(baseline.get('starts_at'))!=moment(c['starts_at']):raise FamilyError('Baseline sport/time contract mismatch.')
            bf=baseline['forecast']
            if c['family']=='player_prop' and (bf.get('kind')!='PLAYER_PERFORMANCE' or bf.get('participant')!=c['subject_id'] or bf.get('stat')!=c['stat']):raise FamilyError('Baseline player/stat contract mismatch.')
            if c['family']=='game_total' and bf.get('kind')!='COLLEGE_GAME_PERFORMANCE':raise FamilyError('Baseline game-total scope mismatch.')
            if moment(baseline['issued_at'])>moment(when):raise FamilyError('Future baseline.')
        if len(rows)>=2:
            cohorts=choose_cohorts(rows,c)
            for label,cohort in cohorts.items():
                seed=(plan['seed']+int(digest(dict(candidate=c['id'],scenario=label))[:16],16))%2**64
                scenarios.append(dict(id=label,selection_game_ids=[r['game_id']for r in cohort],method='EMPIRICAL_OBSERVATION_BOOTSTRAP',**simulate(cohort,c,draws=plan['draws_per_scenario'],seed=seed)))
            exposed=[r for r in sorted(rows,key=lambda r:(moment(r['ended_at']),r['game_id']))if r['exposure']is not None and r['exposure']>0]
            if len(exposed)>=3:
                recent=[r['exposure']for r in exposed[-3:]]
                for label,exposure in (('workload_low',min(recent)),('workload_central',mean(recent)),('workload_high',max(recent))):
                    seed=(plan['seed']+int(digest(dict(candidate=c['id'],scenario=label))[:16],16))%2**64
                    scenarios.append(dict(id=label,selection_game_ids=[r['game_id']for r in exposed],method='PAIRED_RATE_WORKLOAD_SENSITIVITY_UNVALIDATED',**simulate(exposed,c,draws=plan['draws_per_scenario'],seed=seed,exposure=exposure)))
        baseline_comparison=None
        if baseline:
            from .oracle_gems import distribution,probabilities
            f=baseline['forecast']
            projection=f['projection'] if f['kind']=='PLAYER_PERFORMANCE' else f['separate_total_pattern_projection']
            p=probabilities(distribution(projection),c['line'],c['side'])
            baseline_comparison=dict(point_projection=projection['point_projection'],probabilities=p,
                scenario_minus_baseline_win={s['id']:s['win_probability']-p['win']for s in scenarios},
                baseline_stale=moment(when)-moment(baseline['issued_at'])>timedelta(minutes=60),
                interpretation='Descriptive disagreement, not a validated correction or selected preferred outcome.')
        result=dict(engine=ENGINE,candidate=c,issued_at=when,status='SCENARIO_RESEARCH_COMPLETE'if scenarios else 'INVESTIGATION_INPUTS_INSUFFICIENT',
                    candidate_retained=True,edge_seal=edge['seal_hash'],redteam_seal=red['seal_hash'],
                    consumed_support_finding_ids=[f['id']for f in edge['findings']if f.get('stance')=='SUPPORT'],
                    consumed_counter_challenge_codes=[r['code']for r in red['challenges']],
                    baseline_seal=baseline['seal_hash']if baseline else None,baseline_modified=False,baseline_comparison=baseline_comparison,
                    scenarios=scenarios,total_simulations=sum(s['draws']for s in scenarios),
                    scenario_win_range=[min(s['win_probability']for s in scenarios),max(s['win_probability']for s in scenarios)]if scenarios else None,
                    scenario_weights='NONE: separate sensitivities; never choose a preferred outcome or invent a blend.',
                    numeric_inputs_used=['CAPTURED_OBSERVATION_VALUES','PAIRED_MEASURED_EXPOSURE']if scenarios else [],
                    qualitative_findings_used='DISCLOSED_AND_CHALLENGED; no numerical coefficient inferred.',
                    film_status='NO_FOOTAGE_VIEWED',calibrated=False,grade=None,independent_review=False,actionable=False,fortress='HOLD',vault='NO_PROMOTION')
        result['seal_hash']=digest(result);return result

    def run(self,request):
        if set(request)!={'id','source_id'}:raise FamilyError('Scenario review accepts captured source identifiers, not a desired outcome.')
        identifier(request['id']);key='oracle-scenario-review:'+request['id'];old=self.repo.get('predictions',key)
        if old:
            body=dict(old);seal=body.pop('seal_hash',None)
            if digest(body)!=seal or old['request_hash']!=digest(request):raise FamilyError('Immutable review request changed.')
            return old
        when=now();self.accesses=[]
        try:
            edge=self.edge(request['source_id'],when);red=self.redteam(edge,when)
            self.repo.append('genesis','edge_scenario_handoff','edge-scenario:'+request['id'],edge,when,edge['candidate']['event_id'])
            self.repo.append('cases','redteam_scenario_challenge','redteam-scenario:'+request['id'],red,when,edge['candidate']['event_id'])
            film=dict(candidate_id=edge['candidate']['id'],event_id=edge['candidate']['event_id'],created_at=when,
                      status='NEEDS_AUTHORIZED_TIMECODED_FOOTAGE',frames_reviewed=0,
                      questions=['Recorded role and opportunity versus assumption','Opponent scheme and comparable encounters','Counterexamples and failed patterns'],
                      simulation_is_not_film=True)
            self.repo.append('film','scenario_film_queue','scenario-film:'+request['id'],film,when,edge['candidate']['event_id'])
            oracle=self.oracle(edge,red,when)
            result=dict(id=request['id'],request_hash=digest(request),issued_at=when,edge=edge,redteam=red,oracle=oracle)
        except (FamilyError,KeyError,TypeError,ValueError)as exc:
            result=dict(id=request['id'],request_hash=digest(request),issued_at=when,status='INVESTIGATION',reason=str(exc),candidate_retained=True)
        result.update(source_access_receipts=self.accesses,implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),outcomes_compartment_read=False)
        result['seal_hash']=digest(result)
        return self.repo.append('predictions','oracle_scenario_review',key,result,when)
