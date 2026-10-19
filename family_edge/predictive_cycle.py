"""FL329.2 bounded predictive research. No live selections or release authority.

Historical branches are separate functions with shared eligible league context;
they are NOT independently operated people or authenticated blind processes.
"""
import math
from collections import defaultdict
from pathlib import Path
import hashlib
from .domain import digest, moment
from .statistics import binary_scores, block_interval
from .turnover_dna import validate, count
from .exact_market_replay import write_once, read_seal

MODELS = ('league', 'oracle_vernon', 'oracle_jonny', 'parent',
          'edge_fixed_shrink', 'edge_online_blend')
RECIPE = dict(id='FL329_2_PREDICTIVE_CYCLE_01', seasons=[2016, 2017, 2018],
              lane='EXPLORATORY_CHRONOLOGICAL_RECONSTRUCTION', lookback=8,
              minimum_branch_games=4, pseudo_games=8, fixed_parent_weight=.25,
              online_minimum_settled_predictions=128, online_ridge=1.,
              online_weight_bounds=[0., 1.], classification_threshold=.7,
              diagnostic_high_probability_threshold=.8,
              branch_disagreement_threshold=.10, bootstrap_draws=500,
              bootstrap_seed=32902, max_candidate_recipes=2,
              retune_after_results=False, protected_seasons_opened=[],
              selection_adjustment=None, operational_release=False)


def implementation_hash():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def validate_teams(rows):
    if not rows:
        raise ValueError('Empty research cohort')
    validate(rows)
    pairs = defaultdict(list)
    for r in rows:
        if (r.get('kind') != 'TEAM' or r['entity_id'] != r['team']
                or r['team'] == r['opponent'] or type(r['week']) is not int):
            raise ValueError('Source-bound team identity required')
        for k in ('interceptions', 'fumbles', 'fumbles_lost', 'turnovers', 'takeaways'):
            if type(r[k]) is not int or count(r[k]) != r[k]:
                raise ValueError('Literal integer counts required')
        pairs[r['game_id']].append(r)
    for rs in pairs.values():
        if len(rs) != 2:
            raise ValueError('Two opposing team rows required')
        a, b = rs
        if (a['team'] != b['opponent'] or b['team'] != a['opponent']
                or a['starts_at'] != b['starts_at']
                or a['season'] != b['season'] or a['week'] != b['week']
                or a['takeaways'] != b['turnovers'] or b['takeaways'] != a['turnovers']):
            raise ValueError('Inconsistent game pair or takeaways')
    return rows


def branch_forecast(request, own_history, league_probability, branch):
    """Narrow input: no target outcomes or sibling branch forecast accepted."""
    if set(request) != {'game_id', 'team', 'opponent', 'starts_at'}:
        raise ValueError('Identity/time-only target request required')
    if branch not in ('VERNON', 'JONNY'):
        raise ValueError('Separate registered branch required')
    if (type(league_probability) not in (float, int)
            or not math.isfinite(league_probability) or not 0 < league_probability < 1):
        raise ValueError('Eligible league probability required')
    cutoff = moment(request['starts_at'])
    entity = request['team'] if branch == 'VERNON' else request['opponent']
    field = 'turnovers' if branch == 'VERNON' else 'takeaways'
    if any(r['game_id'] == request['game_id'] or r['team'] != entity
           or moment(r['starts_at']) >= cutoff or moment(r['available_at']) > cutoff
           for r in own_history):
        raise ValueError('Branch received target, sibling-entity or unavailable history')
    if len({r['game_id'] for r in own_history}) != len(own_history):
        raise ValueError('Duplicate branch history')
    hist = sorted(own_history, key=lambda r: (moment(r['starts_at']), r['game_id']))[-8:]
    if len(hist) < 4:
        return None
    return dict(branch=branch, probability=(sum(r[field] > 0 for r in hist)
                + 8 * league_probability) / (len(hist) + 8),
                history_game_ids=[r['game_id'] for r in hist], samples=len(hist),
                sibling_forecast_consumed=False, authenticated_independent_operator=False)


def online_weight(training, cutoff, target_id):
    """Brier-optimal scalar blend with a fixed zero-centered ridge penalty.

Training contains saved earlier parent forecasts, never in-sample refits.
Outcome availability is checked again before a label is consumed.
"""
    if any(r['game_id'] == target_id or moment(r['starts_at']) >= moment(cutoff)
           or moment(r['available_at']) > moment(cutoff) for r in training):
        raise ValueError('Unsettled or target training label')
    if len({(r['game_id'], r['team']) for r in training}) != len(training):
        raise ValueError('Duplicate training forecast')
    numerator = 0.; denominator = RECIPE['online_ridge']
    for r in training:
        for k in ('league', 'parent'):
            if type(r[k]) not in (float, int) or not math.isfinite(r[k]) or not 0 <= r[k] <= 1:
                raise ValueError('Invalid saved training probability')
        if type(r['outcome']) is not int or r['outcome'] not in (0, 1):
            raise ValueError('Binary training label required')
        delta = r['parent'] - r['league']
        numerator += delta * (r['outcome'] - r['league'])
        denominator += delta * delta
    if len(training) < RECIPE['online_minimum_settled_predictions']:
        return 0.
    return min(1., max(0., numerator / denominator))


def forecast_ledger(rows):
    validate_teams(rows)
    ordered = sorted(rows, key=lambda r: (moment(r['starts_at']), r['game_id'], r['team']))
    times = {id(r): (moment(r['starts_at']), moment(r['available_at'])) for r in rows}
    ledger = []; skipped = []
    for target in ordered:
        cutoff = times[id(target)][0]
        history = [r for r in ordered if r['game_id'] != target['game_id']
                   and times[id(r)][0] < cutoff and times[id(r)][1] <= cutoff]
        p0 = (sum(r['turnovers'] > 0 for r in history) + 1) / (len(history) + 2)
        request = {k: target[k] for k in ('game_id', 'team', 'opponent', 'starts_at')}
        own = branch_forecast(request, [r for r in history if r['team'] == target['team']], p0, 'VERNON')
        opp = branch_forecast(request, [r for r in history if r['team'] == target['opponent']], p0, 'JONNY')
        if own is None or opp is None:
            skipped.append(dict(game_id=target['game_id'], team=target['team'], reason='SHORT_BRANCH_HISTORY'))
            continue
        parent = (own['probability'] + opp['probability']) / 2
        training = [r for r in ledger if moment(r['available_at']) <= cutoff
                    and moment(r['starts_at']) < cutoff and r['game_id'] != target['game_id']]
        weight = online_weight(training, target['starts_at'], target['game_id'])
        # Forecast values above are complete before attaching target labels below.
        forecast = dict(league=p0, oracle_vernon=own['probability'], oracle_jonny=opp['probability'],
                        parent=parent, edge_fixed_shrink=p0 + .25 * (parent - p0),
                        edge_online_blend=p0 + weight * (parent - p0))
        ledger.append(dict(game_id=target['game_id'], team=target['team'], opponent=target['opponent'],
            season=target['season'], week=target['week'], starts_at=target['starts_at'],
            available_at=target['available_at'], forecast=forecast, **forecast,
            outcome=int(target['turnovers'] > 0), actual_turnovers=target['turnovers'],
            vernon=own, jonny=opp, parent_weight=weight, training_n=len(training),
            training_keys_sha256=digest([[r['game_id'], r['team']] for r in training]),
            latest_training_available_at=max((r['available_at'] for r in training), key=moment) if training else None,
            branch_disagreement=abs(own['probability'] - opp['probability']),
            operational_release=False))
    return ledger, skipped


def scores(rows, model):
    if not rows:
        return dict(n=0, brier=None, log_loss=None)
    vals = [binary_scores(r[model], r['outcome']) for r in rows]
    tp = sum(r[model] >= .7 and r['outcome'] == 1 for r in rows)
    fp = sum(r[model] >= .7 and r['outcome'] == 0 for r in rows)
    fn = sum(r[model] < .7 and r['outcome'] == 1 for r in rows)
    high = [r for r in rows if r[model] >= .8]
    bins = []
    for lo, hi in [(0, .6), (.6, .7), (.7, .8), (.8, 1.0000001)]:
        group = [r for r in rows if lo <= r[model] < hi]
        bins.append(dict(lower=lo, upper=min(1., hi), n=len(group),
            mean_prediction=sum(r[model] for r in group) / len(group) if group else None,
            observed_rate=sum(r['outcome'] for r in group) / len(group) if group else None))
    return dict(n=len(rows), brier=sum(x['binary_brier'] for x in vals) / len(rows),
        log_loss=sum(x['log_loss'] for x in vals) / len(rows), calibration=bins,
        true_positives=tp, false_positives=fp, false_negatives=fn,
        precision=tp / (tp + fp) if tp + fp else None, recall=tp / (tp + fn) if tp + fn else None,
        high_probability_n=len(high), high_probability_misses=sum(r['outcome'] == 0 for r in high),
        threshold_scope='Research diagnostics only; not approved Gold/Platinum/Diamond definitions')


def evaluate(ledger, skipped):
    metrics = {m: scores(ledger, m) for m in MODELS}
    comparisons = {}
    for model in ('edge_fixed_shrink', 'edge_online_blend'):
        comparisons[model] = {base: block_interval([
            (f"{r['season']}_{r['week']}", (r[model]-r['outcome'])**2-(r[base]-r['outcome'])**2)
            for r in ledger], draws=500, seed=32902) for base in ('league', 'parent')}
    groups = {'branch_gap_under_0_10': [r for r in ledger if r['branch_disagreement'] < .1],
              'branch_gap_at_least_0_10': [r for r in ledger if r['branch_disagreement'] >= .1]}
    return dict(protocol=RECIPE, prediction_rows=len(ledger), unique_games=len({r['game_id'] for r in ledger}),
        skipped_rows=len(skipped), metrics=metrics, paired_brier_difference=comparisons,
        by_season={str(s): {m: scores([r for r in ledger if r['season'] == s], m) for m in MODELS}
                   for s in RECIPE['seasons']},
        disagreement_strata={g: {m: scores(rs, m) for m in MODELS} for g, rs in groups.items()},
        failures=[dict(game_id=r['game_id'], team=r['team'], outcome=r['outcome'],
                       predictions=r['forecast'], branch_gap=r['branch_disagreement']) for r in ledger
                  if any(r[m] >= .8 and r['outcome'] == 0 for m in MODELS)],
        online_weight_range=[min(r['parent_weight'] for r in ledger), max(r['parent_weight'] for r in ledger)],
        independent_forward_tested_predictions=0, validated_predictive_improvements=0,
        evidence_lane='Exploratory chronological reconstruction of already inspected development seasons',
        validation='PENDING_SEPARATE_REVIEW_AND_UNTOUCHED_CONFIRMATION', selection_adjustment=None,
        joint_probability=None, market_baseline=None, current_2026_forecast=None, operational_release=False)


def record(root, run_id, inputs, result):
    if not run_id or not run_id.replace('_', '').isalnum():
        raise ValueError('Simple immutable run identity required')
    path = Path(root) / run_id
    pin = dict(inputs=inputs, recipe=RECIPE, implementation_sha256=implementation_hash())
    if path.exists():
        if read_seal(path / 'INPUT.json')['body'] != pin or read_seal(path / 'RESULT.json')['body'] != result:
            raise ValueError('Immutable prediction research conflict')
        return result
    write_once(path / 'INPUT.json', pin)
    write_once(path / 'RESULT.json', result)
    return result
