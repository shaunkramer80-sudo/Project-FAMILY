"""Data contracts. Event time, public knowledge time, and processing time are distinct."""
from __future__ import annotations
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any
import hashlib
import json
import math
import re

class FamilyError(ValueError):
    pass

def now() -> str:
    return datetime.now(timezone.utc).isoformat()

def moment(value: str) -> datetime:
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise FamilyError('A timezone is required; naive dates are not eligible timestamps.')
    return result.astimezone(timezone.utc)

def stamp(value: str) -> str:
    return moment(value).isoformat()

def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')

def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()

def finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise FamilyError(f'{name} must be a finite number.')
    return float(value)

def identifier(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}', value):
        raise FamilyError('Invalid record identifier.')
    return value

@dataclass(frozen=True)
class Policy:
    cutoff_minutes: int = 60
    minimum_overlap: float = 0.70
    minimum_support: int = 12
    minimum_controls: int = 12
    analog_limit: int = 40
    maximum_patterns: int = 200
    miss_points: float = 14.0
    maximum_shadow_adjustment: float = 4.0
    pattern_shrinkage: float = 30.0
    maximum_source_bytes: int = 100_000_000
    allow_retro_captured_public_evidence: bool = True
    production_release: bool = False
    vault_promotion: bool = False
    # The already-inspected NFL 2024 season may be read only in exploratory mode.
    inspected_nfl_seasons: tuple[int, ...] = (2024,)

    def event_allowed(self, event: 'Event', purpose: str) -> None:
        if event.league.upper() == 'NFL' and event.season >= 2025:
            raise FamilyError('2025+ NFL historical research holdout remains sealed.')
        if purpose == 'untouched' and event.league.upper() == 'NFL' and event.season in self.inspected_nfl_seasons:
            raise FamilyError('Repeatedly inspected NFL season is exploratory, never untouched.')
        if self.production_release or self.vault_promotion:
            raise FamilyError('This build has no release or VAULT-promotion authority.')

@dataclass(frozen=True)
class Event:
    id: str
    league: str
    season: int
    starts_at: str
    home: str
    away: str
    schedule_source_id: str
    schedule_known_at: str
    target: str = 'home_margin'
    tags: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, value: dict) -> 'Event':
        obj = cls(**value)
        identifier(obj.id)
        if obj.target != 'home_margin':
            raise FamilyError('Game-margin replay cannot silently substitute a play-level target.')
        if not obj.home or not obj.away or obj.home == obj.away:
            raise FamilyError('Two distinct teams are required.')
        moment(obj.starts_at); moment(obj.schedule_known_at)
        if isinstance(obj.season, bool) or not isinstance(obj.season, int):
            raise FamilyError('Season must be an integer.')
        return obj

    def cutoff(self, policy: Policy) -> str:
        return (moment(self.starts_at) - timedelta(minutes=policy.cutoff_minutes)).isoformat()

@dataclass(frozen=True)
class FeatureSpec:
    name: str
    kind: str = 'numeric'
    scale: float = 1.0
    weight: float = 1.0
    minimum: float | None = None
    maximum: float | None = None
    required: bool = False
    similarity: bool = True
    discover: bool = True
    description: str = ''

    def accept(self, value: Any) -> Any:
        if self.kind == 'numeric':
            x = finite(value, self.name)
            if self.minimum is not None and x < self.minimum:
                raise FamilyError(f'{self.name}: below declared range.')
            if self.maximum is not None and x > self.maximum:
                raise FamilyError(f'{self.name}: above declared range.')
            return x
        if self.kind == 'boolean':
            if type(value) is not bool:
                raise FamilyError(f'{self.name}: literal boolean required.')
            return value
        if self.kind == 'category' and isinstance(value, str) and value.strip():
            return value.strip()
        raise FamilyError(f'{self.name}: invalid declared feature type.')

@dataclass(frozen=True)
class Snapshot:
    event: dict
    cutoff: str
    values: dict[str, Any]
    evidence: dict[str, dict]
    missing: list[str]
    rejected: list[dict]
    mode: str
    built_at: str
    schema_hash: str

    @property
    def hash(self) -> str:
        # Operational creation time is not part of historical feature identity.
        data = asdict(self)
        data.pop('built_at')
        return digest(data)

@dataclass(frozen=True)
class Forecast:
    engine: str
    target: str
    event_id: str
    snapshot_hash: str
    home_margin: float
    home_win_probability: float
    expected_total: float | None
    assumptions: dict
    artifact: dict

    def checked(self) -> 'Forecast':
        finite(self.home_margin, 'home_margin')
        p = finite(self.home_win_probability, 'home_win_probability')
        if not 0 <= p <= 1:
            raise FamilyError('Probability outside [0,1].')
        if self.target != 'home_margin':
            raise FamilyError('Wrong forecast target.')
        if self.expected_total is not None and finite(self.expected_total, 'expected_total') < abs(self.home_margin):
            raise FamilyError('Expected total cannot be below the absolute expected margin.')
        return self
