# Measure a binary signal on a later season

`signal-value` fits an overall baseline rate and separate group rates using only
one declared training season. It evaluates those fixed probabilities on the
same eligible rows from a later season. A small improvement is worth measuring:
a Brier score of 0.210 instead of 0.212 is an improvement of 0.002, even when
both methods choose the same side at a 0.5 threshold. Its uncertainty and
repeatability determine how much that difference supports a claim.

This command evaluates the binary outcome supplied in the file. A probability
of becoming the opportunity leader is not a probability of beating a ticket's
points, yards or other line. The command never converts one into the other.

## Input

The file is a JSON array, not an object containing an array. Each record needs:

| Field | Required value |
| --- | --- |
| `record_id` | Unique nonempty string identifying this case |
| `season` | Positive integer; strings and decimal numbers are rejected |
| `cluster_id` | Nonempty string for the dependency group used in resampling |
| `group` | Nonempty string naming a signal group available before the outcome |
| `outcome` | Integer `0`, integer `1`, or explicit `null` when unknown |

Choose groups and the meaning of the outcome before evaluating the test
season. Group definitions derived from the target game's eventual leader are
retrospective descriptions, not pregame signals. The caller must separately
establish timestamps, eligibility, source provenance and any protected-data
restrictions. This arithmetic module does not acquire or authenticate sources.

The training season must precede the test season. Missing outcomes stay unknown.
Every duplicate ID is rejected, including its first occurrence. Other malformed
rows remain in the output with reasons. Other seasons remain visible but are
not fit or scored. A test group absent from training remains unscored; it does
not silently inherit the overall rate. Comparisons include only test rows on
which both baseline and group probabilities exist.

## Synthetic example

These invented records demonstrate the interface only. Save them as
`synthetic_signal.json` outside the repository's real data directories.

```json
[
  {"record_id":"T1","season":2023,"cluster_id":"T1","group":"A","outcome":1},
  {"record_id":"T2","season":2023,"cluster_id":"T2","group":"A","outcome":1},
  {"record_id":"T3","season":2023,"cluster_id":"T3","group":"A","outcome":1},
  {"record_id":"T4","season":2023,"cluster_id":"T4","group":"A","outcome":0},
  {"record_id":"T5","season":2023,"cluster_id":"T5","group":"B","outcome":0},
  {"record_id":"T6","season":2023,"cluster_id":"T6","group":"B","outcome":0},
  {"record_id":"T7","season":2023,"cluster_id":"T7","group":"B","outcome":0},
  {"record_id":"T8","season":2023,"cluster_id":"T8","group":"B","outcome":1},
  {"record_id":"E1","season":2024,"cluster_id":"EVENT1","group":"A","outcome":1},
  {"record_id":"E2","season":2024,"cluster_id":"EVENT2","group":"B","outcome":0}
]
```

```bash
python -m family signal-value --file synthetic_signal.json \
  --train-season 2023 --test-season 2024 \
  --bootstrap-samples 1000 --seed 20261020 \
  --outcome-scope SYNTHETIC_ROLE_SUCCESS > synthetic_signal_result.json
```

The overall training rate is 0.5; group rates are 0.75 and 0.25. The two invented
test cases both support the group model. They are not evidence of real-world
performance. No source or protected holdout is opened by this example.

## Read the result

The schema is `FAMILY_SIGNAL_VALUE_V1`:

- `fit` records training IDs, counts and unsmoothed empirical rates.
- `evaluation` compares paired Brier score, natural-log loss and threshold
  accuracy on `scored_record_ids`. Lower Brier/log loss is better; higher
  accuracy is better. Each `improvement` is positive when the candidate is
  better, with loss improvements defined as baseline minus candidate.
- `rows` retains every input record and its status, errors and available scores.
  `exclusions` makes missing outcomes and unscored or rejected cases visible.
- `per_group` describes rates and gaps; it does not certify calibration.
- `bootstrap` resamples complete test clusters together, holding the training
  fit fixed. Its percentile intervals describe conditional test-cluster
  sensitivity. They omit training-fit and model-selection uncertainty.

A zero-crossing improvement interval does not establish improvement. A wholly
positive interval alone also does not prove deployment value: source timing,
selection effects, repeated entities and group definitions still matter.
Clustering one dependency does not remove every player, team or source overlap.
Unsmoothed estimates can be extreme in small training groups. Log loss clips
probabilities by the reported epsilon for numerical evaluation only.

Bootstrap samples default to 1,000 and must be an integer from 1 through 10,000.
The seed defaults to 20261020 and must be an unsigned 64-bit integer. The default
outcome scope is `UNBOUND_BINARY_OUTCOME`; supplying a label does not verify it.

The command reads one input file and writes JSON to stdout. It does not modify
the source file, tickets or runtime stores. Input is limited to 10 MB. Malformed
JSON, repeated object keys, non-finite constants or invalid global parameters
produce a clear error and exit code 1. Exit code 0 means evaluation completed;
individual rejected rows may still exist. `release` remains `HOLD` and
`automatic_clearance` remains false. No forecast promotion, betting action,
independent review or release control is bypassed.

The attached `guardians` report records software gap diagnostics and triage;
it uses no legacy routing or release authority and implies no animal or human
agent execution.

Scoring background: Gneiting and Raftery, [Strictly Proper Scoring Rules,
Prediction, and Estimation](https://sites.stat.washington.edu/people/raftery/Research/PDF/Gneiting2007jasa.pdf),
JASA (2007). This implementation reports losses to minimize and explicitly
clips the logarithmic loss for finite numerical output.
