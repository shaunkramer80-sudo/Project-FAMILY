"""B6: EDGE retrospective question engine for unexpected blowouts.

Select analogs entirely from previously published pregame feature snapshots,
then split into failures/nonfailures. Reconstruct AFTER-THE-FACT play-flow
contrasts and generate evidence-collection tasks. Do not claim a discovered
association is causal, independently validated or profitable.
"""
from __future__ import annotations

from statistics import mean, median
from typing import Any

from .analogs import nearest
from .domain import Event, FamilyError, FeatureSpec, Policy, digest, moment, now
from .game_flow import PlayFlow
from .storage import Repository


def _field(row: dict, team: str, group: str, field: str) -> float | None:
    block = row.get('reported_home_possession' if team == 'home' else 'reported_away_possession', {})
    value = block.get(group)
    if group == 'explosive_20_yard_plays':
        denom = block.get('explosive_charted_yards_denominator')
        return float(value)/denom if type(value) in (int,float) and type(denom) in (int,float) and denom else None
    if isinstance(value, dict):
        result = value.get(field)
        return float(result) if type(result) in (int,float) else None
    return None


METRICS = (
    ('favorite_turnover_play_fraction', 'turnovers_per_play', 'rate', 'turnover_variance', 'favorite'),
    ('favorite_sack_fraction_of_dropbacks', 'sacks_per_known_dropback', 'rate', 'pass_protection', 'favorite'),
    ('favorite_qb_hit_proxy_fraction', 'pressure_proxy_qb_hits_per_known_dropback', 'rate', 'pass_protection', 'favorite'),
    ('favorite_explosive_gain_fraction', 'explosive_20_yard_plays', '', 'coverage_explosives', 'favorite'),
    ('favorite_epa_per_chartered_play', 'epa', 'mean', 'early_down_failure', 'favorite'),
    ('opponent_explosive_gain_fraction', 'explosive_20_yard_plays', '', 'coverage_explosives', 'opponent'),
    ('opponent_epa_per_chartered_play', 'epa', 'mean', 'early_down_failure', 'opponent'),
)


def _metrics(case: dict, flow: dict) -> dict[str, float | None]:
    if flow.get('status') != 'DESCRIPTIVE_POSTGAME_FLOW_NOT_CAUSAL':
        return {m[0]: None for m in METRICS}
    favorite = case['diagnosis'].get('predicted_favorite')
    if favorite not in ('home', 'away'):
        return {m[0]: None for m in METRICS}
    result = {}
    for name, group, field, mechanism, side in METRICS:
        team = favorite if side == 'favorite' else 'away' if favorite == 'home' else 'home'
        result[name] = _field(flow, team, group, field)
    return result


def _contrast(focal: dict, failures: list[dict], controls: list[dict]) -> list[dict]:
    results = []
    for name, _, _, mechanism, _ in METRICS:
        value = focal.get(name)
        failed = [r[name] for r in failures if r.get(name) is not None]
        control = [r[name] for r in controls if r.get(name) is not None]
        entry = {'metric': name, 'mechanism': mechanism, 'focal': value,
                 'failure_games_with_charting': len(failed), 'control_games_with_charting': len(control),
                 'failure_median': median(failed) if failed else None,
                 'control_median': median(control) if control else None,
                 'difference_fail_minus_success': median(failed)-median(control) if failed and control else None,
                 'research_status': 'DESCRIPTIVE_CASE_COMPARISON_ONLY',
                 'potential_confounders': ['opponent quality','game script','injuries','score-dependent play selection',
                                           'differences in source coverage and charting conventions']}
        results.append(entry)
    return results


class EdgeTriage:
    def __init__(self, repo: Repository, policy: Policy, specs: list[FeatureSpec]):
        self.repo, self.policy, self.specs = repo, policy, specs
        self.flow = PlayFlow(repo)

    def _flow(self, case: dict, manifest_by_event: dict[str, str] | None = None) -> dict:
        source = (manifest_by_event or {}).get(case['event']['id'])
        try:
            return self.flow.describe(case, source)
        except FamilyError as exc:
            # Ambiguous sources are declared, never silently pooled.
            return {'case_id': case['id'], 'status': 'POSTGAME_SOURCE_SELECTION_BLOCKED',
                    'reason': str(exc), 'fortress': 'HOLD'}

    def build(self, case_id: str, *, limit_each: int = 12,
              pool_as_of: str | None = None, manifest_by_event: dict[str, str] | None = None) -> dict:
        if not 1 <= limit_each <= 100:
            raise FamilyError('Analog comparison requires 1–100 failures and controls per case.')
        case = self.repo.get('cases', case_id)
        if not case: raise FamilyError('Case is not yet revealed.')
        event = Event.load(case['event'])
        self.policy.event_allowed(event, case['mode'])
        # In this mode comparisons are bounded by when the focus case's result
        # was available. Explicit later as-of searches are labeled retrospective.
        use_as_of = pool_as_of or case['known_at']
        if moment(use_as_of) > moment(now()):
            raise FamilyError('Cannot consult future cases.')
        pool = []
        base_identity = digest(case['baseline'].get('artifact', {}))
        for candidate in self.repo.rows('cases', 'case', before=use_as_of):
            e = candidate['event']
            if e['id'] == event.id: continue
            if e['league'] != event.league or e['target'] != event.target: continue
            if candidate['schema_hash'] != case['schema_hash']: continue
            if candidate['baseline_engine'] != case['baseline_engine']: continue
            if digest(candidate['baseline'].get('artifact', {})) != base_identity: continue
            if candidate['mode'] != case['mode']: continue
            # This is not an attempt to open the protected NFL research holdout.
            try:
                self.policy.event_allowed(Event.load(e), candidate['mode'])
            except FamilyError:
                continue
            pool.append(candidate)
        # If one game appears in multiple runs, retain the earliest eligible
        # known result so that it cannot count multiple times as evidence.
        unique = {}
        for candidate in sorted(pool, key=lambda r: (r['known_at'], r['id'])):
            unique.setdefault(candidate['event']['id'], candidate)
        ranked = nearest({'event': case['event'], 'values': case['features']},
                         list(unique.values()), self.specs, self.policy,
                         excluded={event.id}, limit=max(1, len(unique)))
        failures = [r for r in ranked if r['case']['diagnosis']['major_miss']][:limit_each]
        controls = [r for r in ranked if not r['case']['diagnosis']['major_miss']][:limit_each]
        focus_flow = self._flow(case, manifest_by_event)
        focal_stats = _metrics(case, focus_flow)
        failure_flows = [(r, self._flow(r['case'], manifest_by_event)) for r in failures]
        control_flows = [(r, self._flow(r['case'], manifest_by_event)) for r in controls]
        failed_stats = [_metrics(r['case'], f) for r, f in failure_flows]
        control_stats = [_metrics(r['case'], f) for r, f in control_flows]
        differences = _contrast(focal_stats, failed_stats, control_stats)
        questions = []
        for comparison in differences:
            if comparison['focal'] is None:
                continue
            if comparison['failure_games_with_charting'] == 0 or comparison['control_games_with_charting'] == 0:
                questions.append({'mechanism': comparison['mechanism'], 'metric': comparison['metric'],
                                  'question': 'Find charted plays for both failure and success groups before comparing.',
                                  'evidence_status': 'MISSING_COMPARABLE_OBSERVATIONS'})
            else:
                questions.append({'mechanism': comparison['mechanism'], 'metric': comparison['metric'],
                                  'question': 'Watch the focal play sequence AND matched failures/controls. '
                                              'Did this difference preexist as a pregame signal, or arise after the game began?',
                                  'focal': comparison['focal'],
                                  'failure_median': comparison['failure_median'],
                                  'control_median': comparison['control_median'],
                                  'evidence_status': 'POSTGAME_CORRELATION_ONLY'})
        questions.append({'mechanism': 'model_misspecification',
                          'question': 'Identify what the baseline assumed, what was actually knowable, '
                                      'and whether an independent earlier source supports a future feature.',
                          'evidence_status': 'HYPOTHESIS_NOT_VERIFIED'})
        timeline = focus_flow.get('first_source_reported_favorite_trailing_14')
        reference_cases = lambda rows: [{
            'case_id': r['case']['id'], 'event_id': r['case']['event']['id'],
            'similarity': r['similarity'], 'pregame_feature_overlap': r['feature_overlap'],
            'expected_margin': r['case']['diagnosis']['expected_margin'],
            'actual_margin': r['case']['diagnosis']['actual_margin'],
            'case_available_at': r['case']['known_at'],
        } for r in rows]
        record = {
            'focus': case_id, 'created_at': now(), 'as_of': use_as_of,
            'as_of_scope': 'FOCUS_OUTCOME_ERA' if not pool_as_of else 'EXPLICIT_CURRENT_RETROSPECTIVE_SEARCH',
            'purpose': 'WHY_CLOSE_GAME_FORECAST_BECAME_MISMATCH',
            'mode': case['mode'], 'target': event.target,
            'expected_home_margin': case['diagnosis']['expected_margin'],
            'actual_home_margin': case['diagnosis']['actual_margin'],
            'major_miss': case['diagnosis']['major_miss'],
            'predicted_close_actual_blowout': case['diagnosis']['expected_close_but_not_close'],
            'baseline_engine': case['baseline_engine'], 'baseline_artifact_identity': base_identity,
            'case_feature_schema': case['schema_hash'], 'pregame_pool_games': len(unique),
            'pregame_matched_pool': len(ranked),
            'closest_major_misses': reference_cases(failures),
            'closest_nonmiss_controls': reference_cases(controls),
            'focal_postgame_flow': focus_flow,
            'control_postgame_coverage': [
                {'case_id': r['case']['id'], 'status': f.get('status'),
                 'manifest_id': f.get('source_manifest_id')} for r,f in control_flows],
            'failure_postgame_coverage': [
                {'case_id': r['case']['id'], 'status': f.get('status'),
                 'manifest_id': f.get('source_manifest_id')} for r,f in failure_flows],
            'descriptive_contrasts': differences,
            'timecoded_play_or_media_locator': timeline,
            'film_review_questions': questions,
            'source_availability_note': 'Review film or play logs only where licensed and actually available.',
            'source_identity_status': 'LOCAL_CAPTURE_NOT_INDEPENDENTLY_AUTHENTICATED',
            'causal_conclusion': 'NOT_ESTABLISHED',
            'future_feature_status': 'REQUEST_ONLY_REQUIRES_INDEPENDENT_PREGAME_EVIDENCE',
            'bias_warning': 'Retrospective case selection, repeated comparisons and charting differences '
                            'can make coincidental patterns look compelling.',
            'promotion': 'PROHIBITED', 'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
        source_selection = ([focus_flow] + [f for _, f in failure_flows] +
                            [f for _, f in control_flows])
        record_id = 'b6-triage:' + digest({
            'case': case_id, 'as_of': use_as_of,
            'analogs': [r['case']['id'] for r in failures+controls],
            'sources': manifest_by_event or {},
            'flow_fingerprints': [digest({k: flow.get(k) for k in
                                   ('case_id', 'source_manifest_id', 'rows', 'source_ids', 'status')})
                                  for flow in source_selection],
        })
        old = self.repo.get('film', record_id)
        if old is not None:
            return old
        record['id'] = record_id
        self.repo.append('film', 'triage', record_id, record, now(), event.id)
        return record
