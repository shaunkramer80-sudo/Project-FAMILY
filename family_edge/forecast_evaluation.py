"""Predeclared comparison of retained prospective forecasts, never retuning.

Reuses sealed forecasts, existing result compartments and scoring functions.
An evaluation protocol must precede every included forecast deadline and seal.
"""
from __future__ import annotations

import re
from statistics import mean

from .domain import Event, FamilyError, digest, finite, identifier, moment, now
from .statistics import binary_scores, block_interval


def _probability(value):
    p = finite(value, 'home_win_probability')
    if not 0 <= p <= 1:
        raise FamilyError('Forecast probability must be in [0,1].')
    return p


def _summary(rows):
    if not rows:
        return {'binary_games': 0, 'brier': None, 'log_loss': None, 'calibration_bins': []}
    scores = [binary_scores(p, y) for p, y in rows]
    bins = []
    for i in range(5):
        members = [(p, y) for p, y in rows if min(4, int(p * 5)) == i]
        bins.append({'lower': i / 5, 'upper': (i + 1) / 5, 'count': len(members),
                     'mean_probability': mean(p for p, _ in members) if members else None,
                     'observed_win_fraction': mean(y for _, y in members) if members else None})
    ece = sum(b['count'] * abs(b['mean_probability'] - b['observed_win_fraction'])
              for b in bins if b['count']) / len(rows)
    losses = [s['log_loss'] for s in scores]
    return {'binary_games': len(rows), 'brier': mean(s['binary_brier'] for s in scores),
            'log_loss': 'Infinity' if 'Infinity' in losses else mean(losses),
            'calibration_bins': bins, 'expected_calibration_error_5_bins': ece,
            'calibration_scope': 'Descriptive five fixed bins; no calibration fitted.'}


class ForecastEvaluation:
    def __init__(self, repo, policy):
        self.repo, self.policy = repo, policy

    def register(self, manifest):
        evaluation_id = identifier(manifest['id'])
        run_id = identifier(manifest['run_id'])
        plan = self.repo.get('genesis', 'plan:' + run_id)
        if not plan:
            raise FamilyError('Register a replay research plan first.')
        spec = plan['specification']
        if spec['mode'] != 'prospective':
            raise FamilyError('This evaluation requires an honestly prospective plan.')
        baseline, challenger = manifest['baseline_engine'], manifest['challenger_engine']
        if not all(isinstance(x, str) and x.strip() for x in (baseline, challenger)) or baseline == challenger:
            raise FamilyError('Declare distinct baseline and challenger engines.')
        if baseline != spec.get('primary_baseline', 'MARKET_REFERENCE_V1'):
            raise FamilyError('Baseline must match the existing frozen research plan.')
        artifacts = {}
        for name in ('baseline_artifact_hash', 'challenger_artifact_hash'):
            value = manifest.get(name)
            if not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value):
                raise FamilyError('Declare complete lowercase artifact SHA-256 hashes.')
            artifacts[name] = value
        frozen = {'id': evaluation_id, 'run_id': run_id, 'baseline_engine': baseline,
                  'challenger_engine': challenger, **artifacts,
                  'plan_specification_hash': digest(spec),
                  'event_ids': list(spec['event_ids']), 'primary_metric': 'binary_brier',
                  'secondary_metrics': ['log_loss', 'absolute_margin_error', 'fixed_bin_calibration'],
                  'tie_rule': 'Report ties separately; exclude from binary scoring only.',
                  'stopping_rule': 'Full registered cohort; incomplete reports are descriptive only.',
                  'uncertainty': 'Paired date-block resampling; eight blocks minimum.',
                  'policy_hash': digest(self.policy.__dict__)}
        key = 'forecast-evaluation:' + evaluation_id
        existing = self.repo.get('genesis', key)
        if existing:
            if existing['specification'] != frozen:
                raise FamilyError('Evaluation protocol is immutable.')
            return existing
        if not spec['event_ids'] or len(set(spec['event_ids'])) != len(spec['event_ids']):
            raise FamilyError('Plan must have a nonempty unique roster.')
        by_id = {e['id']: e for e in spec['events']}
        if set(by_id) != set(spec['event_ids']) or len(by_id) != len(spec['events']):
            raise FamilyError('Plan event roster does not reconcile.')
        for event_id in frozen['event_ids']:
            event = Event.load(by_id[event_id]); self.policy.event_allowed(event, 'prospective')
            if moment(event.cutoff(self.policy)) <= moment(now()):
                raise FamilyError('Freeze evaluation before all forecast deadlines.')
            if self.repo.get('predictions', 'seal:' + run_id + ':' + event_id):
                raise FamilyError('Cannot predeclare a protocol after inspecting a cohort seal.')
            if self.repo.rows('outcomes', 'outcome', event_id) or self.repo.get('cases', run_id + ':' + event_id):
                raise FamilyError('Outcome-exposed cohort cannot be declared prospective.')
        record = {'specification': frozen, 'registered_at': now(), 'fortress': 'HOLD', 'vault': 'NO_PROMOTION'}
        return self.repo.append('genesis', 'forecast_evaluation', key, record, record['registered_at'])

    def report(self, evaluation_id):
        record = self.repo.get('genesis', 'forecast-evaluation:' + identifier(evaluation_id))
        if not record:
            raise FamilyError('Unknown evaluation protocol.')
        spec = record['specification']; run_id = spec['run_id']
        plan = self.repo.get('genesis', 'plan:' + run_id)
        if not plan or digest(plan['specification']) != spec['plan_specification_hash']:
            raise FamilyError('Research plan changed after evaluation freeze.')
        if digest(self.policy.__dict__) != spec['policy_hash']:
            raise FamilyError('Policy changed after evaluation freeze.')
        events = {e['id']: e for e in plan['specification']['events']}
        binary = {'baseline': [], 'challenger': []}
        margins = {'baseline': [], 'challenger': []}
        paired_brier, paired_margin, unresolved, scored, ties = [], [], [], [], []
        for event_id in spec['event_ids']:
            try:
                event = Event.load(events[event_id]); self.policy.event_allowed(event, 'prospective')
                seal = self.repo.get('predictions', 'seal:' + run_id + ':' + event_id)
                case = self.repo.get('cases', run_id + ':' + event_id)
                if not seal or not case:
                    raise FamilyError('Awaiting retained forecast or final result; investigation remains open.')
                payload = dict(seal); seal_hash = payload.pop('seal_hash', None)
                if digest(payload) != seal_hash:
                    raise FamilyError('Forecast seal hash does not match.')
                if seal['run_id'] != run_id or seal['event_id'] != event_id or seal['mode'] != 'prospective':
                    raise FamilyError('Forecast run, event or mode differs from protocol.')
                if not moment(record['registered_at']) <= moment(seal['actual_issued_at']) <= moment(event.cutoff(self.policy)):
                    raise FamilyError('Actual issuance did not follow protocol and precede cutoff.')
                if case['snapshot_hash'] != seal['snapshot_hash'] or case['event'] != events[event_id]:
                    raise FamilyError('Case identity differs from sealed forecast.')
                if case['run_id'] != run_id or case['mode'] != 'prospective':
                    raise FamilyError('Case run or mode differs from protocol.')
                outcome = case['outcome']
                if outcome['event_id'] != event_id or outcome['status'] != 'FINAL':
                    raise FamilyError('Final outcome identity is invalid.')
                if not moment(event.starts_at) < moment(outcome['available_at']) <= moment(now()):
                    raise FamilyError('Final outcome chronology is invalid.')
                # Match a retained outcome; never trust precomputed case metrics.
                outcome_rows = self.repo.rows('outcomes', 'outcome', event_id)
                if outcome not in outcome_rows:
                    raise FamilyError('Case result lacks a matching retained outcome record.')
                versions = {(r['home_score'], r['away_score']) for r in outcome_rows
                            if moment(r['available_at']) <= moment(now())}
                if len(versions) != 1:
                    raise FamilyError('Conflicting final results require investigation.')
                forecasts = {}
                for role in ('baseline', 'challenger'):
                    matches = [f for f in seal['forecasts'] if f['engine'] == spec[role + '_engine']]
                    if len(matches) != 1 or digest(matches[0]['artifact']) != spec[role + '_artifact_hash']:
                        raise FamilyError('Frozen engine artifact missing, duplicated or changed.')
                    if (matches[0]['event_id'] != event_id or matches[0]['snapshot_hash'] != seal['snapshot_hash']
                            or matches[0]['target'] != 'home_margin'):
                        raise FamilyError('Forecast target, event or evidence snapshot differs.')
                    forecasts[role] = matches[0]
                scores = [finite(outcome[k], k) for k in ('home_score', 'away_score')]
                if any(x < 0 or x != int(x) for x in scores):
                    raise FamilyError('Final scores must be nonnegative integers.')
                actual = scores[0] - scores[1]
                probs = {r: _probability(f['home_win_probability']) for r, f in forecasts.items()}
                errors = {r: abs(actual - finite(f['home_margin'], 'home_margin')) for r, f in forecasts.items()}
                day = moment(event.starts_at).date().isoformat()
                for role in forecasts:
                    margins[role].append(errors[role])
                    if actual != 0:
                        binary[role].append((probs[role], int(actual > 0)))
                paired_margin.append((day, errors['challenger'] - errors['baseline']))
                if actual == 0:
                    ties.append(event_id)
                else:
                    y = int(actual > 0)
                    paired_brier.append((day, (probs['challenger'] - y)**2 - (probs['baseline'] - y)**2))
                scored.append(event_id)
            except (FamilyError, ValueError, KeyError, TypeError) as exc:
                unresolved.append({'event_id': event_id, 'reason': str(exc), 'retained': True})
        complete = len(scored) == len(spec['event_ids'])
        summaries = {role: dict(_summary(binary[role]),
                      mean_absolute_margin_error=mean(margins[role]) if margins[role] else None)
                     for role in binary}
        interval = block_interval(paired_brier)
        return {'evaluation_id': evaluation_id, 'registered_games': len(spec['event_ids']),
                'scored_games': len(scored), 'scored_event_ids': scored, 'tie_event_ids': ties,
                'unresolved_events': unresolved, 'complete_cohort': complete,
                'status': 'COMPLETE_DESCRIPTIVE_COMPARISON' if complete else 'INCOMPLETE_INVESTIGATION_OPEN',
                'scores': summaries, 'paired_brier_challenger_minus_baseline': interval,
                'paired_margin_error_challenger_minus_baseline': block_interval(paired_margin),
                'interpretation': 'Negative paired differences favor challenger; uncertainty and cohort scope still apply.',
                'promotion': 'NONE_AUTOMATIC', 'predictive_improvement_certified': False,
                'limitations': ['No source authenticity certification', 'No automatic model tuning',
                    'Date-block intervals assume adequate block independence; teams can repeat across dates.',
                    'Incomplete-cohort comparisons can be selection-biased.',
                    'No profitability claim; market prices and wager payoffs are not evaluated.'],
                'created_at': now(), 'fortress': 'HOLD', 'vault': 'NO_PROMOTION'}
