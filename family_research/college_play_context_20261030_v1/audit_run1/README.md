# College sprint — first data and baseline audit

Date: 2026-10-30. This is a primary-assistant deterministic audit, not output from the three queued SHOTIME jobs. Those jobs had no receipts or project outputs at inspection. The 12 existing Oct30 worker receipts exhausted the unchanged daily allowance. No new worker request, exception or retry was submitted.

## What actually ran

- Checked the exact GitHub data blob 4a2022e86bbc9ce9c3ee03af14f1cecfe1687a80, SHA256 05e0b40e3a7446338d93065ffa7dd831de620768df0c1731ed9f294c17ff989d.
- Ran audit_baselines.py on all 1,706 offensive category records.
- Ran 7 deterministic unittest checks in a clean Python environment; all passed. These test duplicate/conflicting records, cutoff isolation, same-time exclusion, negative yards, unknown values and order invariance.
- No model, paid source, production change or protected NFL data was used.

## Coverage and results

180 passing rows were outside this rushing/receiving diagnostic. Of the remaining 1,526 rows, 1,264 lacked three earlier recorded games. The 262 eligible cases represent 86 players and 32 unique games. Exact duplicate count 0; invalid date/yard count 0. Absent player games were not inserted as zeros.

| Yardage MAE (lower is better) | Last observed game | Last-three median | Last-three mean |
|---|---:|---:|---:|
| Rushing: 121 cases |24.4380|20.6612|21.8567|
| Receiving: 141 cases |26.4255|24.2270|23.0875|
| Combined: 262 cases |25.5076|22.5802|22.5191|

Every estimate uses strictly earlier event timestamps; the complete per-case outcomes, inputs and errors are retained in AUDIT_RESULTS.json. All three baselines were specified and reported; no best method was promoted or tuned. This is reconstructed retrospective evaluation, not evidence that original sources existed before historical kickoff. Error rows are correlated within players/games. It does not test calibrated probabilities, current prices, profit or a complete-season eligible cohort.

## Next useful engineering step

Have the already-queued feature and evaluation builders produce their code after the existing budget resets. Independently compare those outputs with these fixed invariants before integrating. Validate a candidate against these simple baselines on the same eligible later-game cases. Repair cohort coverage and player opportunity inputs first: a large play count does not fix missing player histories. Do not resubmit the queued jobs or add a new one solely for this audit.

## Reproduce

Place the exact repository COLLEGE_PATTERN_PACK.json in this directory, then run:

    python -m unittest discover -s . -v
    python audit_baselines.py

The collector's post-play scores and quarter aggregates were not used as forecast inputs. No route, snap or coverage data was fabricated. The locked COA design was untouched.
