"""B37 hypothesis discovery, not prospective validation or probability fitting.

Searches prior-only conditions; preserves all hypotheses including null/sparse
and contradictory results. Outcome-selected rankings are investigative only.
"""
from itertools import combinations
from statistics import mean, median
from pathlib import Path
import hashlib
from .domain import FamilyError, digest, moment, now, identifier
from .evidence_scenarios import EvidenceScenarios, pointer

ENGINE = 'EDGE_DISCOVERY_B37_V1'
FEATURES = ('prior_production', 'prior_workload', 'prior_efficiency', 'prior_trend')


def sealed(packet):
    body = dict(packet)
    seal = body.pop('seal_hash', None)
    if digest(body) != seal:
        raise FamilyError('Changed sealed discovery input.')
    return packet


def features(rows, starts):
    """Only rows ended strictly before the measured game's source start.

    Tied conservative season bounds never invent within-season ordering.
    Expanding cutpoints exclude the current observation and all later games.
    """
    ordered = sorted(rows, key=lambda r: (moment(r['ended_at']), r['game_id']))
    result = []
    for row in ordered:
        prior = [p for p in ordered if moment(p['ended_at']) < moment(starts[row['game_id']])]
        if len(prior) < 3:
            result.append(dict(row=row, conditions={}, missing=list(FEATURES), prior_game_ids=[]))
            continue
        boundary = moment(prior[-3]['ended_at'])
        recent = [r for r in prior if moment(r['ended_at']) >= boundary]
        conditions = {}
        production = mean(r['value'] for r in recent)
        conditions['prior_production'] = 'high' if production > median(r['value'] for r in prior) else 'low_or_equal'
        first, last = moment(recent[0]['ended_at']), moment(recent[-1]['ended_at'])
        if first < last:
            earlier=mean(r['value'] for r in recent if moment(r['ended_at'])==first)
            later=mean(r['value'] for r in recent if moment(r['ended_at'])==last)
            conditions['prior_trend'] = 'rising' if later > earlier else 'flat_or_falling'
        exposed = [r for r in prior if r['exposure'] is not None and r['exposure'] > 0]
        if len(exposed) >= 3 and all(r['exposure'] is not None and r['exposure'] > 0 for r in recent):
            conditions['prior_workload'] = 'high' if mean(r['exposure'] for r in recent) > median(r['exposure'] for r in exposed) else 'low_or_equal'
            conditions['prior_efficiency'] = 'high' if mean(r['value']/r['exposure'] for r in recent) > median(r['value']/r['exposure'] for r in exposed) else 'low_or_equal'
        result.append(dict(row=row, conditions=conditions, missing=[f for f in FEATURES if f not in conditions], prior_game_ids=[r['game_id'] for r in prior], prior_expected=production, residual=row['value']-production))
    return result


def discover(rows, candidate, starts):
    if len({r['game_id'] for r in rows}) != len(rows):
        raise FamilyError('Discovery requires deduplicated accepted observations.')
    if any(r['game_id'] == candidate['event_id'] or moment(r['ended_at']) >= moment(candidate['starts_at']) for r in rows):
        raise FamilyError('Target or future outcomes cannot enter discovery.')
    fs = features(rows, starts)
    hypotheses = []
    # Exhaustive enumerated one/two-condition search; no selective reporting.
    specs = []
    for width in (1, 2):
        for keys in combinations(FEATURES, width):
            combos = sorted({tuple(f['conditions'][k] for k in keys) for f in fs if all(k in f['conditions'] for k in keys)})
            for values in combos:
                specs.append(dict(zip(keys, values)))
    # Team encounters are recorded labels, not verified individual matchups.
    specs.append({'recorded_opponent': candidate['opponent_id']})
    current = features(rows + [dict(game_id=candidate['event_id'], ended_at=candidate['starts_at'], value=0, exposure=None)], dict(starts, **{candidate['event_id']:candidate['starts_at']}))[-1]['conditions']
    for spec in specs:
        keys = list(spec)
        eligible = [f for f in fs if f.get('residual') is not None and (keys == ['recorded_opponent'] or all(k in f['conditions'] for k in keys))]
        selected = [f for f in eligible if all((f['row']['opponent_id'] if k == 'recorded_opponent' else f['conditions'].get(k)) == v for k,v in spec.items())]
        controls = [f for f in eligible if f not in selected]
        def group(items):
            values = [f.get('residual') for f in items if f.get('residual') is not None]
            return dict(n=len(items),mean=mean(values) if values else None,game_ids=[f['row']['game_id'] for f in items])
        sg, cg = group(selected), group(controls)
        delta = sg['mean']-cg['mean'] if selected and controls else None
        direction = 'higher' if delta is not None and delta > 0 else 'lower' if delta is not None and delta < 0 else 'undetermined'
        support=[]; counter=[]; neutral=[]
        for f in selected:
            v=f['residual']; ref=cg['mean']
            if ref is None or direction=='undetermined' or v==ref:neutral.append(f['row']['game_id'])
            elif (v>ref)==(direction=='higher'):support.append(f['row']['game_id'])
            else:counter.append(f['row']['game_id'])
        # Disjoint chronological halves; no p-values or validated accuracy claim.
        split=len(selected)//2; eras=[]
        for subset in (selected[:split],selected[split:]):
            eras.append(mean(f['residual'] for f in subset)-cg['mean'] if subset and controls else None)
        reversal=all(x is not None for x in eras) and eras[0]*eras[1]<0
        hypotheses.append(dict(id='H_'+digest(spec)[:16],conditions=spec,selected=sg,contrast=cg,mean_difference=delta,
            direction=direction,support_game_ids=support,counterexample_game_ids=counter,neutral_game_ids=neutral,
            chronological_half_differences=eras,possible_reversal=reversal,
            current_applicability='UNKNOWN_RECORDED_OPPONENT_IDENTITY' if keys==['recorded_opponent'] else 'MATCHES_PRIOR_ONLY_FEATURES' if all(current.get(k)==v for k,v in spec.items()) else 'DOES_NOT_MATCH_PRIOR_ONLY_FEATURES',
            status='SPARSE_RETAINED' if min(len(selected),len(controls))<5 else 'EXPLORATORY_ASSOCIATION',
            causal=False,calibrated=False,numeric_forecast_adjustment=None))
    ledger=[dict(game_id=f['row']['game_id'],conditions=f['conditions'],missing=f['missing'],prior_game_ids=f['prior_game_ids'],prior_expected=f.get('prior_expected'),production_residual=f.get('residual'),
        source_refs=f['row']['value_refs']+f['row']['exposure_refs'],identity_ref=f['row']['game_id_ref'],starts_at_ref=f['row']['starts_at_ref']) for f in fs]
    return dict(hypotheses=hypotheses,feature_ledger=ledger,current_features=current,
        search_family_size=len(hypotheses),selection_warning='Outcome-conditioned exploratory search: effects can be noise, confounding or multiple-comparison artifacts. No performance validation conducted.',
        measurement='Production minus prior-only recent-window mean; descriptive residual, not a fitted forecast.',
        contrast_definition='Within subject, same accepted source stage; eligible nonmatching conditions, not randomized controls.',
        target_threshold_used_for_discovery=False,all_hypotheses_retained=True)


class EdgeDiscovery:
    def __init__(self,repo): self.repo=repo
    def run(self,request):
        if set(request)!={'id','review_id'}:raise FamilyError('Exact discovery request required.')
        for v in request.values():identifier(v)
        key='edge-discovery:'+request['id'];old=self.repo.get('patterns',key)
        if old:
            sealed(old)
            if old['request_hash']!=digest(request):raise FamilyError('Immutable discovery request changed.')
            return old
        review=self.repo.get('predictions','oracle-scenario-review:'+request['review_id'])
        if not review:raise FamilyError('Saved scenario evidence review required.')
        sealed(review);edge=sealed(review['edge']);sealed(review['redteam']);sealed(review['oracle'])
        engine=EvidenceScenarios(self.repo);clock=now();starts={}
        # Recheck originals, then reapply original accepted-row verification.
        accepted=engine.edge(edge['source_id'],review['issued_at'])
        if accepted['observations']!=edge['observations']:raise FamilyError('Accepted source history changed.')
        for row in edge['observations']:
            ref=row['starts_at_ref'];raw,_=engine.source(ref['source_id'],clock)
            starts[row['game_id']]=pointer(raw,ref['pointer'])
        result=dict(engine=ENGINE,id=request['id'],request_hash=digest(request),issued_at=clock,
            source_review_seal=review['seal_hash'],source_evidence_issued_at=review['issued_at'],candidate=edge['candidate'],
            scope='DISCOVERY_FROM_SAVED_SOURCE_SNAPSHOT_NOT_FRESH_PREGAME_REPORT',
            discovery=discover(edge['observations'],edge['candidate'],starts),
            retained_observations=edge['retained'],retained_context=edge['findings'],
            investigation_queue=[dict(topic=t,status='NEEDS_SOURCE_LINKED_EVIDENCE',reason=reason) for t,reason in [
                ('OPPONENT_ARCHETYPES','Need identified opponent player/unit and pre-encounter coverage, pressure or scheme metrics; team label is insufficient.'),
                ('SOCIAL_AND_FAN_LEADS','Need current captured public claims with corroboration and source clocks; no sentiment multiplier.'),
                ('FILM','Need authorized timecoded footage; zero film frames viewed.'),
                ('SCHEDULE_AND_GAME_STATE','Need source-bound travel, rest, pace and situational data before encounter; not inferred from outcome.')]],
            source_access_receipts=engine.accesses,implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            outcomes_compartment_read=False,prospective_validation_run=False,frozen_models_modified=False)
        result['seal_hash']=digest(result)
        self.repo.append('patterns','edge_discovery',key,result,clock,edge['candidate']['event_id'])
        self.consume(result,review,clock)
        return result
    def consume(self,discovery,review,clock):
        sealed(discovery);sealed(review)
        if discovery['source_review_seal']!=review['seal_hash']:raise FamilyError('Discovery review mismatch.')
        receipt=dict(engine='ORACLE_DISCOVERY_CONSUMER_B37_V1',discovery_seal=discovery['seal_hash'],
            source_forecast_seal=review['oracle']['seal_hash'],consumed_hypothesis_ids=[h['id'] for h in discovery['discovery']['hypotheses']],
            support_and_counterexamples_consumed=True,unknown_topics=[q['topic'] for q in discovery['investigation_queue']],
            use='RESEARCH_EXPLANATION_AND_NEXT_EVIDENCE_REQUESTS',forecast_recalculated=False,numeric_adjustment=None,
            actionable=False,calibrated=False,issued_at=clock,fortress='HOLD',vault='NO_PROMOTION')
        receipt['seal_hash']=digest(receipt)
        return self.repo.append('predictions','oracle_discovery_handoff','oracle-discovery:'+discovery['id'],receipt,clock)
