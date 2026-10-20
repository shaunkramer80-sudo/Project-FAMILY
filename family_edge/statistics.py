"""Small dependency-free statistics for later execution; none run in code-only delivery."""
from __future__ import annotations
import math
import random
from statistics import mean
from .domain import FamilyError, finite

def binary_scores(probability: float, outcome: int) -> dict:
    p = finite(probability, 'probability')
    if not 0 <= p <= 1 or type(outcome) is not int or outcome not in (0, 1):
        raise FamilyError('A binary probability and literal binary label are required.')
    selected = p if outcome else 1-p
    return {'binary_brier': (p-outcome)**2, 'two_class_brier': 2*(p-outcome)**2,
            'log_loss': -math.log(selected) if selected > 0 else 'Infinity'}

def wilson(successes: int, n: int, z: float = 1.959963984540054) -> list[float] | None:
    if n <= 0: return None
    p=successes/n; d=1+z*z/n
    m=(p+z*z/(2*n))/d
    r=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [max(0.,m-r),min(1.,m+r)]

def _choose_log(n: int, k: int) -> float:
    if not 0 <= k <= n: return -math.inf
    return math.lgamma(n+1)-math.lgamma(k+1)-math.lgamma(n-k+1)

def fisher(a: int, b: int, c: int, d: int) -> float:
    """Two-sided fixed-margin Fisher association diagnostic, not causal evidence."""
    total=a+b+c+d; row=a+b; col=a+c
    if total == 0: return 1.0
    def mass(x): return math.exp(_choose_log(col,x)+_choose_log(total-col,row-x)-_choose_log(total,row))
    observed=mass(a)
    return min(1.0,sum(mass(x) for x in range(max(0,row-(total-col)),min(row,col)+1) if mass(x) <= observed+1e-12))

def bh_adjust(pvalues: list[float]) -> list[float]:
    """Benjamini-Hochberg exploratory FDR values; searched-family size is retained."""
    m=len(pvalues); order=sorted(range(m),key=pvalues.__getitem__); result=[1.]*m; previous=1.
    for rank in range(m,0,-1):
        index=order[rank-1]; previous=min(previous,pvalues[index]*m/rank); result[index]=previous
    return result

def block_interval(rows: list[tuple[str,float]], draws: int = 2000, seed: int = 1701) -> dict:
    groups={}
    for day,value in rows: groups.setdefault(day,[]).append(value)
    if len(groups) < 8:
        return {'mean': mean([r[1] for r in rows]) if rows else None, 'ci95': None,
                'reason': 'fewer than eight independent date blocks', 'blocks':len(groups)}
    rng=random.Random(seed); blocks=list(groups.values()); estimates=[]
    for _ in range(draws):
        values=[x for _ in blocks for x in rng.choice(blocks)]
        estimates.append(mean(values))
    estimates.sort()
    return {'mean':mean([r[1] for r in rows]), 'ci95':[estimates[int(.025*(draws-1))],estimates[int(.975*(draws-1))]],
            'blocks':len(blocks),'draws':draws,'seed':seed,
            'scope':'conditional date-block resampling interval; not source authenticity or prospective proof'}
