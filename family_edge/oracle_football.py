"""Market-aware ORACLE forecasting: NFL props and college game bets.

Forward-only public summary packets feed existing frozen research coefficients.
This path never trains, replays protected seasons, reads outcome stores, or
claims that an estimate is calibrated or a pick approved for release.
"""
from datetime import timedelta
import hashlib,json,math
from pathlib import Path

from .domain import FamilyError,digest,finite,identifier,moment,now,stamp
from .pick_research import PickResearch

ENGINE='ORACLE_FOOTBALL_V1'
ROOT=Path(__file__).resolve().parent.parent
PINNED={'NFL':'1aa2efb19f44c142da5191db053f482e1094d3f8b32e2d3c29695e080eab110b',
        'CFB':'a4d87d50a864c91bdfb87836743bc56c3cfd7b1bae156611384b08d3939eaab3'}
NFL_STATS={'passing_yards','completions','attempts','passing_tds','rushing_yards','carries','rushing_tds',
           'receiving_yards','receptions','receiving_tds','rush_rec_yards','rush_rec_tds'}
NFL_FEATURES={'recent3_opportunity','previous3_opportunity','range3_opportunity','source_week_gap','opponent_allowance_ratio',
              'recent3_opportunity_share','previous3_opportunity_share'}
CFB_FEATURES={'home_elo','away_elo','neutral_site','home6_points_for','home6_points_against','away6_points_for','away6_points_against',
 'home_margin_recent3','home_margin_previous3','away_margin_recent3','away_margin_previous3','home_source_gap_days','away_source_gap_days'}
HISTORY_KEYS={'observations','over_hits','pushes','unknown','reported_nonparticipation','stat','line'}
PACKET_KEYS={'schema','data_use','candidate_id','event_id','league','season','stage','as_of','history_latest_at','market_identity','history','features'}


def canonical_market(candidate):
    m=candidate.get('market_identity')
    if not isinstance(m,dict):raise FamilyError('Exact market identity is missing.')
    required={'family','participant','stat','side','line','period','overtime','jurisdiction'}
    if set(m)!=required:raise FamilyError('Market identity requires exact family/participant/stat/side/line/period/overtime/jurisdiction fields.')
    if m['period']!='full_game':raise FamilyError('Only full-game contracts are implemented; retain partial-game market for investigation.')
    league=candidate['league'];family=m['family']
    if league=='NFL':
        if candidate['market_type']!='player_prop' or family!='player_prop' or m['stat'] not in NFL_STATS or m['side'] not in ('over','under'):
            raise FamilyError('NFL implementation is player-prop focused; unsupported contract retained.')
        if not isinstance(m['participant'],str) or not m['participant']:raise FamilyError('Explicit player identity required.')
        line=finite(m['line'],'line')
        if line<0:raise FamilyError('Player count/yardage threshold cannot be negative.')
        return dict(stat=m['stat'],line=line,complement=m['side']=='under')
    if league!='CFB' or candidate['market_type']!='team_market':raise FamilyError('College player props are excluded; B25 supports NFL props and college team markets.')
    if family=='moneyline' and m['participant'] in ('home','away') and m['side']=='win' and m['line'] is None and m['stat'] is None:
        return dict(stat='home_win',line=.5,complement=m['participant']=='away')
    if family=='spread' and m['participant'] in ('home','away') and m['side']=='cover' and m['stat']=='margin':
        line=finite(m['line'],'selected team handicap')
        return dict(stat='home_margin',line=-line if m['participant']=='home' else line,complement=m['participant']=='away')
    if family=='total' and m['participant']=='game' and m['side'] in ('over','under') and m['stat']=='points':
        line=finite(m['line'],'total')
        if line<0:raise FamilyError('Total cannot be negative.')
        return dict(stat='total',line=line,complement=m['side']=='under')
    raise FamilyError('Unsupported college market contract; retained for investigation.')


def integer(value,name):
    if type(value) is not int or value<0:raise FamilyError(name+' requires a nonnegative integer.')
    return value


def empirical(history,canonical):
    if set(history)!=HISTORY_KEYS:raise FamilyError('History summary has unknown fields or missing denominator categories.')
    if history['stat']!=canonical['stat'] or history['line']!=canonical['line']:raise FamilyError('Historical threshold differs from the exact requested market.')
    n=integer(history['observations'],'observations');wins=integer(history['over_hits'],'over_hits');pushes=integer(history['pushes'],'pushes')
    integer(history['unknown'],'unknown');integer(history['reported_nonparticipation'],'reported_nonparticipation')
    if n<6 or n>12 or wins+pushes>n:raise FamilyError('Need 6–12 explicitly measured source observations and consistent win/push counts.')
    if canonical['line']%1 and pushes:raise FamilyError('Half/noninteger count thresholds cannot have pushes.')
    if canonical['line']%1:
        return (wins+1)/(n+2),0.
    # Explicit Dirichlet(1,1,1) assumption; push never becomes an under win.
    return (wins+1)/(n+3),(pushes+1)/(n+3)


def context_states(league,features,history):
    states={};deferred=[]
    def add(name,needed,fn):
        missing=[k for k in needed if k not in features]
        if missing:states[name]=None;deferred.append(dict(context=name,missing_features=missing))
        else:states[name]=bool(fn())
    f=features;hits=history.get('over_hits');n=history.get('observations')
    if league=='NFL':
        stat=history.get('stat');group=0 if stat in ('passing_yards','completions','attempts','passing_tds') else 1 if stat in ('rushing_yards','carries','rushing_tds') else 2 if stat in ('receiving_yards','receptions','receiving_tds') else 3
        minimum=[10,4,3,6][group];highlevel=[25,12,7,18][group]
        add('ALL_REQUIRED_ROLE',('recent3_opportunity',),lambda:f['recent3_opportunity']>=minimum)
        add('HIGH_VOLUME',('recent3_opportunity',),lambda:f['recent3_opportunity']>=highlevel)
        add('STABLE_VOLUME',('recent3_opportunity','range3_opportunity'),lambda:f['range3_opportunity']<=max(2,f['recent3_opportunity']*.35))
        add('VOLUME_UP',('recent3_opportunity','previous3_opportunity'),lambda:f['recent3_opportunity']>=max(minimum,f['previous3_opportunity']*1.25))
        add('VOLUME_DOWN',('recent3_opportunity','previous3_opportunity'),lambda:f['recent3_opportunity']<=f['previous3_opportunity']*.75)
        add('SOFT_OPP',('opponent_allowance_ratio',),lambda:f['opponent_allowance_ratio']>=1.05)
        add('HARD_OPP',('opponent_allowance_ratio',),lambda:f['opponent_allowance_ratio']<=.95)
        add('AFTER_WEEK_GAP',('source_week_gap',),lambda:f['source_week_gap']>=2)
        states['ROLE_QUALIFIED']=states['ALL_REQUIRED_ROLE'];states['HIT_5_OF_6']=n==6 and hits>=5;states['HIT_6_OF_6']=n==6 and hits==6
        for name,parts in {'HIGH_VOLUME_HIT5':['HIGH_VOLUME','HIT_5_OF_6'],'STABLE_VOLUME_HIT5':['STABLE_VOLUME','HIT_5_OF_6'],
            'VOLUME_UP_HIT5':['VOLUME_UP','HIT_5_OF_6'],'HIGH_VOLUME_SOFT_OPP':['HIGH_VOLUME','SOFT_OPP'],
            'STABLE_VOLUME_HARD_OPP':['STABLE_VOLUME','HARD_OPP'],'VOLUME_UP_SOFT_OPP':['VOLUME_UP','SOFT_OPP']}.items():
            states[name]=None if any(states[k] is None for k in parts) else all(states[k] for k in parts)
        add('SHARE_UP_DISCOVERY',('recent3_opportunity_share','previous3_opportunity_share'),lambda:f['recent3_opportunity_share']-f['previous3_opportunity_share']>=.05)
        add('SHARE_DOWN_DISCOVERY',('recent3_opportunity_share','previous3_opportunity_share'),lambda:f['recent3_opportunity_share']-f['previous3_opportunity_share']<=-.05)
    else:
        add('ALL_WARMED',(),lambda:True)
        for name,needed,fn in (
         ('HOME_ELO_PLUS100',('home_elo','away_elo'),lambda:f['home_elo']-f['away_elo']>=100),
         ('HOME_ELO_PLUS200',('home_elo','away_elo'),lambda:f['home_elo']-f['away_elo']>=200),
         ('HOME_ELO_MINUS100',('home_elo','away_elo'),lambda:f['home_elo']-f['away_elo']<=-100),
         ('HOME_FORM_UP',('home_margin_recent3','home_margin_previous3'),lambda:f['home_margin_recent3']-f['home_margin_previous3']>=7),
         ('HOME_FORM_DOWN',('home_margin_recent3','home_margin_previous3'),lambda:f['home_margin_recent3']-f['home_margin_previous3']<=-7),
         ('AWAY_FORM_DOWN',('away_margin_recent3','away_margin_previous3'),lambda:f['away_margin_recent3']-f['away_margin_previous3']<=-7),
         ('HOME_ATTACK_ADVANTAGE',('home6_points_for','away6_points_for'),lambda:f['home6_points_for']-f['away6_points_for']>=7),
         ('HOME_DEFENSE_ADVANTAGE',('away6_points_against','home6_points_against'),lambda:f['away6_points_against']-f['home6_points_against']>=7),
         ('HOME_REST_ADVANTAGE',('home_source_gap_days','away_source_gap_days'),lambda:f['home_source_gap_days']-f['away_source_gap_days']>=2),
         ('HOME_SHORT_REST',('home_source_gap_days',),lambda:f['home_source_gap_days']<=6),
         ('BOTH_ATTACKS_STRONG',('home6_points_for','away6_points_for','home6_points_against'),lambda:f['home6_points_for']>=f['away6_points_for'] and f['away6_points_for']>=f['home6_points_against']+7),
         ('BOTH_DEFENSES_WEAK',('home6_points_against','away6_points_for','away6_points_against','home6_points_for'),lambda:f['home6_points_against']>=f['away6_points_for']+7 and f['away6_points_against']>=f['home6_points_for']+7),
         ('HOME_ATTACK_VS_WEAK_DEFENSE',('home6_points_for','away6_points_for','away6_points_against','home6_points_against'),lambda:f['home6_points_for']>=f['away6_points_for']+7 and f['away6_points_against']>=f['home6_points_against']+7)):
            add(name,needed,fn)
        for name,parts in {'ELO_PLUS100_FORM_UP':['HOME_ELO_PLUS100','HOME_FORM_UP'],'ELO_PLUS100_REST_ADVANTAGE':['HOME_ELO_PLUS100','HOME_REST_ADVANTAGE']}.items():
            states[name]=None if any(states[k] is None for k in parts) else all(states[k] for k in parts)
    return states,deferred


class OracleFootball:
    def __init__(self,repo,policy):self.repo=repo;self.policy=policy

    def install(self):
        models={}
        for league,expected in PINNED.items():
            raw=(ROOT/'b24_patterns'/f'{league}_model.json').read_bytes()
            if hashlib.sha256(raw).hexdigest()!=expected:raise FamilyError('Frozen football model artifact changed.')
            model=json.loads(raw)
            if model['sport']!=league or model['evaluation_used_for_selection']:raise FamilyError('Wrong model or selection provenance.')
            models[league]=dict(sha256=expected,model=model)
        definition=dict(engine=ENGINE,implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),models=models,
            scope=['NFL_PLAYER_PROPS','CFB_MONEYLINE','CFB_SPREAD','CFB_TOTAL'],freshness_minutes=60,
            fallback='Exact-threshold smoothed empirical estimate when no trained market match; never borrow another market coefficient.',
            research_estimates_only=True,production_release=False,vault_promotion=False)
        key='oracle-football-install:'+ENGINE;old=self.repo.get('genesis',key)
        if old:
            if old['definition']!=definition:raise FamilyError('Installation is immutable; version the implementation.')
            return old
        row=dict(definition=definition,definition_hash=digest(definition),installed_at=now(),enabled=True,fortress='HOLD',vault='NO_PROMOTION')
        return self.repo.append('genesis','oracle_football_install',key,row,row['installed_at'])

    def status(self):
        row=self.repo.get('genesis','oracle-football-install:'+ENGINE)
        return dict(engine=ENGINE,installed=bool(row),enabled=bool(row and row['enabled']),
            scope=row['definition']['scope'] if row else ['NFL_PLAYER_PROPS','CFB_MONEYLINE','CFB_SPREAD','CFB_TOTAL'],
            pending_inputs='Exact candidate and captured prospective public summary packet',
            calibrated=False,fortress='HOLD',vault='NO_PROMOTION')

    def latest(self,candidate_id,as_of=None):
        when=moment(as_of or now());rows=[r for r in self.repo.rows('predictions','oracle_football_forecast')
            if r['candidate_id']==candidate_id and moment(r['issued_at'])<=when]
        result=max(rows,key=lambda r:r['issued_at']) if rows else None
        if result:self.check_seal(result)
        return result

    @staticmethod
    def check_seal(row):
        body=dict(row);expected=body.pop('seal_hash',None)
        if not expected or digest(body)!=expected:raise FamilyError('Sealed football forecast changed.')

    def latest_investigation(self,candidate_id,as_of=None):
        when=moment(as_of or now());rows=[r for r in self.repo.rows('genesis','oracle_football_investigation')
            if r['candidate_id']==candidate_id and moment(r['issued_at'])<=when]
        return max(rows,key=lambda r:r['issued_at']) if rows else None

    def forecast(self,request):
        if set(request)!={'id','candidate_id','source_id'}:raise FamilyError('Forecast request requires exactly id, candidate_id, source_id.')
        identifier(request['id'])
        if len(request['id'])>120:raise FamilyError('Forecast id exceeds the sealed-key size limit.')
        desk=PickResearch(self.repo);candidate=desk._candidate(request['candidate_id']);issued=now()
        old=self.repo.get('predictions','oracle-football:'+request['id'])
        if old:
            self.check_seal(old)
            if old['request_hash']!=digest(request):raise FamilyError('Sealed request identity cannot be reused with changed evidence.')
            return old
        common=dict(engine=ENGINE,candidate_id=candidate['id'],event_id=candidate['event_id'],candidate_retained=True,
            issued_at=issued,calibrated_probability=None,grade=None,fortress='HOLD',vault='NO_PROMOTION',research_only=True)
        try:
            installation=self.repo.get('genesis','oracle-football-install:'+ENGINE)
            if not installation:raise FamilyError('Football ORACLE installation is missing.')
            definition=installation['definition']
            if definition['implementation_sha256']!=hashlib.sha256(Path(__file__).read_bytes()).hexdigest():raise FamilyError('Installed implementation changed; version before new forecasts.')
            if digest(definition)!=installation['definition_hash']:raise FamilyError('Installed model definition changed.')
            if self.policy.production_release or self.policy.vault_promotion:raise FamilyError('Release authority is not granted by this implementation.')
            cutoff=moment(candidate['starts_at'])-timedelta(minutes=self.policy.cutoff_minutes)
            if moment(issued)>=cutoff:raise FamilyError('Pregame cutoff has passed; retain for investigation, never backdate.')
            canonical=canonical_market(candidate);source_id=identifier(request['source_id'])
            source=self.repo.get('public','source:'+source_id) or self.repo.get('genesis','source:'+source_id)
            if not source:raise FamilyError('Capture original source bytes before forecasting.')
            rawpath=self.repo.root/'raw'/source['local_sha256']
            if rawpath.is_symlink() or not rawpath.is_file():raise FamilyError('Source original unavailable.')
            raw=rawpath.read_bytes()
            if len(raw)>2_000_000 or hashlib.sha256(raw).hexdigest()!=source['local_sha256']:raise FamilyError('Source original changed or exceeds summary size bound.')
            packet=json.loads(raw)
            if set(packet)!=PACKET_KEYS or packet['schema']!='family.oracle.football-summary.v1' or packet['data_use']!='prospective_public_features':raise FamilyError('Strict prospective feature-summary schema required; outcome/current-result fields are not accepted.')
            for k in ('candidate_id','event_id','league'):
                expected=candidate['id'] if k=='candidate_id' else candidate[k]
                if packet[k]!=expected:raise FamilyError('Source summary identity differs: '+k)
            if packet['market_identity']!=candidate['market_identity']:raise FamilyError('Source summary market differs from candidate.')
            if type(packet['season']) is not int or packet['season'] not in (moment(candidate['starts_at']).year-1,moment(candidate['starts_at']).year):raise FamilyError('Summary season does not fit the upcoming football event.')
            if packet['stage']!='regular-season':raise FamilyError('Existing model supports regular-season features only; stage retained for investigation.')
            for t in (source['public_available_at'],source['captured_at'],packet['as_of']):
                if moment(t)>moment(issued) or moment(t)>cutoff:raise FamilyError('Source or feature summary postdates forecast knowledge.')
            if moment(packet['history_latest_at'])>=moment(packet['as_of']):raise FamilyError('History must end before the summary; target/current results are ineligible.')
            if moment(issued)-moment(packet['as_of'])>timedelta(minutes=definition['freshness_minutes']):raise FamilyError('Summary is stale; refresh source context without erasing prior evidence.')
            f=packet['features'];allowed=NFL_FEATURES if candidate['league']=='NFL' else CFB_FEATURES
            if not isinstance(f,dict) or set(f)-allowed:raise FamilyError('Unknown feature field; current outcomes and arbitrary probability overrides are not accepted.')
            for name,value in f.items():
                if name=='neutral_site':
                    if type(value) is not bool:raise FamilyError('Neutral venue requires a literal boolean.')
                else:
                    x=finite(value,name)
                    if 'share' in name and not 0<=x<=1:raise FamilyError('Opportunity share outside [0,1].')
                    if name in NFL_FEATURES and 'share' not in name and x<0:raise FamilyError('Opportunity/ratio/gap must be nonnegative.')
            history=packet['history'];base,push=empirical(history,canonical)
            states,deferred=context_states(candidate['league'],f,history)
            if candidate['league']=='CFB' and canonical['stat']=='home_win':
                if not all(k in f for k in ('home_elo','away_elo','neutral_site')):raise FamilyError('College winner forecasting requires source-linked pregame ratings and venue context.')
                base=1/(1+10**max(-20,min(20,-(f['home_elo']-f['away_elo']+(0 if f['neutral_site'] else 50))/400)))
                push=0.
            model_info=definition['models'][candidate['league']];model=model_info['model'];matched={r['mi']:r['market'] for r in model['candidates']
                if r['market']['stat']==canonical['stat'] and r['market']['line']==canonical['line']};trained=sorted(matched.items())
            # Different thresholds, denominators or roles cannot silently inherit fitted effects.
            expected_n=6 if candidate['league']=='NFL' else None
            eligible=bool(trained and push==0 and (expected_n is None or history['observations']==expected_n))
            if candidate['league']=='NFL' and states.get('ROLE_QUALIFIED') is not True:eligible=False
            adjusted=base;applied=None;model_hash=None;pattern_tasks=[]
            if eligible:
                mi,fit=trained[0];adjusted=max(.01,min(.99,base+model['global_shifts'][mi]));byid={r['id']:r for r in model['candidates']}
                # B24 markets map keys to model fits; candidate indices are the same frozen ordering.
                for cid in model['order']:
                    r=byid[cid]
                    if r['mi']==mi and states.get(r['context']) is True:
                        adjusted=max(.01,min(.99,adjusted+r['shift']));applied=dict(id=cid,context=r['context'],adjustment=r['shift']);break
                model_hash=model_info['sha256']
            else:pattern_tasks.append('No compatible trained market/denominator/role: keep empirical baseline; do not borrow coefficients.')
            probability=1-adjusted-push if canonical['complement'] else adjusted
            if not 0<=probability<=1:raise FamilyError('Invalid probability composition.')
            assessment=desk.assess(candidate['id'])
            forecast=dict(**common,status='FORECAST_SEALED',market_identity=candidate['market_identity'],canonical_target=canonical,
                estimated_win_probability=probability,estimated_push_probability=push,baseline_over_probability=base,adjusted_over_probability=adjusted,
                source_id=source_id,source_sha256=source['local_sha256'],source_as_of=packet['as_of'],history_latest_at=packet['history_latest_at'],
                cutoff=cutoff.isoformat(),history=history,feature_claims=f,context_states=states,deferred_contexts=deferred,
                applied_pattern=applied,model_sha256=model_hash,model_status='FROZEN_RESEARCH_COEFFICIENTS' if eligible else 'EMPIRICAL_BASELINE_ONLY',
                investigation_tasks=assessment['investigation_tasks']+[dict(question=q) for q in pattern_tasks],
                source_origin_status=source.get('trust','UNSPECIFIED_SOURCE_TRUST'),publisher_identity_verified=False,summary_content_independently_verified=False,
                source_claims_not_promoted=True,appearance_confirmed=False,Hard_Rock_market_execution_verified=False,
                assumptions=['Empirical smoothing is a modeling assumption, not calibrated future confidence.',
                 'Historical and current summary identity/content remain source claims; candidate appearance is not inferred.',
                 'College spread/total estimates require exact canonical-threshold historical counts; no book odds are inferred.',
                 'Opportunity-share discovery flags carry no invented numerical effect.'],
                release_status='RESEARCH_ESTIMATE_FORTRESS_HOLD',request_hash=digest(request),installation_hash=installation['definition_hash'])
            forecast['seal_hash']=digest(forecast)
            return self.repo.append('predictions','oracle_football_forecast','oracle-football:'+request['id'],forecast,issued,candidate['event_id'])
        except (FamilyError,KeyError,TypeError,ValueError,OSError) as exc:
            result=dict(**common,status='INVESTIGATION_OPEN',estimated_win_probability=None,reason=str(exc),
                next_step='Resolve the named input/contract issue and resubmit; preserve the candidate and original source.',request_hash=digest(request))
            key='oracle-football-pending:'+digest(dict(request=request,reason=str(exc)))
            self.repo.append('genesis','oracle_football_investigation',key,result,issued,candidate['event_id'])
            return result
