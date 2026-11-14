"""Descriptive film inventory helpers; no forecasts or recommendation scores."""
import math
import re
import unicodedata


def normalized_name(text):
    text = unicodedata.normalize('NFKD', str(text)).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9 ]', '', text.lower())


def roster_index(payload, season):
    if payload.get('season', {}).get('year') != season:
        raise ValueError('Roster season does not match the requested research season')
    result = {}
    for group in payload.get('athletes', []):
        for row in group.get('items', []):
            key = str(row['id'])
            if key in result and result[key] != row:
                raise ValueError('Conflicting roster identity')
            result[key] = row
    return result


def profile_ids(statistics, roster):
    """Choose distinct recent QB, RB and two receivers for descriptive cards.

    Passing attempts, carries and receptions establish past participation only.
    A dual-threat QB cannot silently occupy both QB and running-back slots.
    """
    result = []
    for category, positions, limit, field in [
        ('passing', {'QB'}, 1, 'C/ATT'),
        ('rushing', {'RB', 'FB'}, 1, 'CAR'),
        ('receiving', {'WR', 'TE'}, 2, 'REC'),
    ]:
        block = next((x for x in statistics if x.get('name') == category), {})
        rows = block.get('athletes', [])
        def count(row):
            value = dict(zip(block.get('labels', []), row.get('stats', []))).get(field, '0')
            try:
                number = float(str(value).split('/')[-1])
                return number if math.isfinite(number) else -1
            except ValueError:
                return -1
        added = 0
        for row in sorted(rows, key=count, reverse=True):
            key = str(row['athlete']['id'])
            if key in result or key not in roster or count(row) <= 0:
                continue
            if roster[key].get('position', {}).get('abbreviation') not in positions:
                continue
            result.append(key); added += 1
            if added == limit:
                break
    return result


def named_player_ids(clip, roster):
    """Require a complete source-supplied name; never infer from a surname."""
    text = normalized_name(clip.get('headline', '') + ' ' + clip.get('description', ''))
    result = []
    for key, row in roster.items():
        name = normalized_name(row.get('displayName', row.get('fullName', '')))
        if name and re.search(r'\b' + re.escape(name) + r'\b', text):
            result.append(key)
    return result


def is_play_clip(clip):
    title = str(clip.get('headline', '')).lower()
    if re.search(r'\b(interview|recap|highlights|praises|credits|credit|reacts|reaction|takeaways|mindset|dominate|dominates)\b', title):
        return False
    duration = clip.get('duration')
    return (type(duration) in {int, float} and math.isfinite(duration) and 0 < duration <= 90
            and bool(re.search(r'\b(td|touchdown|pass|catch|reception|run|runs|interception|intercepted|sack|sacked|fumble|fumbles|tackle|tackles|tackled|stop|stops|stopped|incomplete|incompletion)\b', title)))


def select_coverage_clips(candidates, team_id, limit=2):
    """Cover different named players where possible, with adverse events retained."""
    pool = [c for c in candidates if team_id in c['team_ids'] and is_play_clip(c)
            and any(p['team_id'] == team_id and p.get('position') not in {'PK', 'P'}
                    for p in c.get('named_players', []))]
    pool.sort(key=lambda c: (c['event_date'], c['id']), reverse=True)
    adverse = [c for c in pool if re.search(r'\b(interception|sack|fumble|incomplete|stopped|tackles)\b', c['headline'], re.I)]
    ordered = adverse[:1] + [c for c in pool if c not in adverse[:1]]
    chosen = []; seen_players = set()
    for allow_repeat in [False, True]:
        for clip in ordered:
            names = {p['id'] for p in clip['named_players'] if p['team_id'] == team_id}
            if clip in chosen or (not allow_repeat and names <= seen_players):
                continue
            chosen.append(clip); seen_players.update(names)
            if len(chosen) >= limit:
                return chosen
    return chosen


def stat_issues(category, stats):
    """Flag an internal box-score contradiction without silently repairing it."""
    attempts = {'rushing': 'CAR', 'receiving': 'REC'}.get(category)
    if not attempts or not all(k in stats for k in (attempts, 'YDS', 'LONG')):
        return []
    try:
        count, yards, longest = (float(stats[k]) for k in (attempts, 'YDS', 'LONG'))
    except (ValueError, TypeError):
        return []
    if not all(math.isfinite(x) for x in (count, yards, longest)):
        return ['Non-finite value in source stat line']
    if count < 0 or count != int(count):
        return ['Source attempt/reception count is not a nonnegative integer']
    if yards > count * max(0, longest):
        return ['Source yards exceed count multiplied by longest gain; verify original box score']
    return []
