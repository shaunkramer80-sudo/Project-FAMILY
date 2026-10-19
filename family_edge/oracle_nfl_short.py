"""Separate prospective NFL prop research for 2-5 measured prior games.

Fixed symmetric unit priors; no trained-model coefficients, outcome-store reads,
historical replay, market-price fitting, parlay probabilities or release authority.
Intervals are conditional on exchangeability and source claims, not calibration.
"""
from datetime import timedelta
from pathlib import Path
import hashlib
import json
import math
import re

from .domain import FamilyError, canonical, digest, finite, identifier, moment, now
from .oracle_football import canonical_market
from .oracle_pregame import ENVELOPE, PLAYER_ROW
from .pick_research import PickResearch

ENGINE = 'ORACLE_NFL_SHORT_HISTORY_V1'
PROTOCOL = {
    'engine': ENGINE, 'minimum_measured': 2, 'maximum_measured': 5,
    'source_freshness_minutes': 60, 'minimum_cutoff_minutes': 60,
    'primary_prior_per_outcome': 1, 'sensitivity_priors_per_outcome': [1, 2, 3],
    'credible_mass': .90, 'statistical_assumption': 'EXCHANGEABLE_PRIOR_GAMES',
    'forecast_scope': 'CONDITIONAL_ON_PARTICIPATION_AND_COMPARABLE_ROLE',
    'no_coefficient_transfer': True, 'calibrated': False,
}
DEPENDENCIES = ('oracle_nfl_short.py', 'oracle_football.py', 'oracle_pregame.py',
                'domain.py', 'pick_research.py', 'storage.py')


def implementation_pin():
    root = Path(__file__).resolve().parent
    return digest({name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                   for name in DEPENDENCIES})


def beta_quantile(q, a, b):
    """Integer-parameter beta CDF via binomial tail, inverted by bisection."""
    if not 0 < q < 1 or type(a) is not int or type(b) is not int or min(a, b) < 1:
        raise FamilyError('Positive integer beta shapes and interior quantile required.')
    lo, hi = 0., 1.
    n = a + b - 1
    for _ in range(64):
        x = (lo + hi) / 2
        cdf = sum(math.comb(n, j) * x**j * (1-x)**(n-j) for j in range(a, n+1))
        if cdf < q:
            lo = x
        else:
            hi = x
    return (lo + hi) / 2


def estimate(values, line, side):
    if side not in ('over', 'under') or not 2 <= len(values) <= 5:
        raise FamilyError('Short-history model requires 2-5 measured observations and over/under.')
    line = finite(line, 'line')
    if line < 0 or line * 2 != int(line * 2):
        raise FamilyError('Nonnegative integer or half-integer prop line required.')
    for x in values:
        finite(x, 'measured statistic')
        if x != int(x):
            raise FamilyError('NFL measured yardage/count statistics must be integers.')
    counts = {'over': sum(x > line for x in values), 'under': sum(x < line for x in values)}
    if line == int(line):
        counts['push'] = sum(x == line for x in values)
    k, n = len(counts), len(values)
    scenarios = []
    for prior in PROTOCOL['sensitivity_priors_per_outcome']:
        total = n + k * prior
        a = counts[side] + prior
        scenarios.append({'prior_per_outcome': prior,
                          'conditional_win_estimate': a / total,
                          'parameter_credible_interval_90': [beta_quantile(.05, a, total-a),
                                                            beta_quantile(.95, a, total-a)]})
    probs = {key: (count + 1) / (n + k) for key, count in counts.items()}
    return {
        'measured_games': n, 'counts': counts,
        'distribution': 'BETA_BINOMIAL' if k == 2 else 'DIRICHLET_CATEGORICAL',
        'prior_per_outcome': 1, 'conditional_win_estimate': probs[side],
        'conditional_loss_estimate': probs['under' if side == 'over' else 'over'],
        'conditional_push_estimate': probs.get('push', 0.),
        'parameter_credible_interval_90': scenarios[0]['parameter_credible_interval_90'],
        'prior_sensitivity': scenarios,
        'observed_stat_mean': sum(values) / n,
        'observed_stat_range': [min(values), max(values)],
        'stat_point_forecast': None,
        'uncertainty': 'Parameter interval assumes exchangeable observations. It does not cover '
                       'injury, opponent, role, selection bias or source/model error.',
    }


def seal(body):
    return {**body, 'seal_hash': digest(body)}


def check_seal(row):
    body = dict(row)
    expected = body.pop('seal_hash', None)
    if expected is None or digest(body) != expected:
        raise FamilyError('Short-history retained record seal changed.')


class ShortHistoryNFL:
    engine = ENGINE
    protocol = PROTOCOL

    def __init__(self, repo, policy):
        self.repo, self.policy = repo, policy

    def _pin(self):
        return implementation_pin()

    def _completion(self, row, source, issued):
        if not isinstance(row['ended_at'], str):
            raise FamilyError('Explicit completed-game timestamp required; never invent a clock time from a date.')
        ended = moment(row['ended_at'])
        return ended, ended

    def _disclosure(self, envelope, source):
        return {}

    def _source(self, source_id, issued, lane, seen=None):
        seen = set() if seen is None else seen
        if source_id in seen or len(seen) >= 8:
            raise FamilyError('Source ancestry cycle or depth limit.')
        seen.add(source_id)
        row = (self.repo.get('public', 'source:' + identifier(source_id)) or
               self.repo.get('genesis', 'source:' + source_id))
        if not row:
            raise FamilyError('Captured source missing.')
        if row.get('protected') is not False:
            raise FamilyError('Explicit unprotected source scope required; holdouts remain sealed.')
        expected_kind = 'SYNTHETIC' if lane == 'SYNTHETIC_TEST' else 'PUBLIC_PROSPECTIVE'
        if row.get('evidence_kind') != expected_kind or row.get('data_use') != 'prospective_public_features':
            raise FamilyError('Explicit source evidence lane/data-use mismatch.')
        if lane == 'PUBLIC_PROSPECTIVE' and not re.match(r'^https?://[^/\s]+', row.get('url', '')):
            raise FamilyError('Public source URL is required, not publisher authentication.')
        if any(not isinstance(row.get(k), str) for k in ('public_available_at', 'captured_at')):
            raise FamilyError('Explicit source availability and capture timestamps required.')
        available, captured = moment(row['public_available_at']), moment(row['captured_at'])
        if not available <= captured <= moment(issued):
            raise FamilyError('Source publication/capture chronology invalid.')
        if moment(issued) - captured > timedelta(minutes=60):
            raise FamilyError('Source or ancestor capture is stale; no refreshed-clock laundering.')
        sha = row['local_sha256']
        if not isinstance(sha, str) or not re.fullmatch(r'[0-9a-f]{64}', sha):
            raise FamilyError('Invalid source content address.')
        path = self.repo.root / 'raw' / sha
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
            raise FamilyError('Source original missing, redirected or too large.')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise FamilyError('Source original hash changed.')
        bound = [{'id': source_id, 'record_hash': digest(row), 'raw_sha256': sha}]
        if row.get('parent_source_id'):
            parent_raw, parent, ancestry = self._source(row['parent_source_id'], issued, lane, seen)
            if row.get('parent_source_sha256') != parent['local_sha256']:
                raise FamilyError('Derived source parent hash mismatch.')
            if moment(parent['captured_at']) > captured:
                raise FamilyError('Parent capture follows derived source.')
            bound.extend(ancestry)
        return raw, row, bound

    def _inputs(self, request, issued):
        c = PickResearch(self.repo)._candidate(request['candidate_id'])
        if c['league'] != 'NFL':
            raise FamilyError('Separate short-history lane supports NFL player props only.')
        target = canonical_market(c)
        cutoff_minutes = self.policy.cutoff_minutes
        if type(cutoff_minutes) is not int or cutoff_minutes < 0:
            raise FamilyError('Invalid policy cutoff.')
        cutoff = moment(c['starts_at']) - timedelta(minutes=max(60, cutoff_minutes))
        if not moment(c['created_at']) <= moment(issued) < cutoff:
            raise FamilyError('Candidate creation or prospective cutoff invalid; never backdate.')
        if self.policy.production_release or self.policy.vault_promotion:
            raise FamilyError('Short-history research grants no release or promotion authority.')
        raw, source, bound = self._source(request['history_source_id'], issued, request['lane'])
        if moment(issued) - moment(source['captured_at']) > timedelta(minutes=60):
            raise FamilyError('Source capture is stale; retain original and capture a new source.')
        # Normalized histories must expose coverage rather than silently select hot games.
        if source.get('coverage') != 'ALL_SAME_TEAM_SEASON_TO_DATE':
            raise FamilyError('Explicit season-to-date coverage attestation required.')
        e = json.loads(raw)
        if set(e) != ENVELOPE or e['schema'] != 'family.oracle.prior-observations.v1':
            raise FamilyError('Existing strict prior-observations envelope required.')
        if (e['league'] != 'NFL' or type(e['season']) is not int or
                e['season'] != moment(c['starts_at']).year - (moment(c['starts_at']).month < 7) or
                e['target_stage'] != 'regular-season' or e['history_stage'] != 'regular-season'):
            raise FamilyError('NFL target-season regular-season scope required.')
        if (e['participant'] != c['market_identity']['participant'] or e['stat'] != target['stat'] or
                not isinstance(e['team_id'], str) or not e['team_id']):
            raise FamilyError('Player/stat/current-team identity mismatch.')
        if not isinstance(e['context'], dict) or set(e['context']) - {'opponent_allowance_ratio'}:
            raise FamilyError('Unknown context fields; probability overrides are not accepted.')
        for v in e['context'].values():
            if finite(v, 'context') < 0:
                raise FamilyError('Context ratio cannot be negative.')
        if not isinstance(e['rows'], list) or not 1 <= len(e['rows']) <= 18:
            raise FamilyError('Bounded, nonempty complete season-to-date rows required.')
        seen, weeks, values, selected = set(), set(), [], []
        unknown = dnp = 0
        for r in e['rows']:
            if not isinstance(r, dict) or set(r) != PLAYER_ROW:
                raise FamilyError('Existing exact player-row schema required.')
            identifier(r['game_id'])
            if r['game_id'] == c['event_id'] or r['game_id'] in seen:
                raise FamilyError('Target or duplicate game cannot enter prior history.')
            seen.add(r['game_id'])
            if (r['season'] != e['season'] or type(r['season']) is not int or
                    r['stage'] != 'regular-season' or r['participant'] != e['participant'] or
                    r['team_id'] != e['team_id']):
                raise FamilyError('Cross-season, stage, player or team transfer prohibited.')
            ended, _ = self._completion(r, source, issued)
            if (ended.month not in (9, 10, 11, 12, 1) or
                    ended.year - (ended.month < 7) != e['season']):
                raise FamilyError('Prior game timestamp does not belong to declared NFL regular season.')
            if not ended < moment(issued) or ended > moment(source['public_available_at']):
                raise FamilyError('Current, unfinished or future history is ineligible.')
            if type(r['week']) is not int or not 1 <= r['week'] <= 18 or r['week'] in weeks:
                raise FamilyError('Unique regular-season weeks required.')
            weeks.add(r['week'])
            if r['status'] not in ('MEASURED', 'UNKNOWN', 'DNP'):
                raise FamilyError('Explicit measured/unknown/DNP status required.')
            for name in ('opportunity', 'opportunity_share', 'minutes'):
                if r[name] is not None:
                    v = finite(r[name], name)
                    if v < 0 or (name == 'opportunity_share' and v > 1):
                        raise FamilyError('Invalid context observation.')
            if r['status'] != 'MEASURED':
                if r['value'] is not None:
                    raise FamilyError('Unknown/DNP value must remain null, never a zero result.')
                unknown += r['status'] == 'UNKNOWN'
                dnp += r['status'] == 'DNP'
                continue
            v = finite(r['value'], 'measured statistic')
            if v != int(v) or (not e['stat'].endswith('yards') and v < 0):
                raise FamilyError('Invalid NFL integer stat; negative counts are impossible.')
            values.append(v)
            selected.append(r['game_id'])
        if unknown:
            raise FamilyError('Unknown prior performance remains missing; selective-history forecast withheld.')
        if not 2 <= len(values) <= 5:
            raise FamilyError('Short-history route needs 2-5 measured games; never truncate 6+ history.')
        ordered = sorted(e['rows'], key=lambda r: self._completion(r, source, issued)[1])
        if [r['week'] for r in ordered] != sorted(weeks):
            raise FamilyError('Week and event chronology disagree.')
        return c, source, bound, e, values, selected, dnp

    def forecast(self, request):
        if set(request) != {'id', 'candidate_id', 'history_source_id', 'lane'}:
            raise FamilyError('Exact id/candidate_id/history_source_id/lane request required.')
        for k in ('id', 'candidate_id', 'history_source_id'):
            identifier(request[k])
        if len(request['id']) > 100 or request['lane'] not in ('SYNTHETIC_TEST', 'PUBLIC_PROSPECTIVE'):
            raise FamilyError('Bounded request ID and explicit evidence lane required.')
        key, attempt_key = 'nfl-short:' + request['id'], 'nfl-short-attempt:' + request['id']
        pin, reqhash = self._pin(), digest(request)
        old = self.repo.get('predictions', key)
        attempt = self.repo.get('genesis', attempt_key)
        if attempt:
            check_seal(attempt)
            if attempt['request_hash'] != reqhash or attempt['implementation_pin'] != pin:
                raise FamilyError('Immutable request collision or implementation drift; use a new ID.')
            if not old:
                raise FamilyError('Incomplete retained attempt; investigate and use a new ID.')
            check_seal(old)
            controls = {'engine': self.engine, 'id': request['id'], 'lane': request['lane'],
                        'request_hash': reqhash, 'attempt_seal': attempt['seal_hash'],
                        'implementation_pin': pin, 'protocol': self.protocol,
                        'issued_at': attempt['issued_at'], 'release': False, 'fortress': 'HOLD',
                        'vault': 'NO_PROMOTION', 'calibrated_probability': None,
                        'independent_approval': 'NOT_ESTABLISHED', 'joint_probability': None,
                        'model_edge': None, 'grade': None, 'automatic_wagering': False,
                        'source_authentication': 'NOT_ESTABLISHED', 'candidate_retained': True}
            if (any(type(old.get(k)) is not type(v) or old.get(k) != v for k, v in controls.items()) or
                    old.get('status') not in ('EXPERIMENTAL_ESTIMATE_SEALED', 'INPUT_REJECTED')):
                raise FamilyError('Result identity or independent controls changed.')
            if old['status'] == 'EXPERIMENTAL_ESTIMATE_SEALED':
                c, s, bound, envelope, values, selected, dnp = self._inputs(request, old['issued_at'])
                derived = dict(candidate_hash=digest(c), candidate_id=c['id'], event_id=c['event_id'],
                               market_identity=c['market_identity'], source_bindings=bound,
                               measured_game_ids=selected, reported_dnp=dnp,
                               coverage='OPERATOR_ATTESTED_NOT_INDEPENDENTLY_VERIFIED',
                               ignored_context_fields=list(envelope['context']),
                               current_availability='NOT_ESTABLISHED', model_validation='NOT_ESTABLISHED',
                               estimate=estimate(values, c['market_identity']['line'], c['market_identity']['side']),
                               **self._disclosure(envelope, s))
                if (set(old) != set(controls) | set(derived) | {'status', 'seal_hash'} or
                        any(old.get(k) != v for k, v in derived.items())):
                    raise FamilyError('Retained inputs, estimates or source ancestry changed.')
            elif set(old) != set(controls) | {'status', 'reason', 'seal_hash'}:
                raise FamilyError('Rejected result contains unexpected output claims.')
            return old
        if old:
            raise FamilyError('Orphan result without original attempt.')
        issued = now()
        attempt = seal({'engine': self.engine, 'request': request, 'request_hash': reqhash,
                        'implementation_pin': pin, 'protocol_hash': digest(self.protocol), 'issued_at': issued})
        self.repo.append('genesis', 'nfl_short_attempt', attempt_key, attempt, issued)
        result = {'engine': self.engine, 'id': request['id'], 'issued_at': issued, 'lane': request['lane'],
                  'request_hash': reqhash, 'attempt_seal': attempt['seal_hash'], 'implementation_pin': pin,
                  'protocol': json.loads(json.dumps(self.protocol)), 'status': 'INPUT_REJECTED', 'candidate_retained': True,
                  'release': False, 'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
                  'independent_approval': 'NOT_ESTABLISHED', 'calibrated_probability': None,
                  'joint_probability': None, 'grade': None, 'automatic_wagering': False,
                  'source_authentication': 'NOT_ESTABLISHED', 'model_edge': None}
        try:
            c, source, bound, envelope, values, selected, dnp = self._inputs(request, issued)
            result.update(status='EXPERIMENTAL_ESTIMATE_SEALED', candidate_hash=digest(c),
                          candidate_id=c['id'], event_id=c['event_id'], market_identity=c['market_identity'],
                          source_bindings=bound, measured_game_ids=selected, reported_dnp=dnp,
                          coverage='OPERATOR_ATTESTED_NOT_INDEPENDENTLY_VERIFIED',
                          ignored_context_fields=list(envelope['context']),
                          current_availability='NOT_ESTABLISHED', model_validation='NOT_ESTABLISHED',
                          estimate=estimate(values, c['market_identity']['line'], c['market_identity']['side']),
                          **self._disclosure(envelope, source))
        except (FamilyError, ValueError, TypeError, KeyError, OSError) as exc:
            result['reason'] = str(exc)
        result = seal(result)
        return self.repo.append('predictions', 'nfl_short_forecast', key, result, issued)
