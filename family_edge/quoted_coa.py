"""Fail closed when a displayed selection is not the captured offered contract."""
import hashlib
import json
from datetime import datetime, timedelta


def pointer(value, path):
    for key in path.split('/')[1:]:
        key = key.replace('~1', '/').replace('~0', '~')
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def validate_quote(quote, raw, game, as_of):
    if hashlib.sha256(raw).hexdigest() != quote['source_sha256']:
        raise ValueError('Original source hash mismatch')
    source = json.loads(raw)
    header = source['header']
    if str(header['id']) != str(game['event_id']):
        raise ValueError('Wrong event')
    comp = header['competitions'][0]
    if comp['status']['type']['state'] != 'pre':
        raise ValueError('Pregame source required')
    teams = {x['homeAway']: str(x['team']['id']) for x in comp['competitors']}
    if any(teams[s] != str(game[s]['id']) for s in ('home', 'away')):
        raise ValueError('Wrong participants')
    start = datetime.fromisoformat(game['starts_at'].replace('Z', '+00:00'))
    observed = datetime.fromisoformat(quote['observed_at'])
    check = datetime.fromisoformat(as_of)
    if not observed <= check < start or check - observed > timedelta(minutes=60):
        raise ValueError('Quote outside freshness or pregame boundary')
    if quote['book'] != pointer(source, '/pickcenter/0/provider/name'):
        raise ValueError('Book mismatch')
    for field in ('line', 'price', 'opposing_price'):
        if field == 'line' and quote['family'] == 'moneyline':
            continue
        if quote[field] != pointer(source, quote[field + '_pointer']):
            raise ValueError('Offered line/price mismatch: ' + field)
    if quote['family'] == 'game_total':
        if quote['line_pointer'] != '/pickcenter/0/overUnder':
            raise ValueError('Main total pointer required')
        expected = ('overOdds', 'underOdds') if quote['side'] == 'over' else ('underOdds', 'overOdds')
        if [quote[k] for k in ('price_pointer', 'opposing_price_pointer')] != ['/pickcenter/0/' + k for k in expected]:
            raise ValueError('Wrong total side binding')
    elif quote['family'] == 'moneyline':
        s = quote['side']; other = 'home' if s == 'away' else 'away'
        if quote['price_pointer'] != '/pickcenter/0/' + s + 'TeamOdds/moneyLine' or quote['opposing_price_pointer'] != '/pickcenter/0/' + other + 'TeamOdds/moneyLine':
            raise ValueError('Wrong moneyline side binding')
        if quote['line'] is not None:
            raise ValueError('Moneyline has no threshold')
    else:
        raise ValueError('Unimplemented market; preserve in research')
    for field in ('price', 'opposing_price'):
        if abs(quote[field]) < 100:
            raise ValueError('Invalid American price')
    return True


def attach_model(quote, forecast):
    for key in ('event_id', 'league', 'family', 'stat', 'line', 'side'):
        if quote[key] != forecast[key]:
            raise ValueError('Forecast does not match offered contract: ' + key)
    return dict(quote, model_estimate=forecast['probability'], forecast_seal=forecast['seal'])


def modeled_watch_candidates(quotes):
    """Keep the higher modeled side per event; preserve rejected sides in evidence."""
    best = {}
    for q in quotes:
        p = q.get('model_estimate')
        if p is None or not .5 < p <= 1:
            continue
        key = (q['event_id'], q['family'], q['stat'], q['line'])
        if key not in best or p > best[key]['model_estimate']:
            best[key] = q
    return sorted(best.values(), key=lambda q: -q['model_estimate'])


def gold_market_watches(quotes, count=10):
    """Rank the strongest quoted ML favorites, one per game; no totals mixed in."""
    best = {}
    for q in quotes:
        if q['family'] != 'moneyline' or q['price'] >= -100:
            continue
        key = q['event_id']
        if key not in best or q['price'] < best[key]['price']:
            best[key] = q
    return sorted(best.values(), key=lambda q: q['price'])[:count]
