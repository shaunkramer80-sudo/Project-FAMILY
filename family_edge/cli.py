"""Command-line operator interface. No test command is part of this delivery."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from .configuration import load
from .domain import FamilyError, canonical, now
from .intake import Intake
from .replay import Replay
from .film import FilmDesk
from .postmortem import CaseInvestigator
from .reporting import run_report, markdown, status
from .legacy_bridge import FrozenPlayPipeline
from .pbp_adapters import HistoricalPlayIntake
from .edge_triage import EdgeTriage
from .media_tasks import FilmResearch
from .pregame_feeds import PregameFeedIntake
from .lens_requests import LensRequests
from .source_attestations import SourceAttestations
from .feature_versions import FeatureVersionRegistry
from .pick_research import PickResearch
from .schedule_collection import ScheduleCollector
from .captured_schedule import CapturedScheduleImport
from .forecast_evaluation import ForecastEvaluation
from .oracle_evidence_shadow import OracleEvidenceShadow
from .market_availability import MarketAvailabilityEvidence
from .paired_market import PairedMarket
from .prop_history import PropHistory
from .prop_dates import PropDates
from .bulk_history import BulkHistory
from .player_context import PlayerContext
from .nba_baseline import freeze_protocol, benchmark
from .oracle_football import OracleFootball
from .oracle_pattern_coa import inventory as pattern_inventory


def read_json(path: str): return json.loads(Path(path).read_text(encoding='utf-8'))

def parser() -> argparse.ArgumentParser:
    root=argparse.ArgumentParser(description='FAMILY EDGE case-memory workbench — untested research source')
    root.add_argument('--root',default='./family_workspace',help='Separate data workspace, never original source folder')
    root.add_argument('--config',help='Feature schema/policy; default config/research.json')
    sub=root.add_subparsers(dest='action',required=True)
    p=sub.add_parser('fl05-trace',help='FL05 archived selection trace; no fabricated blind forecasts or settlements')
    p.add_argument('request_json');p.add_argument('--evidence-root',required=True);p.add_argument('--run-id',required=True)
    p=sub.add_parser('breakthrough-cb4',help='THE FORGE persistent research queue and bounded/watch worker')
    p.add_argument('request_json')
    p=sub.add_parser('breakthrough-cb3',help='Original FAMILY distributions first; PRISM comparison after seal')
    p.add_argument('request_json')
    p=sub.add_parser('breakthrough-cb2',help='SHAY seven-day bankroll research simulation; no automatic wagers')
    p.add_argument('request_json')
    sub.add_parser('breakthrough-status',help='Show active discovery/validation configuration and explicit execution scope')
    p=sub.add_parser('breakthrough-exchange',help='Publish, route, acknowledge and reconcile local typed intelligence')
    p.add_argument('request_json')
    p=sub.add_parser('breakthrough-experiment',help='Run fixed chronological research families on explicit authorized inputs')
    p.add_argument('request_json')
    p=sub.add_parser('breakthrough-generate',help='Generate source-requirement-aware hypotheses; never promote automatically')
    p.add_argument('request_json');p.add_argument('--registry',required=True)
    p=sub.add_parser('breakthrough-parlay',help='Analyze joint scenario outcomes for3–10legs; no automatic wagering')
    p.add_argument('request_json')
    p=sub.add_parser('oracle-encounter-context',help='Connect exact current NHL roster identities to recorded saved-shot encounters; no assumed starting goalie')
    p.add_argument('request_json')
    p=sub.add_parser('oracle-nhl-encounters',help='Normalize captured NHL saved-shot shooter/saver pairs, preserving unmatched events and game scope')
    p.add_argument('request_json')
    p=sub.add_parser('oracle-bind-current',help='Bind captured pregame events/rosters to exact player identities; cross-provider matches remain explicit research assumptions')
    p.add_argument('requests_json')
    p=sub.add_parser('oracle-tracked-handoff',help='Verify captured tracked-encounter values/exposure against career inputs; retain missing evidence')
    p.add_argument('request_json')
    p=sub.add_parser('nba-opponent-index',help='Build a separate immutable NBA history-to-source-schedule opponent index')
    p.add_argument('index_path');p.add_argument('expected_sha256');p.add_argument('output_file')
    p=sub.add_parser('oracle-career-batch',help='Analyze captured career histories and analogous matchups across NFL/CFB/NBA/NHL; retain unknown exposure')
    p.add_argument('requests_json')
    p=sub.add_parser('oracle-archive-career',help='Read all available career history from an exact-hash NBA index or declared historical source manifest; no live prediction claim')
    p.add_argument('request_json')
    p=sub.add_parser('oracle-performance-batch',help='Seal player production or college score projections from histories and frozen patterns, without market inputs')
    p.add_argument('requests_json')
    p=sub.add_parser('oracle-priced-thresholds',help='Compare source-bound paired total prices against existing sealed NHL goal thresholds')
    p.add_argument('request_json')
    p=sub.add_parser('edge-matchup-show',help='Verify and replay saved source-linked matchup research; no fresh forecast')
    p.add_argument('request_json');p.add_argument('--evidence-dir',required=True)
    p=sub.add_parser('edge-discover',help='Mine source-bound prior-only interactions; hand hypotheses and counterexamples to Oracle, without refitting')
    p.add_argument('request_json')
    p=sub.add_parser('oracle-scenario-review',help='Consume sealed EDGE evidence and RED TEAM challenges; >=1000 reproducible source-bound draws per scenario')
    p.add_argument('request_json')
    p=sub.add_parser('oracle-gems-batch',help='Rank exact-price over/under research with workload sensitivity; retain all evidence gaps')
    p.add_argument('request_json')
    p=sub.add_parser('oracle-consensus-compare',help='Compare a sealed independent projection with captured overall market consensus; Hard Rock is one optional book')
    p.add_argument('request_json')
    p=sub.add_parser('oracle-pregame-batch',help='Build source-bound NFL/CFB/NBA pregame inputs and run actual frozen-pattern routes; retain every gap')
    p.add_argument('requests_json')
    p=sub.add_parser('oracle-input-build',help='Derive one pregame summary from normalized captured original observations, without forecasting')
    p.add_argument('request_json')
    p=sub.add_parser('oracle-nba-forecast',help='Seal an NBA player-pattern research estimate from a captured summary')
    p.add_argument('request_json')
    sub.add_parser('oracle-pattern-status',help='Show pinned pattern artifacts, actual market scope and missing-input policy')
    p=sub.add_parser('oracle-pattern-coa',help='Calculate frozen NHL goal patterns from captured prior-date evidence, without record-only fallback')
    p.add_argument('request_json')
    sub.add_parser('oracle-football-install',help='Install pinned existing NFL/CFB pattern models in the market-aware ORACLE route; no backtest or promotion')
    sub.add_parser('oracle-football-status',help='Show installed NFL props and college winner/spread/total forecast capability')
    p=sub.add_parser('oracle-football-forecast',help='Seal a future market-specific ORACLE estimate from a captured pregame summary')
    p.add_argument('request_json')
    p=sub.add_parser('oracle-football-batch',help='Process 1–500 football market requests, retaining every unresolved candidate')
    p.add_argument('requests_json')
    p=sub.add_parser('nba-baseline-freeze',help='Freeze the explicit retrospective NBA source cohort and fixed protocol')
    p.add_argument('manifest_json')
    p=sub.add_parser('nba-baseline-run',help='Run the frozen retrospective NBA comparison; never replace live forecasts')
    p.add_argument('manifest_json')
    p=sub.add_parser('player-context-report',help='Bind a captured game summary to exact slate identities; never appearance or playing-time confirmation')
    p.add_argument('manifest_json')
    p=sub.add_parser('bulk-history-build',help='Index captured NBA season pairs in a separate frozen GENESIS SQLite file')
    p.add_argument('manifest_json');p.add_argument('output_file')
    p=sub.add_parser('bulk-history-query',help='Read dated source-recorded history; never current-line probabilities')
    p.add_argument('index_file');p.add_argument('person_id');p.add_argument('stat');p.add_argument('season');p.add_argument('before_date');p.add_argument('--limit',type=int,default=20)
    p=sub.add_parser('prop-date-source',help='Capture exact NBA schedule gzip bytes for research date joins')
    p.add_argument('manifest_json');p.add_argument('source_file')
    p=sub.add_parser('prop-history-source',help='Capture an exact-byte NBA CSV for descriptive research, not forecasts')
    p.add_argument('manifest_json');p.add_argument('source_file')
    p=sub.add_parser('prop-history-report',help='Compare three thresholds with explicit appearance and missing-data denominators')
    p.add_argument('manifest_json')
    p=sub.add_parser('market-interpret',help='Record a source-backed settlement assumption without changing quotes')
    p.add_argument('manifest_json')
    p=sub.add_parser('market-compare',help='Compare matched paired quotes with a retained forecast; never an edge certification')
    p.add_argument('home_quote_id');p.add_argument('away_quote_id');p.add_argument('seal_key');p.add_argument('engine')
    p.add_argument('--interpretation-id');p.add_argument('--as-of')
    p=sub.add_parser('pick-availability',help='Record an event/player-bound status; projections remain uncertain')
    p.add_argument('manifest_json')
    p=sub.add_parser('pick-quote',help='Bind a source-linked Hard Rock price to exact market terms')
    p.add_argument('manifest_json')
    p=sub.add_parser('oracle-shadow-register',help='Freeze an opt-in source-linked research model; coefficients are assumptions')
    p.add_argument('manifest_json')
    p=sub.add_parser('oracle-shadow-artifact',help='Show frozen shadow artifact metadata for evaluation registration')
    p.add_argument('protocol_id')
    p=sub.add_parser('evaluation-register',help='Freeze a prospective baseline/challenger comparison before seals')
    p.add_argument('manifest_json')
    p=sub.add_parser('evaluation-report',help='Score retained forecasts without retuning or discarding gaps')
    p.add_argument('evaluation_id')
    p=sub.add_parser('pick-open',help='Retain a candidate for evidence investigation, not release')
    p.add_argument('manifest_json')
    p=sub.add_parser('pick-observe',help='Append source-linked evidence without overwriting history')
    p.add_argument('manifest_json')
    p=sub.add_parser('pick-assess',help='Show gaps, conflicts, freshness and next research questions')
    p.add_argument('candidate_id');p.add_argument('--as-of');p.add_argument('--freshness-minutes',type=int,default=60)
    sub.add_parser('pick-queue',help='Review retained candidates and unresolved investigations')
    p=sub.add_parser('pick-collect-schedules',help='Collect official NHL schedules for 1–20 named candidates')
    p.add_argument('candidate_ids',nargs='+')
    p=sub.add_parser('pick-import-schedule',help='Import captured original bytes without asserting publisher identity')
    p.add_argument('manifest_json');p.add_argument('source_file');p.add_argument('candidate_ids',nargs='+')
    sub.add_parser('init',help='Initialize empty, separate information compartments')
    sub.add_parser('status',help='Print plain-language role and compartment status')
    p=sub.add_parser('source',help='Capture an authorized local original and provenance metadata')
    p.add_argument('--metadata',required=True);p.add_argument('--file',required=True)
    p=sub.add_parser('import',help='Import normalized JSONL event, fact or outcome records')
    p.add_argument('kind',choices=['events','facts','outcomes']);p.add_argument('file')
    p=sub.add_parser('register',help='Freeze a research plan and whole event roster')
    p.add_argument('plan')
    p=sub.add_parser('run',help='Execute a bounded chronological replay; not a software test')
    p.add_argument('run_id');p.add_argument('--max-games',type=int,default=500)
    p=sub.add_parser('forecast',help='Seal one allowed forecast without revealing its outcome')
    p.add_argument('run_id');p.add_argument('event_id')
    p=sub.add_parser('reveal',help='Reveal completed results only for already-sealed registered events')
    p.add_argument('run_id')
    p=sub.add_parser('dossier',help='Investigate a revealed case against similar failures and controls')
    p.add_argument('case_id');p.add_argument('--export',action='store_true')
    p=sub.add_parser('report',help='Compare retained forecast tracks for a registered research run')
    p.add_argument('run_id');p.add_argument('--export',action='store_true')
    p=sub.add_parser('patterns',help='List candidate patterns and their forward observations')
    p.add_argument('--run-id')
    sub.add_parser('film-queue',help='List queued film investigations; no automatic video claims')
    p=sub.add_parser('film-note',help='Record an actual evidence-linked film observation')
    p.add_argument('json_file')
    p=sub.add_parser('play-log',help='Import a normalized postgame play log into outcome-only storage')
    p.add_argument('event_id');p.add_argument('source_id');p.add_argument('jsonl_file')
    p=sub.add_parser('film-frames',help='Sample an authorized local video through installed ffmpeg')
    p.add_argument('video');p.add_argument('output');p.add_argument('--seconds',nargs='+',required=True,type=float)
    p=sub.add_parser('film-worker',help='Use an explicitly installed external media reviewer')
    p.add_argument('request_json');p.add_argument('command',nargs=argparse.REMAINDER)
    p=sub.add_parser('public-feed-import',help='Import a captured, source-bound pregame feed with provenance categories')
    p.add_argument('manifest_json')
    p=sub.add_parser('public-feed-evidence',help='List historical eligibility classes, including retrospective claims')
    p.add_argument('event_id')
    p=sub.add_parser('lens-propose',help='Queue a film-born candidate public indicator without backdating')
    p.add_argument('request_json')
    sub.add_parser('lens-queue',help='List pending LENS feature proposals; no automatic approvals')
    p=sub.add_parser('lens-brief',help='Export a candidate new-schema brief, never an active feature')
    p.add_argument('request_id')
    p=sub.add_parser('publisher-claim',help='Register a publisher/domain identity CLAIM (not verified ownership)')
    p.add_argument('manifest_json')
    p=sub.add_parser('trust-root',help='Record an external cryptographic public-key or CA-bundle pin')
    p.add_argument('manifest_json');p.add_argument('trusted_material_file')
    p=sub.add_parser('witness-import',help='Verify and record supplied Ed25519 or RFC3161 exact-byte witness')
    p.add_argument('manifest_json');p.add_argument('witness_file')
    p.add_argument('--detached-signature',help='Raw detached Ed25519 signature file')
    p=sub.add_parser('source-dossier',help='Report source byte custody, claims and witnessed timing separately')
    p.add_argument('source_id');p.add_argument('--event-id')
    p=sub.add_parser('feature-protocol-freeze',help='Freeze a future-only research proxy protocol (NOT activation)')
    p.add_argument('manifest_json')
    sub.add_parser('feature-protocol-list',help='List future-only proposed feature protocol versions')
    p=sub.add_parser('feature-protocol-brief',help='View new future proxy protocol and recorded observations')
    p.add_argument('version_id')
    p=sub.add_parser('proxy-observe',help='Record future publicly sourced proxy in GENESIS only')
    p.add_argument('manifest_json')
    p=sub.add_parser('pbp-import',help='Import source-captured NFL/normalized PBP into outcome-only storage')
    p.add_argument('manifest_json')
    p=sub.add_parser('edge-triage',help='Compare a missed forecast with pregame-matched failures and controls')
    p.add_argument('case_id');p.add_argument('--as-of')
    p.add_argument('--manifest-map',help='JSON map from event IDs to selected PBP manifest IDs')
    p.add_argument('--limit-each',type=int,default=12)
    p=sub.add_parser('film-cues',help='Register operator-supplied legitimate play/video timecode links')
    p.add_argument('cues_json')
    p=sub.add_parser('film-packet',help='Generate source-linked review assignments for each comparison group')
    p.add_argument('triage_id');p.add_argument('--max-per-group',type=int,default=8)
    p=sub.add_parser('legacy-predict',help='Invoke original sealed run/pass pipeline, without reveal')
    p.add_argument('--legacy-source',default=str(Path(__file__).resolve().parent.parent/'legacy'/'source'))
    p.add_argument('--input',required=True,nargs='+');p.add_argument('--out',required=True);p.add_argument('--upstream-hashes')
    p=sub.add_parser('legacy-reveal',help='Invoke original outcome reveal in a separate process')
    p.add_argument('--legacy-source',default=str(Path(__file__).resolve().parent.parent/'legacy'/'source'))
    p.add_argument('--prepared',required=True);p.add_argument('--predicted',required=True);p.add_argument('--out',required=True)
    p=sub.add_parser('serve',help='Start a local-only operator console; not public hosting')
    p.add_argument('--port',type=int,default=8765)
    return root


def main(argv: list[str] | None=None) -> int:
    args=parser().parse_args(argv)
    try:
        repo,policy,specs=load(args.root,args.config)
        engine=Replay(repo,policy,specs)
        result={}
        if args.action=='fl05-trace':
            from .proving_ground import ProvingGround
            result=ProvingGround(Path(args.root)/'proving_ground',args.evidence_root).run(args.run_id,read_json(args.request_json))
        elif args.action.startswith('breakthrough-'):
            from .breakthrough.__main__ import execute
            action=args.action.removeprefix('breakthrough-')
            result=execute(action,read_json(args.request_json) if hasattr(args,'request_json') else {},getattr(args,'registry',None))
        elif args.action=='oracle-encounter-context': result=engine.encounter_context(read_json(args.request_json))
        elif args.action=='oracle-nhl-encounters': result=engine.nhl_encounter_source(read_json(args.request_json))
        elif args.action=='oracle-bind-current': result=engine.matchup_bindings(read_json(args.requests_json))
        elif args.action=='oracle-tracked-handoff': result=engine.tracked_handoff(read_json(args.request_json))
        elif args.action=='nba-opponent-index':
            from .opponent_index import build
            result=build(repo,args.index_path,args.expected_sha256,args.output_file)
        elif args.action=='oracle-career-batch': result=engine.career_batch(read_json(args.requests_json))
        elif args.action=='oracle-archive-career': result=engine.archive_career(read_json(args.request_json))
        elif args.action=='oracle-performance-batch': result=engine.performance_batch(read_json(args.requests_json))
        elif args.action=='oracle-priced-thresholds': result=engine.priced_thresholds(read_json(args.request_json))
        elif args.action=='edge-matchup-show':
            from .matchup_context import saved_matchup
            result=saved_matchup(engine.repo,read_json(args.request_json),args.evidence_dir)
        elif args.action=='edge-discover':
            from .edge_discovery import EdgeDiscovery
            result=EdgeDiscovery(engine.repo).run(read_json(args.request_json))
        elif args.action=='oracle-scenario-review': result=engine.scenario_review(read_json(args.request_json))
        elif args.action=='oracle-gems-batch': result=engine.gems_batch(read_json(args.request_json))
        elif args.action=='oracle-consensus-compare': result=engine.consensus_compare(read_json(args.request_json))
        elif args.action=='oracle-pregame-batch': result=engine.pregame_batch(read_json(args.requests_json))
        elif args.action=='oracle-input-build':
            from .oracle_pregame import OraclePregame
            result=OraclePregame(repo,policy).assemble(read_json(args.request_json))
        elif args.action=='oracle-nba-forecast': result=engine.nba_forecast(read_json(args.request_json))
        elif args.action=='oracle-pattern-status': result=pattern_inventory()
        elif args.action=='oracle-pattern-coa': result=engine.pattern_coa(read_json(args.request_json))
        elif args.action=='oracle-football-install': result=OracleFootball(repo,policy).install()
        elif args.action=='oracle-football-status': result=OracleFootball(repo,policy).status()
        elif args.action=='oracle-football-forecast': result=engine.football_forecast(read_json(args.request_json))
        elif args.action=='oracle-football-batch': result=engine.football_batch(read_json(args.requests_json))
        elif args.action=='nba-baseline-freeze': result=freeze_protocol(repo,read_json(args.manifest_json))
        elif args.action=='nba-baseline-run': result,_rows=benchmark(repo,read_json(args.manifest_json))
        elif args.action=='player-context-report':
            m=read_json(args.manifest_json); result=PlayerContext(repo).summary(m['source_id'],m['game'],m.get('as_of'))
        elif args.action=='bulk-history-build': result=BulkHistory(repo).build(read_json(args.manifest_json),args.output_file)
        elif args.action=='bulk-history-query': result=BulkHistory.query(args.index_file,args.person_id,args.stat,args.season,before_date=args.before_date,limit=args.limit)
        elif args.action=='prop-date-source': result=PropDates(repo).capture(read_json(args.manifest_json),args.source_file)
        elif args.action=='prop-history-source': result=PropHistory(repo).capture(read_json(args.manifest_json),args.source_file)
        elif args.action=='prop-history-report': result=PropHistory(repo).report(read_json(args.manifest_json))
        elif args.action=='market-interpret': result=PairedMarket(repo).interpret(read_json(args.manifest_json))
        elif args.action=='market-compare': result=PairedMarket(repo).compare(args.home_quote_id,args.away_quote_id,args.seal_key,args.engine,interpretation_id=args.interpretation_id,as_of=args.as_of)
        elif args.action=='pick-availability': result=MarketAvailabilityEvidence(repo).availability(read_json(args.manifest_json))
        elif args.action=='pick-quote': result=MarketAvailabilityEvidence(repo).quote(read_json(args.manifest_json))
        elif args.action=='oracle-shadow-register': result=OracleEvidenceShadow(repo,policy,specs).register(read_json(args.manifest_json))
        elif args.action=='oracle-shadow-artifact': result={'artifact':OracleEvidenceShadow(repo,policy,specs).artifact(args.protocol_id)}
        elif args.action=='evaluation-register': result=ForecastEvaluation(repo,policy).register(read_json(args.manifest_json))
        elif args.action=='evaluation-report': result=ForecastEvaluation(repo,policy).report(args.evaluation_id)
        elif args.action=='pick-open': result=PickResearch(repo).open(read_json(args.manifest_json))
        elif args.action=='pick-collect-schedules': result=ScheduleCollector(repo).collect(args.candidate_ids)
        elif args.action=='pick-import-schedule': result=CapturedScheduleImport(repo).ingest(read_json(args.manifest_json),args.source_file,args.candidate_ids)
        elif args.action=='pick-observe': result=PickResearch(repo).observe(read_json(args.manifest_json))
        elif args.action=='pick-assess': result=PickResearch(repo).assess(args.candidate_id,as_of=args.as_of,freshness_minutes=args.freshness_minutes)
        elif args.action=='pick-queue': result={'candidates':PickResearch(repo).queue()}
        elif args.action=='init':
            repo.initialize();result={'workspace':str(repo.root),'status':'EMPTY_RESEARCH_WORKSPACE','fortress':'HOLD'}
        elif args.action=='status': result=status(repo)
        elif args.action=='source': result=Intake(repo,policy).source(read_json(args.metadata),args.file)
        elif args.action=='import': result=Intake(repo,policy).import_jsonl(args.kind,args.file)
        elif args.action=='register': result=engine.register(read_json(args.plan))
        elif args.action=='run': result=engine.run(args.run_id,args.max_games)
        elif args.action=='forecast': result=engine.forecast(args.run_id,args.event_id)
        elif args.action=='reveal':
            plan=engine._plan(args.run_id)
            result={'cases':engine.release_known(args.run_id,now(),set(plan['event_ids']))}
        elif args.action=='dossier':
            result=CaseInvestigator(repo,policy,specs).dossier(args.case_id)
            if args.export:
                folder=repo.export('dossier:'+args.case_id+':'+str(__import__('time').time_ns()),result)
                result=dict(result,export_directory=str(folder))
        elif args.action=='report':
            result=run_report(repo,args.run_id)
            if args.export:
                folder=repo.export('run:'+args.run_id+':'+str(__import__('time').time_ns()),result)
                (folder/'report.md').write_text(markdown(result),encoding='utf-8')
                result=dict(result,export_directory=str(folder))
        elif args.action=='patterns':
            rows=repo.rows('patterns','candidate')
            rows=[p for p in rows if not args.run_id or p['run_id']==args.run_id]
            result={'patterns':[dict(p,forward=engine.lab.forward_summary(p['pattern_id'],now())) for p in rows]}
        elif args.action=='film-queue': result={'queue':repo.rows('film','queue')}
        elif args.action=='film-note': result=FilmDesk(repo).annotate(read_json(args.json_file))
        elif args.action=='play-log': result=FilmDesk(repo).play_log(args.event_id,args.source_id,args.jsonl_file)
        elif args.action=='film-frames': result={'frames':FilmDesk(repo).frames(args.video,args.seconds,args.output)}
        elif args.action=='film-worker': result={'notes':FilmDesk(repo).external_review(args.command,read_json(args.request_json))}
        elif args.action=='public-feed-import':
            result=PregameFeedIntake(repo,policy,specs).ingest(read_json(args.manifest_json))
        elif args.action=='public-feed-evidence':
            result=PregameFeedIntake(repo,policy,specs).evidence(args.event_id)
        elif args.action=='lens-propose':
            result=LensRequests(repo).propose(read_json(args.request_json))
        elif args.action=='lens-queue': result=LensRequests(repo).queue()
        elif args.action=='lens-brief': result=LensRequests(repo).brief(args.request_id)
        elif args.action=='publisher-claim':
            result=SourceAttestations(repo,policy).identify_publisher(read_json(args.manifest_json))
        elif args.action=='trust-root':
            result=SourceAttestations(repo,policy).pin_root(
                read_json(args.manifest_json),args.trusted_material_file)
        elif args.action=='witness-import':
            result=SourceAttestations(repo,policy).import_witness(
                read_json(args.manifest_json),args.witness_file,args.detached_signature)
        elif args.action=='source-dossier':
            result=SourceAttestations(repo,policy).source_dossier(args.source_id,args.event_id)
        elif args.action=='feature-protocol-freeze':
            result=FeatureVersionRegistry(repo,policy,specs).freeze_candidate(
                read_json(args.manifest_json))
        elif args.action=='feature-protocol-list':
            result=FeatureVersionRegistry(repo,policy,specs).queue()
        elif args.action=='feature-protocol-brief':
            result=FeatureVersionRegistry(repo,policy,specs).brief(args.version_id)
        elif args.action=='proxy-observe':
            result=FeatureVersionRegistry(repo,policy,specs).observe_future(
                read_json(args.manifest_json))
        elif args.action=='pbp-import':
            result=HistoricalPlayIntake(repo,policy).ingest(read_json(args.manifest_json))
        elif args.action=='edge-triage':
            manifest_map=read_json(args.manifest_map) if args.manifest_map else None
            result=EdgeTriage(repo,policy,specs).build(
                args.case_id,limit_each=args.limit_each,pool_as_of=args.as_of,
                manifest_by_event=manifest_map)
        elif args.action=='film-cues':
            result=FilmResearch(repo).register_cues(read_json(args.cues_json))
        elif args.action=='film-packet':
            result=FilmResearch(repo).packet(args.triage_id,args.max_per_group)
        elif args.action=='legacy-predict':
            result=FrozenPlayPipeline(args.legacy_source).prepare_and_predict(args.input,args.out,args.upstream_hashes)
        elif args.action=='legacy-reveal':
            result=FrozenPlayPipeline(args.legacy_source).reveal(args.prepared,args.predicted,args.out)
        elif args.action=='serve':
            from .console import serve
            serve(args.root,args.config,args.port);return 0
        print(json.dumps(result,indent=2,allow_nan=False))
        return 0
    except (FamilyError,OSError,ValueError,KeyError,TypeError) as error:
        print(json.dumps({'status':'BLOCKED','error':str(error),'fortress':'HOLD'}),file=sys.stderr)
        return 2

if __name__=='__main__': raise SystemExit(main())
