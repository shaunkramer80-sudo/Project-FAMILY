"""B6: evidence-linked postgame play-flow reconstruction.

Answers 'when and how did the game diverge from the expected close contest?'
without asserting that an observed association caused the result. Scores and
stats are never reconstructed when source coverage does not supply them.
"""
from __future__ import annotations

from collections import defaultdict
from statistics import mean
from typing import Any

from .domain import FamilyError, finite, now
from .storage import Repository


def _measured(value: Any) -> bool:
    return type(value) in (int, float)


def _rate(rows: list[dict], field: str, subset=None) -> dict:
    pool = [p for p in rows if subset is None or subset(p)]
    known = [p for p in pool if type(p.get(field)) is bool]
    return {'observed_yes': sum(p[field] for p in known), 'known': len(known),
            'eligible_rows': len(pool),
            'rate': sum(p[field] for p in known) / len(known) if known else None,
            'missing': len(pool) - len(known)}


def _metric(rows: list[dict], field: str) -> dict:
    known = [p[field] for p in rows if _measured(p.get(field))]
    return {'observed': len(known), 'missing': len(rows) - len(known),
            'sum': sum(known) if known else None,
            'mean': mean(known) if known else None,
            'population': 'ONLY_ROWS_WITH_REPORTED_VALUES'}


def _team_stats(plays: list[dict]) -> dict:
    # Preserve unknown denominators; absent pressure/turnover charting is not zero.
    dropbacks = [p for p in plays if p.get('dropback') is True]
    rushes = [p for p in plays if p.get('play_type') in ('run', 'rush')]
    explosive = [p for p in plays if _measured(p.get('yards_gained'))]
    return {'plays_with_possession': len(plays), 'dropback_plays_charted': len(dropbacks),
            'rushes_labeled': len(rushes),
            'yards_gained': _metric(plays, 'yards_gained'),
            'epa': _metric(plays, 'epa'),
            'sacks_per_known_dropback': _rate(dropbacks, 'sack'),
            'pressure_proxy_qb_hits_per_known_dropback': _rate(dropbacks, 'qb_hit'),
            'turnovers_per_play': _rate(plays, 'turnover'),
            'first_down_rate_where_charted': _rate(plays, 'first_down'),
            'success_rate_where_charted': _rate(plays, 'success'),
            'touchdown_flag_rate_where_charted': _rate(plays, 'touchdown'),
            'explosive_20_yard_plays': sum(p['yards_gained'] >= 20 for p in explosive),
            'explosive_charted_yards_denominator': len(explosive),
            'plays_in_opponent_20': sum(_measured(p.get('yardline_100')) and
                                        p['yardline_100'] <= 20 for p in plays),
            'charted_field_position_plays': sum(_measured(p.get('yardline_100')) for p in plays),
            'postgame_only': True}


def _order(plays: list[dict]) -> list[dict]:
    # Provider play_id is numeric in nflverse. For other inputs retain import order
    # rather than fabricate game-clock fidelity.
    if plays and all(str(p.get('play_id') or '').replace('.', '', 1).isdigit() for p in plays):
        return sorted(plays, key=lambda p: float(p['play_id']))
    return list(plays)


class PlayFlow:
    def __init__(self, repo: Repository):
        self.repo = repo

    def read(self, event_id: str, manifest_id: str | None = None) -> tuple[list[dict], str | None]:
        rows = self.repo.rows('outcomes', 'play', event_id)
        if not rows:
            return [], None
        if manifest_id:
            selected = [p for p in rows if p.get('manifest_id') == manifest_id]
            if not selected:
                raise FamilyError('No play data from requested manifest for this event.')
            return _order(selected), manifest_id
        distinct = {p.get('manifest_id', 'legacy-normalized') for p in rows}
        if len(distinct) > 1:
            raise FamilyError('Multiple play sources exist: specify a single --manifest-id; do not combine charting conventions.')
        return _order(rows), next(iter(distinct))

    def describe(self, case: dict, manifest_id: str | None = None) -> dict:
        event = case['event']
        plays, selected_manifest = self.read(event['id'], manifest_id)
        if not plays:
            return {'case_id': case['id'], 'status': 'NO_POSTGAME_PLAY_LOG',
                    'missing_requirement': 'import authorized source-linked plays',
                    'film_conclusion': 'NONE', 'fortress': 'HOLD'}
        for p in plays:
            if p.get('event_id') != event['id']:
                raise FamilyError('Play source crossed event boundary.')
        homes, aways = [], []
        periods: dict[str, list[dict]] = defaultdict(list)
        known_scores = []
        for position, play in enumerate(plays):
            offense = play.get('offense')
            if offense == event['home']:
                homes.append(play)
            elif offense == event['away']:
                aways.append(play)
            elif offense is not None:
                raise FamilyError('Offense from another team found in play source.')
            period = play.get('period')
            periods[str(period) if isinstance(period, int) else 'UNKNOWN'].append(play)
            home = play.get('home_score_after')
            away = play.get('away_score_after')
            if _measured(home) and _measured(away):
                known_scores.append({'source_row': position, 'play_id': play.get('play_id'),
                                     'period': period, 'clock': play.get('clock'),
                                     'source_locator': play.get('source_locator') or play.get('locator'),
                                     'home_score': home, 'away_score': away,
                                     'home_margin': home-away,
                                     'source_claimed_score_timing': play.get('score_timing', 'UNKNOWN')})
        expected = finite(case['baseline']['home_margin'], 'expected baseline margin')
        reported_by_period = {}
        for period, bucket in periods.items():
            last = next((p for p in reversed(bucket) if _measured(p.get('home_score_after'))
                         and _measured(p.get('away_score_after'))), None)
            reported_by_period[period] = {
                'source_rows': len(bucket),
                'last_reported_home_score': last['home_score_after'] if last else None,
                'last_reported_away_score': last['away_score_after'] if last else None,
                'home_reported_offense': _team_stats([p for p in bucket if p.get('offense') == event['home']]),
                'away_reported_offense': _team_stats([p for p in bucket if p.get('offense') == event['away']]),
            }
        direction = 1 if expected > 0 else -1 if expected < 0 else 0
        source_score_traces = []
        for record in known_scores:
            # This compares an in-game scoreboard to an *endgame* point forecast,
            # and must not be misrepresented as a live win probability.
            same_side_behind = direction != 0 and direction * record['home_margin'] <= -14
            source_score_traces.append(dict(record, predicted_favorite_trailing_14_plus=same_side_behind))
        earliest = next((r for r in source_score_traces
                         if r['predicted_favorite_trailing_14_plus']), None)
        all_sources = sorted({p.get('source_id', 'unrecorded') for p in plays})
        return {
            'case_id': case['id'], 'event_id': event['id'], 'source_manifest_id': selected_manifest,
            'status': 'DESCRIPTIVE_POSTGAME_FLOW_NOT_CAUSAL', 'built_at': now(),
            'rows': len(plays), 'source_ids': all_sources,
            'expected_home_margin_full_game': expected,
            'actual_home_margin_full_game': case['diagnosis']['actual_margin'],
            'baseline_miss_points': case['diagnosis']['margin_residual'],
            'reported_home_possession': _team_stats(homes),
            'reported_away_possession': _team_stats(aways),
            'quarters': reported_by_period,
            'score_snapshots_available': len(known_scores),
            'score_trace': source_score_traces,
            'first_source_reported_favorite_trailing_14': earliest,
            'source_scope_limitations': [
                'Unknown play or charting fields remain missing, never assumed false.',
                'Game score trace reflects source-reported scoring semantics; not a play-synchronized forecast.',
                'EPA, turnovers, drive stats and personnel fields can be source-dependent or incomplete.',
                'Timecoded video must be linked separately; this file never claims to have watched film.',
                'These descriptive results cannot prove causality or establish predictive advantage.',
            ],
            'pregame_feature_backfill': 'PROHIBITED', 'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
