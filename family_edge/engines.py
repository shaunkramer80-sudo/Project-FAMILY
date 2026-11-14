"""Forecast adapters. New experimental overlays never overwrite the frozen originals."""
from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
from typing import Protocol
import hashlib
import json
import math
import subprocess
from .domain import FamilyError, Forecast, Snapshot, finite

class Predictor(Protocol):
    def predict(self, snapshot: Snapshot) -> Forecast: ...

def normal_win(margin: float, sigma: float) -> float:
    if sigma <= 0: raise FamilyError('Positive score uncertainty required.')
    return 0.5 * (1.0 + math.erf(margin / (sigma * math.sqrt(2))))

class MarketReference:
    """Independent comparator, NOT the original frozen BASELINE engine.

    home_spread=-2.5 means the home side is favored by 2.5 points.
    A spread does not identify a win probability: the normal residual assumption is explicit.
    """
    def __init__(self, sigma: float = 13.5): self.sigma = sigma

    def predict(self, snapshot: Snapshot) -> Forecast:
        if 'home_spread' not in snapshot.values: raise FamilyError('Timestamped home_spread required.')
        margin = -finite(snapshot.values['home_spread'], 'home_spread')
        supplied = snapshot.values.get('market_home_win_probability')
        p = finite(supplied, 'market_home_win_probability') if supplied is not None else normal_win(margin, self.sigma)
        return Forecast('MARKET_REFERENCE_V1', 'home_margin', snapshot.event['id'], snapshot.hash,
                        margin, p, snapshot.values.get('market_total'),
                        {'win_probability_source': 'supplied_no_vig_probability' if supplied is not None else 'assumed_normal_margin',
                         'sigma': self.sigma, 'calibrated': False, 'frozen_original': False},
                        {'adapter': 'family_edge.engines.MarketReference', 'version': 1}).checked()

class EqualChanceReference:
    """Explicit minimal comparator when no market price is available.

    Not bookmaker odds, a calibrated sports model, or a fabricated point spread.
    """
    def predict(self, snapshot: Snapshot) -> Forecast:
        return Forecast('EQUAL_CHANCE_REFERENCE_V1', 'home_margin', snapshot.event['id'],
                        snapshot.hash, 0.0, 0.5, None,
                        {'basis': 'Explicit equal-chance binary reference; zero reference margin.',
                         'market_price_used': False, 'calibrated': False,
                         'research_only': True, 'frozen_original': False},
                        {'adapter': 'family_edge.engines.EqualChanceReference', 'version': 1}).checked()

class ImportedFrozenForecast:
    """Consume a previously sealed, externally generated frozen-engine forecast.

    No silent game-target substitution for original NFL run/pass engines is permitted.
    The imported package must name the exact snapshot hash and original artifact hash.
    """
    def __init__(self, path: str | Path, engine_id: str, artifact_path: str | Path, expected_sha256: str):
        self.path, self.engine_id = Path(path), engine_id
        self.artifact_path, self.expected_sha256 = Path(artifact_path), expected_sha256

    def predict(self, snapshot: Snapshot) -> Forecast:
        original = self.artifact_path.read_bytes()
        if hashlib.sha256(original).hexdigest() != self.expected_sha256:
            raise FamilyError('Frozen artifact changed.')
        rows = json.loads(self.path.read_text())
        rows = rows if isinstance(rows, list) else [rows]
        matches = [r for r in rows if r.get('event_id') == snapshot.event['id'] and r.get('engine') == self.engine_id]
        if len(matches) != 1: raise FamilyError('Exactly one frozen forecast per engine/event required.')
        row = matches[0]
        if row.get('snapshot_hash') != snapshot.hash: raise FamilyError('Frozen forecast used different evidence.')
        forecast = Forecast(**row).checked()
        if forecast.artifact.get('sha256') != self.expected_sha256: raise FamilyError('Wrong frozen artifact identity.')
        return forecast

class FeatureOnlyWorker:
    """Launch an explicitly configured external model with a feature-only JSON request.

    Separate subprocess != OS sandbox. Give workers separate OS/container identities for
    hostile-code isolation; this adapter never claims that Python interfaces enforce it.
    """
    def __init__(self, command: list[str], timeout_seconds: int = 60):
        if not command: raise FamilyError('Explicit model worker command required.')
        self.command, self.timeout = command, timeout_seconds

    def predict(self, snapshot: Snapshot) -> Forecast:
        request = {'schema': 'family.feature_only.v1', 'snapshot': asdict(snapshot), 'snapshot_hash': snapshot.hash}
        proc = subprocess.run(self.command, input=json.dumps(request), text=True, capture_output=True,
                              timeout=self.timeout, check=False, shell=False)
        if proc.returncode: raise FamilyError('Model worker failed: ' + proc.stderr[-2000:])
        row = Forecast(**json.loads(proc.stdout)).checked()
        if row.snapshot_hash != snapshot.hash or row.event_id != snapshot.event['id']:
            raise FamilyError('Model worker returned a different event/snapshot.')
        return row

class OracleOverlay:
    """Research-only bounded case-memory adjustment; frozen ORACLE remains unchanged."""
    def __init__(self, maximum_adjustment: float = 4.0, sigma: float = 13.5):
        self.maximum_adjustment, self.sigma = maximum_adjustment, sigma

    def predict(self, snapshot: Snapshot, baseline: Forecast, signals: list[dict], objections: list[dict]) -> Forecast:
        blocked = {o.get('pattern_id') for o in objections if o.get('severity') == 'BLOCK'}
        eligible = [s for s in signals if s['pattern_id'] not in blocked and s.get('forward_eligible') is True]
        # Highly overlapping discovered rules are not summed as independent advantages.
        eligible.sort(key=lambda s: (-s['forward_games'], s['pattern_id']))
        kept, covered = [], set()
        for signal in eligible:
            ids = set(signal.get('training_ids', []))
            overlap = len(ids & covered) / max(1, len(ids))
            if overlap > .5: continue
            kept.append(signal); covered.update(ids)
            if len(kept) >= 3: break
        weights = [max(1, s['forward_games']) for s in kept]
        delta = sum(w*s['residual_adjustment'] for w,s in zip(weights, kept))/sum(weights) if weights else 0.0
        delta = max(-self.maximum_adjustment, min(self.maximum_adjustment, delta))
        margin = baseline.home_margin + delta
        p = baseline.home_win_probability if not kept else normal_win(margin, self.sigma)
        total = baseline.expected_total
        if total is not None and total < abs(margin): total = abs(margin)
        return Forecast('ORACLE_CASE_MEMORY_SHADOW_V1', baseline.target, baseline.event_id,
                        snapshot.hash, margin, p, total,
                        {'baseline_engine': baseline.engine, 'delta_points': delta,
                         'applied_patterns': [s['pattern_id'] for s in kept],
                         'eligible_signal_count': len(eligible), 'calibrated': False,
                         'research_only': True, 'independent_validation': False,
                         'same_result_when_no_forward_evidence': not kept},
                        {'adapter': 'family_edge.engines.OracleOverlay', 'version': 1}).checked()
