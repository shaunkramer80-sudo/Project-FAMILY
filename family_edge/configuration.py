from __future__ import annotations
from pathlib import Path
import json
from .domain import FeatureSpec, Policy
from .storage import Repository

def load(root: str, config: str | None = None):
    path=Path(config) if config else Path(__file__).with_name('research.json')
    value=json.loads(path.read_text())
    policy=Policy(**value.get('policy',{}))
    specs=[FeatureSpec(**row) for row in value['features']]
    return Repository(root),policy,specs
