# Paired chronological evaluator — November 1, run 3

## Completed locally

`paired_evaluator.py` implements strict prospective timestamp checks separately from retrospective history checks, whole-row paired exclusions, preserved errors/losses, deterministic UTC-date partitions, and descriptive probability bins. Fourteen independent unit tests passed in a clean-environment subprocess after a kernel seccomp filter denied new file opens/writes, sockets and subprocess creation. Inputs and reviewed standard-library modules were preloaded; results left through stdout. See VALIDATION.log and run_isolated.py. This is primary-assistant code, not SHOTIME output.

All1,706 actual college player-category rows were processed through the preserved rolling baseline routine. The same262 eligible observations,86players,32games were scored for each comparator. The1,264 insufficient-history rows and180 passing-category rows outside this yardage diagnostic remain excluded explicitly. Missing player appearances are not inserted aszero.

| Method vs last observed game | MAE yards | Baseline MAE | Lower error | Equal | Higher error |
|---|---:|---:|---:|---:|---:|
| Three-game mean |22.5191|25.5076|144|5|113|
| Three-game median |22.5802|25.5076|92|104|66|

These counts compare yardage error, not winning wagers or threshold accuracy. Both methods and every loss are retained in AUDIT_RESULTS.json. All timestamped history is strictly earlier than the target event; original publication timestamps are missing, so no actual pregame availability is claimed.

## Chronological diagnostic

A fixed October15 UTC boundary partitions cases without splitting a UTC date. No model was fitted or selected on either subset. This is an additional diagnostic on already inspected history, NOT an untouched test set.

| Three-game mean | Cases | Method MAE | Baseline MAE | Lower/equal/higher error |
|---|---:|---:|---:|---|
| Before Oct15 |128|23.5807|27.5313|78 /1 /49|
| Oct15 onward |134|21.5050|23.5746|66 /4 /64|

The later subset has almost as many case-level losses as wins despite a lower average error. No significance, calibrated90%, return or deployment claim is justified. Repeated players/games are not independent observations. Probability code was tested only with synthetic exact arithmetic; no real probability model was evaluated.

## Worker status and stopped branch

Initial features FAILED; initial evaluator FAILED with zero discovered tests; challenge COMPLETED with factual errors documented in audit_run2. Yesterday's single history correction FAILED and remains CLOSED.

Exactly one new request this run: `college-fix-20261101-02-evaluation`, max_requests1, max_output_tokens6000, use_webfalse, zero context_paths. The correction addressed the original zero-test discovery failure explicitly. It returned9 discovered tests but FAILED3: timezone validation, invalid-number handling, and win-count arithmetic. No unverified source was published. Its receipt is preserved here and in family_worker/receipts. This evaluator correction branch is now CLOSED; do not resubmit. Neither failed implementation was executed locally because source was not published. No model/control/cap/GPU changes, exemptions, purchases or new automation.

## Remaining work

The history normalizer and this paired evaluator now work locally. The frozen H1volume, H2longest-gain, H3volume-times-efficiency protocol remains in audit_run2/FUTURE_TEST_PROTOCOL.json unchanged. No later unseen game outcomes were acquired/evaluated this run. Do not relabel these262 already viewed observations as unseen or use the protected NFL2025+ holdouts. Final run should provide a concise working/failing handover, and can test truly later uninspected college records only with source identity, timing and missingness preserved. Role causality still needs independently timestamped participation/availability evidence.

## Reproduce

From this folder, with Linux libseccomp2 and system Python3:

```sh
python3 run_isolated.py
```

The launcher reads the original parent COLLEGE_PATTERN_PACK.json (Git blob4a2022e86bbc9ce9c3ee03af14f1cecfe1687a80; SHA25605e0b40e3a7446338d93065ffa7dd831de620768df0c1731ed9f294c17ff989d). Local source copies of the prior normalizer/baselines preserve standalone imports. No data/forecast/receipt is overwritten; generated result lives in this distinct audit_run3 path. The finite four-run series is not extended.
