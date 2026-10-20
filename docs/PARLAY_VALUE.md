# Calculate value for an explicit parlay scenario

`parlay-value` shows what supplied probabilities and one total decimal quote
imply. It does not estimate the probabilities, fetch a price, place a wager or
turn a role-change probability into a ticket-leg win probability.

Each probability must concern the exact leg event, threshold, direction,
period and settlement rules being priced. An `outcome_scope` label and optional
contract hashes preserve declarations; they do not authenticate the match.
The default scope is `UNBOUND_BINARY_OUTCOME`. A non-exact scope remains a gap,
even if the arithmetic produces a positive number.

## Input and dependence

The file contains one JSON object:

| Field | Value |
| --- | --- |
| `scenario_id` | Nonempty string |
| `outcome_scope` | Optional uppercase scope label |
| `stake` | Nonnegative finite number or `null` when unknown |
| `decimal_odds` | Finite total parlay quote greater than 1, or `null` |
| `dependence` | `UNKNOWN` (default), `INDEPENDENCE_SCENARIO`, or `JOINT_SCENARIO` |
| `legs` | Nonempty array of unique `leg_id` values with `baseline_probability` and `candidate_probability`, each in [0,1] or `null` |
| `joint_probability` | Only in `JOINT_SCENARIO`: object with `baseline` and `candidate` joint probabilities or `null` |

Legs may also include `contract_sha256` and `event_id`. Shared-event groups
remain visible. Separate events alone do not establish independence.

`UNKNOWN` supplies dependence-free bounds, not a point estimate. For complete
marginals the joint probability lies between `max(0, sum(p) - (n - 1))` and
`min(p)`. These are mathematical bounds, not confidence intervals.

`INDEPENDENCE_SCENARIO` multiplies leg probabilities as an explicit assumption.
It does not prove independence. `JOINT_SCENARIO` takes an explicitly supplied
joint probability consistent with available marginal bounds. Marginal bounds
remain visible alongside either assumption-conditioned point. Unknown values
stay unknown; the command never fills them with zero or a guessed probability.

## Synthetic example

Save this invented scenario as `synthetic_parlay.json`. These are illustrative
inputs, not prices or probabilities for real teams or players.

```json
{
  "scenario_id":"SYNTHETIC_TWO_LEG",
  "outcome_scope":"SYNTHETIC_BINARY_LEGS",
  "stake":10,
  "decimal_odds":2.4,
  "dependence":"INDEPENDENCE_SCENARIO",
  "legs":[
    {"leg_id":"A","baseline_probability":0.6,"candidate_probability":0.7},
    {"leg_id":"B","baseline_probability":0.6,"candidate_probability":0.65}
  ]
}
```

```bash
python -m family parlay-value --file synthetic_parlay.json \
  > synthetic_parlay_result.json
```

Under the stated independence assumption, baseline joint probability is 0.36
and candidate probability is 0.455. At total decimal odds 2.4, expected profit
on the invented $10 stake is -$1.36 and +$0.92 respectively. Removing the
independence assumption gives candidate bounds [0.35, 0.65] and an expected
profit range [-$1.60, +$5.60]; a positive point estimate is no longer available.
Neither calculation establishes an actual opportunity.

## Read the result

The schema is `FAMILY_PARLAY_VALUE_V1`. `baseline` and `candidate` each contain
joint probability, bounds, fair decimal odds, expected value per unit of stake
and expected profit where the required inputs exist. `comparison` reports
probability lift in percentage points, relative probability lift, EV lift per
unit and profit lift. Relative lift is undefined when the baseline is zero.

For joint win probability `p`, total decimal return quote `d` and stake `s`:

```text
fair decimal odds = 1 / p                 (when p > 0)
expected profit per unit = p * d - 1
expected profit = s * (p * d - 1)
break-even joint probability = 1 / d
```

The decimal quote includes the returned stake. Supply the complete ticket's
actual total quote; this command does not assemble a quote from per-leg odds.
The simple EV formula represents a binary all-win/all-loss contract. Pushes,
voids, insurance, cash-outs, boosts and partial settlements require a matching
outcome/return model before these numbers can price a real ticket.

A small positive lift can be measured without implying positive absolute EV.
Better than a losing baseline can still mean losing in expectation. Validated
probabilities, a matching settlement contract, an executable quote and honest
dependence treatment remain necessary. No minimum gain automatically clears a
ticket, and no parlay becomes certain by adding individually strong legs.

The command reads one local file and writes JSON to stdout without changing
tickets or stores. Inputs are limited to 10 MB. Malformed JSON, duplicate object
keys, non-finite constants and invalid scenarios produce a clear error and
exit code 1. Missing permitted values remain gaps. Exit code 0 means arithmetic
completed, not that value is established. Every result stays `scenario_only`
with `release: HOLD`; independent validation, ethics, security, custody and
FORTRESS controls remain separate.

The attached `guardians` report records software gap diagnostics and triage;
it uses no legacy routing or release authority and implies no animal or human
agent execution.
