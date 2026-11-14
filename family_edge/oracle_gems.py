"""Exact-price gem research: frozen forecasts plus explicit workload sensitivity.

No model training, outcome reads, or release authorization. Missing evidence is
retained. A high hit rate alone never makes a value candidate.
"""
import hashlib
import json
import math
from datetime import timedelta
from statistics import median
from pathlib import Path
import numpy as np
from .domain import FamilyError, digest, finite, identifier, moment, now
from .market_consensus import consensus
from .paired_market import implied_probability

ENGINE = 'ORACLE_GEMS_B33_V1'


def distribution(projection):
    """Rebuild the SAME integer masses used by OraclePerformance.reconstruct."""
    rows = projection.get('thresholds', [])
    if projection.get('method') != 'FROZEN_THRESHOLD_SURVIVAL_RECONSTRUCTION_V1' or not rows:
        raise FamilyError('Saved frozen threshold distribution required; do not invent a probability from a mean.')
    cap = projection['support'][1]
    if type(cap) is not int or not 0 <= cap <= 10000:
        raise FamilyError('Bounded integer support required.')
    lines = [finite(r['line'], 'threshold') for r in rows]
    ps = [finite(r['reconciled_over_estimate'], 'survival') for r in rows]
    if lines != sorted(set(lines)) or not -.5 < lines[0] <= lines[-1] < cap + .5:
        raise FamilyError('Invalid distribution thresholds.')
    if any(not 0 <= p <= 1 for p in ps) or any(a < b for a, b in zip(ps, ps[1:])):
        raise FamilyError('Nonmonotone saved survival.')
    survival = np.interp(np.arange(cap + 2) - .5, [-.5] + lines + [cap + .5], [1.] + ps + [0.])
    return [(i, float(p)) for i, p in enumerate(survival[:-1] - survival[1:])]


def probabilities(masses, line, side):
    line = finite(line, 'exact line')
    if side not in ('over', 'under'):
        raise FamilyError('Explicit over/under required.')
    over = sum(p for x, p in masses if x > line)
    push = sum(p for x, p in masses if x == line)
    under = sum(p for x, p in masses if x < line)
    if any(not math.isfinite(p) or p < -1e-10 for _, p in masses) or not math.isclose(over + under + push, 1., abs_tol=1e-8):
        raise FamilyError('Invalid probability mass.')
    win, loss = (over, under) if side == 'over' else (under, over)
    return dict(win=win, push=push, loss=loss,
                conditional_win=win / (1 - push) if push < 1 else None)


def expected_return(p, price):
    implied_probability(price)  # validates finite American odds
    profit = price / 100 if price > 0 else 100 / -price
    return p['win'] * profit - p['loss']  # push returns stake


def workload_distributions(packet, forecast, as_of):
    """Per-exposure empirical sensitivity; never promoted over frozen patterns.

    Stochastic rounding preserves the scaled count mean. Each observed game
    has equal weight. Scenarios remain separate; no guessed blend coefficient.
    """
    required = {'schema', 'event_id', 'league', 'starts_at', 'participant', 'stat',
                'target_stage', 'exposure_unit', 'scenarios', 'observations', 'scenario_basis'}
    if set(packet) != required or packet['schema'] != 'family.gem.workload.v1':
        raise FamilyError('Strict workload sensitivity packet required.')
    f = forecast['forecast']
    for key in ('event_id', 'league', 'starts_at'):
        if packet[key] != forecast[key]:
            raise FamilyError('Workload event identity mismatch.')
    if packet['participant'] != f['participant'] or packet['stat'] != f['stat']:
        raise FamilyError('Workload player/stat mismatch.')
    units = {'NBA': 'minutes', 'NFL': 'snaps', 'NHL': 'toi_minutes'}
    if units.get(packet['league']) != packet['exposure_unit']:
        raise FamilyError('Explicit sport exposure units required; college player props unsupported.')
    if not packet['target_stage'] or not packet['scenario_basis']:
        raise FamilyError('Declare stage and scenario assumption.')
    scenarios = packet['scenarios']
    if set(scenarios) != {'low', 'central', 'high'}:
        raise FamilyError('Low, central, high workload scenarios required.')
    exposures = [finite(scenarios[k], 'workload') for k in ('low', 'central', 'high')]
    if not 0 < exposures[0] <= exposures[1] <= exposures[2] <= 1000:
        raise FamilyError('Ordered positive bounded exposure scenarios required.')
    rows = packet['observations']
    if not isinstance(rows, list) or not 2 <= len(rows) <= 10000:
        raise FamilyError('At least two measured observations required; retain sparse evidence.')
    seen = set()
    for r in rows:
        if set(r) != {'game_id', 'ended_at', 'stage', 'value', 'exposure'}:
            raise FamilyError('Strict workload observation required; outcomes are not features.')
        if r['game_id'] == forecast['event_id'] or r['game_id'] in seen:
            raise FamilyError('Target game or repeated game in observations.')
        seen.add(r['game_id'])
        if moment(r['ended_at']) >= min(moment(as_of), moment(forecast['starts_at'])):
            raise FamilyError('Observation is not prior to forecast knowledge and target.')
        if r['stage'] != packet['target_stage']:
            raise FamilyError('Workload stage transfer requires separate evidence, not silent mixing.')
        v, e = finite(r['value'], 'measured count'), finite(r['exposure'], 'measured exposure')
        if v < 0 or v != int(v) or not 0 < e <= 1000:
            raise FamilyError('Measured nonnegative integer count and positive exposure required.')
    result = {}
    for label, exposure in zip(('low', 'central', 'high'), exposures):
        masses = {}
        for r in rows:
            scaled = r['value'] * exposure / r['exposure']
            if scaled > 10000:
                raise FamilyError('Extreme scaled count; retain for investigation.')
            lo = math.floor(scaled); frac = scaled - lo
            masses[lo] = masses.get(lo, 0.) + (1 - frac) / len(rows)
            masses[lo + 1] = masses.get(lo + 1, 0.) + frac / len(rows)
        result[label] = sorted(masses.items())
    return result


def rank_research(rows, limit=10):
    """One player/game per research shortlist; all others stay in the queue."""
    ordered = sorted((r for r in rows if r.get('robust_expected_return') is not None),
                     key=lambda r: (-r['robust_expected_return'], r['candidate_id'], r['line'], r['side']))
    selected = []; players = set(); games = set()
    for row in ordered:
        if row['robust_expected_return'] <= 0:
            row['selection_note'] = 'NONPOSITIVE_RESEARCH_VALUE'; continue
        player = (row['league'], row['participant'])
        if player in players or row['event_id'] in games:
            row['selection_note'] = 'SHARED_PLAYER_OR_GAME_RETAINED'; continue
        if len(selected) >= limit:
            row['selection_note'] = 'OUTSIDE_SHORTLIST_RETAINED'; continue
        row['selection_note'] = 'RESEARCH_SHORTLIST_ONLY'
        selected.append(row); players.add(player); games.add(row['event_id'])
    return selected


class OracleGems:
    def __init__(self, repo):
        self.repo = repo

    def source(self, sid, when, *, allow_stale=False, decode_json=True):
        identifier(sid)
        source = self.repo.get('public', 'source:' + sid) or self.repo.get('genesis', 'source:' + sid)
        if not source:
            raise FamilyError('Captured source missing; candidate retained.')
        sha = source['local_sha256']
        if not isinstance(sha,str) or len(sha)!=64 or any(c not in '0123456789abcdef' for c in sha):
            raise FamilyError('Invalid captured source digest.')
        path = self.repo.root / 'raw' / sha
        if path.is_symlink() or not path.is_file():
            raise FamilyError('Captured original unavailable.')
        raw = path.read_bytes()
        if len(raw) > 10_000_000 or hashlib.sha256(raw).hexdigest() != source['local_sha256']:
            raise FamilyError('Captured original hash mismatch or oversized.')
        if any(moment(source[k]) > moment(when) for k in ('captured_at', 'public_available_at')):
            raise FamilyError('Source knowledge postdates evaluation.')
        if not allow_stale and moment(when) - moment(source['captured_at']) > timedelta(minutes=60):
            raise FamilyError('Source stale; refresh without backdating.')
        return (json.loads(raw) if decode_json else raw), source

    def evaluate(self, request, when):
        if set(request) != {'candidate_id', 'performance_id', 'market_source_id', 'workload_source_id'}:
            raise FamilyError('Exact candidate, sealed forecast, market source and optional workload source IDs required.')
        identifier(request['candidate_id']); identifier(request['performance_id'])
        f = self.repo.get('predictions', 'oracle-performance:' + request['performance_id'])
        if not f or f.get('status') != 'PERFORMANCE_SEALED':
            raise FamilyError('Sealed performance forecast required.')
        if f.get('candidate_id') != request['candidate_id']:
            raise FamilyError('Candidate ID differs from sealed forecast.')
        body = dict(f); seal = body.pop('seal_hash', None)
        if digest(body) != seal:
            raise FamilyError('Performance seal changed.')
        if moment(when) >= moment(f['starts_at']) or moment(f['issued_at']) > moment(when):
            raise FamilyError('Future pregame forecast required; no live/postgame reuse.')
        blockers = []
        if moment(when) - moment(f['issued_at']) > timedelta(minutes=60):
            blockers.append('FROZEN_FORECAST_STALE_REFRESH_REQUIRED')
        # Recheck the original frozen input without changing its bytes or seal.
        _, source = self.source(f['source_id'], when, allow_stale=True)
        if moment(when)-moment(source['captured_at']) > timedelta(minutes=60):
            blockers.append('FROZEN_INPUT_SOURCE_STALE_REFRESH_REQUIRED')
        if any(moment(source[k]) > moment(f['issued_at']) for k in ('captured_at','public_available_at')):
            raise FamilyError('Original forecast input postdates its issue time.')
        if source['local_sha256'] != f['source_sha256']:
            raise FamilyError('Frozen forecast input identity changed.')
        if f['forecast']['kind'] != 'PLAYER_PERFORMANCE' or f['league'] == 'CFB':
            raise FamilyError('This value route supports count player props; college props prohibited.')
        base = distribution(f['forecast']['projection'])
        variants = {'frozen_pattern': base}
        workload_sha = None
        if request['workload_source_id']:
            wp, ws = self.source(request['workload_source_id'], when)
            if ws.get('parent_source_id'):
                _, parent = self.source(ws['parent_source_id'], when)
                if parent['local_sha256'] != ws.get('parent_sha256'):
                    raise FamilyError('Workload parent source hash changed.')
            variants.update({'workload_' + k: v for k, v in workload_distributions(wp, f, when).items()})
            workload_sha = ws['local_sha256']
        else:
            blockers.append('WORKLOAD_SENSITIVITY_MISSING')
        # Unknown availability/settlement remain release blockers, not invented confirmations.
        blockers += ['APPEARANCE_AND_TARGET_WORKLOAD_NOT_CONFIRMED', 'PROBABILITIES_UNCALIBRATED',
                     'SOURCE_AND_OPERATOR_IDENTITIES_NOT_INDEPENDENTLY_VERIFIED', 'SETTLEMENT_NOT_VERIFIED']
        if not request['market_source_id']:
            return [dict(candidate_id=request['candidate_id'], event_id=f['event_id'], league=f['league'],
                         participant=f['forecast']['participant'], status='INVESTIGATION',
                         blockers=blockers + ['EXACT_PAIRED_MARKET_PRICES_MISSING'], candidate_retained=True,
                         performance_seal=seal, workload_source_sha256=workload_sha,
                         workload_point_projections={k: sum(x*p for x,p in v) for k,v in variants.items()},
                         research_threshold_sensitivity=[dict(line=t['line'],side=side,probabilities={k:probabilities(v,t['line'],side) for k,v in variants.items()}) for t in f['forecast']['projection']['thresholds'] for side in ('over','under')],
                         robust_expected_return=None)]
        mp, ms = self.source(request['market_source_id'], when)
        for k in ('event_id', 'league', 'starts_at'):
            if mp[k] != f[k]:
                raise FamilyError('Exact market event identity mismatch.')
        c = mp['contract']; scope = f['performance_scope']
        if c['family'] != 'player_prop' or c['participant'] != f['forecast']['participant'] or c['stat'] != f['forecast']['stat']:
            raise FamilyError('Exact market player/stat mismatch.')
        if c['period'] != scope['period'] or c['overtime'] != scope['overtime']:
            raise FamilyError('Market period/overtime mismatch.')
        ref = consensus(mp, when, ms['captured_at'])
        groups = {}
        for q in ref['selected_quotes']:
            if q['price_for'] is not None and q['price_against'] is not None:
                groups.setdefault(q['line'], []).append(q)
        output = []
        for line, quotes in groups.items():
            for side, price_key in (('over', 'price_for'), ('under', 'price_against')):
                estimates = {k: probabilities(v, line, side) for k,v in variants.items()}
                returns = {k: median(expected_return(p, q[price_key]) for q in quotes) for k,p in estimates.items()}
                reasons = list(blockers)
                if len(quotes) < 2:
                    reasons.append('FEWER_THAN_TWO_EXACT_LINE_PAIRED_OPERATOR_GROUPS')
                robust = min(returns.values()) if len(quotes) >= 2 and len(variants) > 1 else None
                market_ref = median(q['paired_proportional_reference'] if side == 'over' else 1-q['paired_proportional_reference'] for q in quotes)
                output.append(dict(candidate_id=request['candidate_id'],event_id=f['event_id'],league=f['league'],
                    participant=c['participant'],stat=c['stat'],line=line,side=side,status='RESEARCH_VALUE_CANDIDATE' if robust is not None and robust > 0 else 'INVESTIGATION',
                    candidate_retained=True,blockers=reasons,probabilities=estimates,expected_returns=returns,
                    robust_expected_return=robust,market_conditional_reference=market_ref,
                    conditional_probability_gaps={k: p['conditional_win']-market_ref if p['conditional_win'] is not None else None for k,p in estimates.items()},
                    exact_quotes=[dict(book=q['book'],operator_group=q['operator_group'],price=q[price_key],quoted_at=q['quoted_at']) for q in quotes],
                    performance_seal=seal,market_source_sha256=ms['local_sha256'],workload_source_sha256=workload_sha,
                    model_disagreement=max(p['win'] for p in estimates.values())-min(p['win'] for p in estimates.values()),
                    market_excluded_quotes=ref['excluded_quotes'],validated_edge=False,actionable=False))
        if not output:
            raise FamilyError('No usable exact paired prices; original candidate retained.')
        return output

    def batch(self, request):
        if set(request) != {'id', 'candidates'} or not isinstance(request['candidates'], list) or not 1 <= len(request['candidates']) <= 500:
            raise FamilyError('Bounded gem batch with immutable id required.')
        identifier(request['id']); key = 'oracle-gems:' + request['id']
        old = self.repo.get('predictions', key)
        if old:
            body = dict(old); seal = body.pop('seal_hash', None)
            if digest(body) != seal or old['request_hash'] != digest(request):
                raise FamilyError('Immutable gem batch identity reused or seal changed.')
            return old
        when = now(); rows = []
        ids = [c.get('candidate_id') for c in request['candidates']]
        if len(set(ids)) != len(ids):
            raise FamilyError('Duplicate candidate IDs are ambiguous; retain one request per candidate.')
        for candidate in request['candidates']:
            try:
                rows.extend(self.evaluate(candidate, when))
            except (FamilyError, KeyError, TypeError, ValueError) as exc:
                rows.append(dict(candidate_id=candidate.get('candidate_id'), request=candidate,
                                 status='INVESTIGATION',candidate_retained=True,blockers=[str(exc)],robust_expected_return=None))
        shortlist = rank_research(rows)
        result = dict(engine=ENGINE,implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),id=request['id'],request_hash=digest(request),issued_at=when,
                      candidates=rows,research_shortlist=shortlist,input_candidate_count=len(ids),
                      retained_candidate_count=len(set(r['candidate_id'] for r in rows)),
                      ranking='Minimum scenario median exact-price return, then one player and game per shortlist; all candidates retained.',
                      workload_method='Unvalidated equal-game per-exposure sensitivity with stochastic rounding; scenarios are assumptions, not confirmed minutes.',
                      calibration='NOT_VALIDATED',outcomes_used=False,grade=None,fortress='HOLD',vault='NO_PROMOTION')
        result['seal_hash'] = digest(result)
        return self.repo.append('predictions','oracle_gems_batch',key,result,when)

    def threshold_compare(self, request):
        """Price existing sealed NHL goal-total thresholds without interpolating
        another total, inventing integer pushes, or treating settlement as known.
        """
        if set(request) != {'id','forecast_source_id','market_source_id'}:
            raise FamilyError('Exact source IDs required for frozen threshold comparison.')
        identifier(request['id']);key='oracle-priced-thresholds:'+request['id']
        old=self.repo.get('predictions',key)
        if old:
            body=dict(old);seal=body.pop('seal_hash',None)
            if digest(body)!=seal or old['request_hash']!=digest(request):raise FamilyError('Immutable threshold comparison changed.')
            return old
        when=now();worker,fs=self.source(request['forecast_source_id'],when)
        wrapper,ms=self.source(request['market_source_id'],when)
        if wrapper.get('units')!='goals':raise FamilyError('NHL goal-total unit identity required.')
        packet=wrapper['packet'];result=worker['result'];issued=result['issued_at']
        from .nhl_settlement import verify_rule_evidence
        rules=[]
        for rule_id in wrapper.get('rule_evidence_source_ids',[]):
            evidence,_=self.source(rule_id,when)
            rules.append(verify_rule_evidence(evidence,self.source,when))
        if packet['league']!='NHL' or result.get('current_outcomes_used') is not False or result.get('parameter_fit_performed') is not False:
            raise FamilyError('Frozen pregame NHL research only; no target outcomes or refit.')
        if moment(issued)>moment(when) or moment(issued)>=moment(packet['starts_at']):raise FamilyError('Forecast issue clock is not pregame.')
        if packet['contract']!={'family':'total','participant':'game','stat':'points','period':'full_game','overtime':'UNKNOWN','settlement':'UNKNOWN_NOT_VERIFIED'}:
            raise FamilyError('Explicit unknown settlement goal-total contract required.')
        if wrapper.get('source_start_difference_seconds') is None:raise FamilyError('Preserve source/anchor event-time reconciliation.')
        ref=consensus(packet,when,ms['captured_at']);rows=[];unmatched=[]
        for frozen in result['pattern_forecasts']:
            if frozen['event_id']!=packet['event_id'] or frozen['market']['stat']!='total':continue
            body=dict(frozen);seal=body.pop('seal_hash',None)
            if not seal or digest(body)!=seal:raise FamilyError('Frozen threshold seal changed.')
            if frozen['model_sha256']!='fcb1d9b1dd66f7bc15d13b033ba0fca9f492b3726f0af816235bf230ae70e412':raise FamilyError('Unexpected frozen NHL model.')
            line=frozen['market']['line']
            if line%1==0:raise FamilyError('Integer goal threshold needs explicit push mass; do not assume zero.')
            exact=[q for q in ref['selected_quotes'] if q['line']==line and q['price_for'] is not None and q['price_against'] is not None]
            if not exact:
                unmatched.append(dict(forecast=frozen,reason='No same-line paired quotes; other thresholds retained, not interpolated.',candidate_retained=True));continue
            p=finite(frozen['estimated_over_probability'],'frozen over estimate')
            if not 0<=p<=1:raise FamilyError('Invalid frozen probability.')
            reasons=['MODEL_UNCALIBRATED','NHL_MODEL_GOALS_VS_BOOK_SHOOTOUT_SETTLEMENT_UNVERIFIED','STARTING_GOALIES_UNCONFIRMED',
                     'SOURCE_IDENTITY_AND_OPERATOR_INDEPENDENCE_UNVERIFIED','PRICE_CLOCK_IS_PUBLISHER_CLAIM']
            if moment(when)-moment(issued)>timedelta(minutes=60):reasons.append('FROZEN_FORECAST_STALE_REFRESH_REQUIRED')
            if wrapper['source_start_difference_seconds']:reasons.append('SOURCE_START_TIME_DIFFERS_FROM_SCHEDULE_ANCHOR')
            for side,win,price in (('over',p,'price_for'),('under',1-p,'price_against')):
                probability=dict(win=win,push=0.,loss=1-win)
                ev=median(expected_return(probability,q[price]) for q in exact)
                no_vig=median(q['paired_proportional_reference'] if side=='over' else 1-q['paired_proportional_reference'] for q in exact)
                previous=next((x for x in result['pattern_forecasts'] if x['event_id']==frozen['event_id'] and x['market']=={'stat':'total','line':line-1}),None)
                bounds=None;ev_bounds=None
                if previous:
                    previous_p=finite(previous['estimated_over_probability'],'adjacent frozen over estimate')
                    if 0<=p<=previous_p<=1:
                        bounds=[p,previous_p] if side=='over' else [1-previous_p,1-p]
                        ev_bounds=[median(expected_return(dict(win=b,push=0.,loss=1-b),q[price]) for q in exact) for b in bounds]
                    else:reasons.append('ADJACENT_THRESHOLDS_NOT_MONOTONE_NO_SETTLEMENT_BOUND')
                else:reasons.append('ADJACENT_THRESHOLD_MISSING_NO_SETTLEMENT_BOUND')
                rows.append(dict(event_id=packet['event_id'],matchup=frozen['away']+' @ '+frozen['home'],line=line,side=side,
                    estimated_win_probability=win,expected_return_assuming_identical_settlement=ev,
                    settlement_win_probability_bounds=bounds,settlement_expected_return_bounds=ev_bounds,
                    settlement_robust_expected_return=ev_bounds[0] if ev_bounds else None,
                    settlement_bound_assumption='Sensitivity only: market may award zero or one shootout goal beyond frozen model goal count; adjacent survival bounds, no fitted shootout probability. Other settlement differences remain unknown.',
                    market_no_vig_reference=no_vig,conditional_model_minus_market_reference=win-no_vig,
                    exact_paired_operator_groups=len(exact),same_contract_assumption_verified=False,
                    enough_declared_groups=len(exact)>=2,blockers=reasons+([] if len(exact)>=2 else ['ONLY_ONE_PAIRED_OPERATOR_GROUP']),
                    status='CONDITIONAL_RESEARCH_COMPARISON',candidate_retained=True,actionable=False,validated_edge=False,
                    exact_quotes=[dict(book=q['book'],price=q[price],quoted_at=q['quoted_at'],published_rule_evidence=[r for r in rules if r['book']==q['book']],quote_contract_verified=False) for q in exact],forecast_seal=seal))
        rows.sort(key=lambda r:-(r['settlement_robust_expected_return'] if r['settlement_robust_expected_return'] is not None else -float('inf')))
        out=dict(engine='ORACLE_PAIRED_THRESHOLD_B34_V1',id=request['id'],request_hash=digest(request),issued_at=when,
                 implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),forecast_source_sha256=fs['local_sha256'],market_source_sha256=ms['local_sha256'],
                 comparisons=rows,unmatched_forecasts=unmatched,market_reference=ref,published_rule_evidence=rules,rule_application='Book/jurisdiction-specific published evidence; aggregator quote contract remains unverified.',source_event_reconciliation={k:wrapper[k] for k in ('source_starts_at','anchor_starts_at','source_start_difference_seconds','event_link')},
                 release_shortlist=[],outcomes_used=False,fortress='HOLD',vault='NO_PROMOTION')
        out['seal_hash']=digest(out)
        return self.repo.append('predictions','oracle_priced_thresholds',key,out,when,packet['event_id'])
