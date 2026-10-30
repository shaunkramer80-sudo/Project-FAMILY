# NFL information and matchup development protocol

Frozen method before the first aggregate score in this increment (October 29,
2026, America/Chicago). This is additive development, not a replacement for the
existing combined/five-band workload models or a claim of untouched testing.

Only 2023 and 2024 NFL regular-season source rows are admitted. Never fetch an
all-season endpoint or NFL2025+, 2020, S22/2020 or protected game holdouts. Preserve
the separate existing prospective path. Current-game outcomes are labels only;
all features use strictly earlier weeks and exact GSIS/season/team identities.
Require observations in all six preceding team games; missing/DNP rows are not
zeroes. Retain every excluded case and its reason.

Baseline: mean receiving yards in the six previous team games. Challenger:
ridge linear mean model (lambda=10, intercept unpenalized, standardized using
2023 only), five declared prior-only features: six-game receiving yards, last
three minus preceding three target change, six-game receiving air yards,
opponent six-game position receiving yards allowed, and team six-game targets.
Train on 2023, evaluate on the same eligible 2024 cases as baseline. Clip the
predicted mean at zero. Report MAE and RMSE, all counts and failures; no search
over lambda/features, no selection using the 2024 result.

This conditional-on-observed-history cohort excludes many role changes and
injuries; coverage matters. A lower mean error is not a calibrated probability
of 25+/50+/75+ yards, a touchdown model, an accuracy promise, or a monetary edge.
No odds are supplied. Historical publication timestamps are unverified. These
seasons were already used in FAMILY development; neither is a fresh holdout.

Participation coverage, pressure and formation counts are descriptive discovery
inputs only. The provider publishes these season files after the postseason.
They are excluded from this pregame-like feature comparison. A route on the
primary target is not every player's route; on-field presence is not routes run.
Never backdate season-end summaries (NGS week0) into a pregame feature.

Next: investigate losing groups and source coverage, then freeze an explicit
future pregame forecast with timestamped availability, role and exact market
quotes. Keep calibration, dependence and actual scoring separate. No automatic
wager, purchase, or live-model promotion.
