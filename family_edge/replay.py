"""GENESIS chronological orchestration: snapshot -> seal -> reveal -> investigate -> learn.

Historical replay records the actual processing time separately from the simulated cutoff.
There is no backdated claim that a newly generated forecast was made years ago.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import timedelta
from itertools import groupby
from pathlib import Path
from typing import Any
import json

from .domain import Event, FamilyError, FeatureSpec, Policy, Snapshot, canonical, digest, moment, now, stamp
from .storage import Repository, PublicReader
from .snapshot import Lens
from .engines import MarketReference, EqualChanceReference, ImportedFrozenForecast, FeatureOnlyWorker, OracleOverlay
from .cases import OutcomeReader, record_case
from .analogs import matched_controls
from .patterns import PatternLab, unique_games
from .red_team import challenge
from .film import FilmDesk
from .oracle_evidence_shadow import OracleEvidenceShadow
from .oracle_football import OracleFootball
from .oracle_pattern_coa import OraclePatternCOA

class Replay:
    def __init__(self, repo: Repository, policy: Policy, specs: list[FeatureSpec]):
        self.repo,self.policy,self.specs=repo,policy,specs
        self.lens=Lens(PublicReader(repo),policy,specs)
        self.outcomes=OutcomeReader(repo)
        self.lab=PatternLab(repo,policy,specs)

    def exact_market_replay(self, evidence_root):
        """CB One exact-board research service; preserves existing replay behavior."""
        from .exact_market_replay import ExactMarketReplay
        return ExactMarketReplay(self.repo.root / "cb_one", evidence_root)

    def pattern_coa(self, request: dict) -> dict:
        """Explicit frozen-pattern research route; never substitutes the record proxy."""
        return OraclePatternCOA(self.repo).run(request)

    def pregame_batch(self, requests: list[dict]) -> dict:
        from .oracle_pregame import OraclePregame
        return OraclePregame(self.repo,self.policy).run(requests)

    def nba_forecast(self, request: dict) -> dict:
        from .oracle_nba import OracleNBA
        return OracleNBA(self.repo,self.policy).forecast(request)

    def encounter_context(self, request: dict) -> dict:
        from .matchup_inputs import MatchupInputs
        return MatchupInputs(self.repo,self.policy).encounter_context(request)

    def nhl_encounter_source(self, request: dict) -> dict:
        from .nhl_encounters import normalize
        return normalize(self.repo,request)

    def matchup_bindings(self, requests: list[dict]) -> dict:
        from .matchup_inputs import MatchupInputs
        return MatchupInputs(self.repo,self.policy).bind_batch(requests)

    def tracked_handoff(self, request: dict) -> dict:
        from .matchup_inputs import MatchupInputs
        return MatchupInputs(self.repo,self.policy).track(request)

    def career_batch(self, requests: list[dict]) -> dict:
        from .oracle_career import OracleCareer
        return OracleCareer(self.repo,self.policy).batch(requests)

    def archive_career(self, request: dict) -> dict:
        from .career_archive import CareerArchive
        return CareerArchive(self.repo).report(request)

    def performance_batch(self, requests: list[dict]) -> dict:
        from .oracle_performance import OraclePerformance
        return OraclePerformance(self.repo,self.policy).batch(requests)

    def priced_thresholds(self, request: dict) -> dict:
        from .oracle_gems import OracleGems
        return OracleGems(self.repo).threshold_compare(request)

    def scenario_review(self, request: dict) -> dict:
        from .evidence_scenarios import EvidenceScenarios
        return EvidenceScenarios(self.repo).run(request)

    def gems_batch(self, request: dict) -> dict:
        from .oracle_gems import OracleGems
        return OracleGems(self.repo).batch(request)

    def consensus_compare(self, request: dict) -> dict:
        from .market_consensus import MarketConsensus
        return MarketConsensus(self.repo).compare(request)

    def football_forecast(self, request: dict) -> dict:
        """Forward-only market-specific ORACLE route; original margin seals stay intact."""
        return OracleFootball(self.repo,self.policy).forecast(request)

    def football_batch(self, requests: list[dict]) -> dict:
        if not isinstance(requests,list) or not 1<=len(requests)<=500:
            raise FamilyError('A football batch requires 1–500 explicit market requests.')
        ids=[r.get('id') for r in requests if isinstance(r,dict)]
        if len(ids)!=len(requests) or len(set(ids))!=len(ids):
            raise FamilyError('Batch request IDs must be unique.')
        results=[]
        for request in requests:
            try:results.append(self.football_forecast(request))
            except (FamilyError,ValueError,TypeError,KeyError) as exc:
                results.append(dict(request=request,status='INVESTIGATION_OPEN',candidate_retained=True,reason=str(exc)))
        return dict(engine='ORACLE_FOOTBALL_V1',results=results,requests=len(results),
                    sealed=sum(r['status']=='FORECAST_SEALED' for r in results),
                    pending=sum(r['status']!='FORECAST_SEALED' for r in results),
                    historical_backtest_run=False,fortress='HOLD',vault='NO_PROMOTION')

    def register(self, plan: dict) -> dict:
        run_id=plan['id']
        if plan.get('mode') not in ('exploratory','prospective','untouched'):
            raise FamilyError('Specify an honest run mode.')
        if plan.get('baseline_kind', 'market') not in ('market', 'equal_chance'):
            raise FamilyError('Unknown explicitly declared baseline kind.')
        if plan.get('baseline_kind') == 'equal_chance' and plan.get('primary_baseline') != 'EQUAL_CHANCE_REFERENCE_V1':
            raise FamilyError('Equal-chance reference must be named explicitly as primary baseline.')
        if plan.get('evidence_shadow_protocol_id'):
            if plan['mode'] != 'prospective':
                raise FamilyError('Evidence shadow requires a new prospective plan.')
            OracleEvidenceShadow(self.repo,self.policy,self.specs).protocol(plan['evidence_shadow_protocol_id'])
        event_ids=plan.get('event_ids',[])
        if not event_ids or len(set(event_ids))!=len(event_ids):
            raise FamilyError('Declare a nonempty unique event roster before running.')
        events=[]
        for key in event_ids:
            row=self.repo.get('public','event:'+key)
            if row is None: raise FamilyError('Missing declared event: '+key)
            event=Event.load(row); self.policy.event_allowed(event,plan['mode'])
            if plan['mode']=='prospective' and moment(event.cutoff(self.policy))<=moment(now()):
                raise FamilyError('Prospective registration cannot follow a forecast deadline.')
            events.append(row)
        discovery_end=stamp(plan['discovery_end_at'])
        existing=self.repo.get('genesis','plan:'+run_id)
        specification=dict(plan,discovery_end_at=discovery_end,events=events,
                           policy=asdict(self.policy),features=[asdict(s) for s in self.specs])
        if existing:
            if existing['specification_hash']!=digest(specification): raise FamilyError('Registered plan is immutable.')
            return existing
        record={'id':run_id,'specification':specification,'specification_hash':digest(specification),
                'registered_at':now(),'research_status':'UNVALIDATED','fortress':'HOLD','vault':'NO_PROMOTION'}
        self.repo.append('genesis','plan','plan:'+run_id,record,record['registered_at'])
        return record

    def _plan(self, run_id: str) -> dict:
        value=self.repo.get('genesis','plan:'+run_id)
        if not value: raise FamilyError('Run has not been registered.')
        if digest(value['specification']['features'])!=digest([asdict(s) for s in self.specs]):
            raise FamilyError('Feature schema changed after registration.')
        if digest(value['specification']['policy'])!=digest(asdict(self.policy)):
            raise FamilyError('Policy changed after registration.')
        return value['specification']

    def _predictors(self, plan: dict) -> list:
        predictors=[EqualChanceReference() if plan.get('baseline_kind') == 'equal_chance'
                    else MarketReference(plan.get('margin_sigma',13.5))]
        for config in plan.get('frozen_forecast_imports',[]):
            predictors.append(ImportedFrozenForecast(config['path'],config['engine'],config['artifact_path'],config['sha256']))
        for config in plan.get('feature_only_workers',[]):
            predictors.append(FeatureOnlyWorker(config['command'],config.get('timeout_seconds',60)))
        if plan.get('require_all_frozen_originals') and len(plan.get('frozen_forecast_imports',[]))!=4:
            raise FamilyError('No substitution: all four compatible frozen-engine artifacts are required.')
        return predictors

    def forecast(self, run_id: str, event_id: str) -> dict:
        plan=self._plan(run_id)
        if event_id not in plan['event_ids']: raise FamilyError('Event outside registered roster.')
        key='seal:'+run_id+':'+event_id
        existing=self.repo.get('predictions',key)
        if existing: return existing
        snapshot=self.lens.build(event_id,plan['mode']); data=asdict(snapshot)
        public_predictors=self._predictors(plan)
        # Independent calls receive the same feature envelope and no outcome arguments.
        with ThreadPoolExecutor(max_workers=min(4,len(public_predictors))) as workers:
            forecasts=list(workers.map(lambda model:model.predict(snapshot),public_predictors))
        engines=[f.engine for f in forecasts]
        if len(set(engines))!=len(engines): raise FamilyError('Duplicate engine identifiers.')
        primary=plan.get('primary_baseline','MARKET_REFERENCE_V1')
        candidates=[f for f in forecasts if f.engine==primary]
        if len(candidates)!=1: raise FamilyError('Declared baseline not produced.')
        baseline=candidates[0]
        forecasts=[baseline]+[f for f in forecasts if f.engine!=primary]
        signals=[s for s in self.lab.signals(run_id,data,snapshot.hash) if s['baseline_engine']==primary]
        objections=challenge(data,signals)
        shadow=OracleOverlay(self.policy.maximum_shadow_adjustment,plan.get('margin_sigma',13.5)).predict(snapshot,baseline,signals,objections)
        forecasts.append(shadow)
        if plan.get('evidence_shadow_protocol_id'):
            forecasts.append(OracleEvidenceShadow(self.repo,self.policy,self.specs).predict(
                plan['evidence_shadow_protocol_id'],snapshot,baseline))
        if len({f.engine for f in forecasts}) != len(forecasts):
            raise FamilyError('Duplicate final forecast engine identifiers.')
        public_payload={'run_id':run_id,'event_id':event_id,'snapshot_hash':snapshot.hash,'snapshot':data,
                        'forecasts':[asdict(f) for f in forecasts],
                        'edge_signal_ids':[s['pattern_id'] for s in signals],'red_team':objections,
                        'actual_issued_at':now(),'simulated_cutoff':snapshot.cutoff,
                        'mode':plan['mode'],'original_engines_modified':False,
                        'compartment_scope':'separate databases and interfaces, not an OS sandbox',
                        'fortress':'HOLD','vault':'NO_PROMOTION'}
        public_payload['seal_hash']=digest(public_payload)
        self.repo.append('predictions','seal',key,public_payload,snapshot.cutoff,event_id)
        self.repo.log('FORECAST_SEALED',{'record':key,'seal_hash':public_payload['seal_hash']},snapshot.cutoff)
        return public_payload

    def release_known(self, run_id: str, as_of: str, allowed_ids: set[str]) -> list[dict]:
        revealed=[]
        seals=[s for s in self.repo.rows('predictions','seal') if s['run_id']==run_id and s['event_id'] in allowed_ids]
        for sealed in seals:
            if self.repo.get('cases',run_id+':'+sealed['event_id']): continue
            source=dict(sealed); expected=source.pop('seal_hash')
            if digest(source)!=expected: raise FamilyError('Sealed prediction changed.')
            outcome=self.outcomes.reveal(sealed['event_id'],as_of)
            if outcome is None: continue
            case=record_case(self.repo,run_id,sealed,outcome,self.policy)
            self.lab.observe(run_id,case)
            prior=[c for c in self.repo.rows('cases','case',before=as_of) if c['run_id']==run_id
                   and c['baseline_engine']==case['baseline_engine'] and c['schema_hash']==case['schema_hash']]
            if case['diagnosis']['major_miss']:
                comparison=matched_controls(case,unique_games(prior),self.specs,self.policy)
                FilmDesk(self.repo).queue(case,comparison)
            revealed.append(case)
        return revealed

    def run(self, run_id: str, max_games: int = 500) -> dict:
        plan=self._plan(run_id)
        if max_games<=0: raise FamilyError('Positive bounded batch size required.')
        events=sorted(plan['events'],key=lambda e:(e['starts_at'],e['id']))
        done_ids=set(); made=0; revealed_count=0; blocked=[]; previous_discovery=None
        # Day blocking prevents using an earlier outcome to change another same-day forecast.
        for day,iterator in groupby(events,key=lambda e:moment(e['starts_at']).date().isoformat()):
            block=list(iterator)
            cutoff=min(Event.load(e).cutoff(self.policy) for e in block)
            released=self.release_known(run_id,cutoff,done_ids); revealed_count+=len(released)
            if moment(cutoff)<=moment(plan['discovery_end_at']):
                cases=[c for c in self.repo.rows('cases','case',before=cutoff) if c['run_id']==run_id]
                # Do not retune the repeatedly inspected NFL 2024 sample.
                cases=[c for c in cases if not(c['event']['league'].upper()=='NFL'
                       and c['event']['season'] in self.policy.inspected_nfl_seasons)]
                cohort_hash=digest(sorted(c['id'] for c in cases))
                if cases and cohort_hash!=previous_discovery:
                    self.lab.mine(run_id,cases,cutoff); previous_discovery=cohort_hash
            needed=[e for e in block if self.repo.get('predictions','seal:'+run_id+':'+e['id']) is None]
            if made+len(needed)>max_games:
                blocked.append({'day':day,'reason':'batch limit stops before the whole date block'}); break
            for event in block:
                try:
                    old=self.repo.get('predictions','seal:'+run_id+':'+event['id'])
                    self.forecast(run_id,event['id']); made+=int(old is None)
                except (FamilyError,ValueError,KeyError,TimeoutError) as exc:
                    blocked.append({'event_id':event['id'],'reason':str(exc)})
            done_ids.update(e['id'] for e in block)
        # Revealing remaining finals occurs only after all issued forecasts in this invocation.
        released=self.release_known(run_id,now(),done_ids); revealed_count+=len(released)
        result={'run_id':run_id,'mode':plan['mode'],'forecasts_created':made,
                'cases_revealed':revealed_count,'blocked':blocked,
                'cohort_complete':not blocked,'fortress':'HOLD','vault':'NO_PROMOTION',
                'prediction_accuracy_claim':'NONE_WITHOUT_SEPARATE_EVALUATION',
                'actual_completed_at':now()}
        self.repo.log('BATCH_COMPLETE',result)
        return result
