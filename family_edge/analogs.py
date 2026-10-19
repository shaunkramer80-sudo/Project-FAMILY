"""Retrieve similar games from pregame descriptors, never from their future scores."""
from __future__ import annotations
from .domain import FeatureSpec, Policy

def similarity(a: dict, b: dict, specs: list[FeatureSpec], minimum_overlap: float) -> tuple[float,float]:
    total=sum(s.weight for s in specs if s.similarity)
    available=0.; cost=0.
    if total <= 0: return 0.,0.
    for spec in specs:
        if not spec.similarity: continue
        if spec.name not in a or spec.name not in b: continue
        available += spec.weight
        if spec.kind == 'numeric':
            distance=min(1.,abs(a[spec.name]-b[spec.name])/spec.scale)
        else: distance=float(a[spec.name]!=b[spec.name])
        cost += spec.weight*distance
    coverage=available/total
    if available == 0 or coverage < minimum_overlap: return 0.,coverage
    return max(0.,(1-cost/available)*coverage),coverage

def nearest(query: dict, cases: list[dict], specs: list[FeatureSpec], policy: Policy,
            excluded: set[str] | None = None, limit: int | None = None) -> list[dict]:
    excluded=excluded or set(); ranked=[]
    for case in cases:
        event=case['event']
        if event['id'] in excluded or event['league'] != query['event']['league']: continue
        if event['target'] != query['event']['target']: continue
        score,overlap=similarity(query['values'],case['features'],specs,policy.minimum_overlap)
        if score <= 0: continue
        ranked.append({'case':case,'similarity':score,'feature_overlap':overlap})
    ranked.sort(key=lambda r:(-r['similarity'],r['case']['event']['starts_at'],r['case']['event']['id']))
    return ranked[:limit or policy.analog_limit]

def matched_controls(seed: dict, cases: list[dict], specs: list[FeatureSpec], policy: Policy) -> dict:
    similar=nearest({'event':seed['event'],'values':seed['features']},cases,specs,policy,{seed['event']['id']})
    return {'similar_failures':[r for r in similar if r['case']['diagnosis']['major_miss']],
            'similar_nonfailures':[r for r in similar if not r['case']['diagnosis']['major_miss']],
            'all_analogs':similar,
            'selection':'pregame similarity first; results separated only after retrieval',
            'causality':'not established by matching'}
