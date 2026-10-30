"""Conditional arithmetic; input estimates must come from verified evidence.

These functions do not fit a distribution, calibrate an event probability or
promise a betting advantage. Missing evidence returns None, never guessed zero.
"""
import math


def _finite(value, low=0., high=None):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError('A finite numeric input is required')
    if value < low or (high is not None and value > high):
        raise ValueError('Input outside its supported range')
    return float(value)


def project_receiving(routes, targets_per_route, catch_rate, yards_per_catch):
    values=(routes,targets_per_route,catch_rate,yards_per_catch)
    if any(v is None for v in values):
        return None
    r=_finite(routes);t=_finite(targets_per_route,high=1.);c=_finite(catch_rate,high=1.);y=_finite(yards_per_catch)
    result=r*t*c*y
    if not math.isfinite(result):raise ValueError('Projection overflow')
    return result


def poisson_at_least_one(rate):
    if rate is None:return None
    return -math.expm1(-_finite(rate))


def market_ev(win_probability, decimal_odds, push_probability=0.):
    if any(v is None for v in (win_probability,decimal_odds,push_probability)):
        return None
    win=_finite(win_probability,high=1.);push=_finite(push_probability,high=1.);price=_finite(decimal_odds)
    if win+push>1. or price<=1.:raise ValueError('Invalid probability mass or price')
    result=win*price+push-1.
    if not math.isfinite(result):raise ValueError('EV overflow')
    return {'expected_profit_per_unit':result,'break_even_win_probability':(1.-push)/price}
