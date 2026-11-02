# Final college engineering handover — November 2, 2026

The authorized four-run series is finished. No replacement schedule, new model request, GPU, cap exemption, purchase, wager, production release or COA redesign was added in this final run.

## What works

- audit_run2/college_history.py: observed-only normalizer, exact/conflicting duplicate handling, slash passing attempts, finite/missing values and strict historical cutoff. Fifteen tests passed on the original1,706row college pack.
- audit_run3/paired_evaluator.py: paired errors on identical cohorts, explicit missingness/exclusions, date-order checks, retained losses and descriptive probability bins. Fourteen tests passed. The existing262cases are retrospective; no original publication-time or calibrated-probability claim.
- audit_run4/hypotheses.py: frozen H1volume persistence, H2longest-gain threshold persistence and H3volume-times-efficiency scorer. Eight tests passed with sockets, new file access and process spawning denied after source/data preloading. Applied to all original1,706rows:76player/category histories qualify for candidate calculations. These were computed November2, NOT original pregame forecasts. No later results were graded.

## Fresh source check: zero eligible completed games

Fetched all eight target teams'2026 schedules from ESPN on November2; all eight succeeded. No completed game in those schedules started after the immutable protocol freeze2026-10-31T20:20:36.305627Z. Four unique intervening games were excluded because they started BEFORE the freeze:401862813,401856844,401866451,401867838. Their appearance twice in raw discovery is due to both teams' schedules, not eight independent games. No results of those games were fetched or passed to the scorer.

This is a timing/data-availability blocker, not proof that the hypotheses work or fail. No retrospective substitution or cherry-picked replacement cohort was made. All H1/H2/H3 evaluated counts are0, MAEs unknown, and missing observed outcomes remain ungradable, not zero. The next eligible scheduled game in the fetched cohort is Toledo at Sacramento State,2026-11-05T00:00Z; schedules can change. The eight raw schedule responses and exact retrieval hashes/timestamps are preserved in COLLEGE_FINAL_SOURCE_20261102.zip (Library libfile_31acf38269fc8191930bcdaf89e90fa8). LATER_INPUT.json retains the audit manifest.

## What failed

Five total prior worker jobs used one model request each: initial history FAILED, initial evaluator FAILED, challenge report COMPLETED but contained documented factual errors, one corrected history attempt FAILED, and one corrected evaluator attempt FAILED. Both correction branches are CLOSED. No further automatic retry is authorized by this series. All receipts and previous data/code/forecasts remain unchanged. No failed generated source was published, so it could not be independently run locally.

The last-game baseline was beaten on average, not consistently. Three-game mean MAE22.5191 vs25.5076 yards across262cases;144lower errors,5ties,113higher errors. Later134-case diagnostic:66lower,4ties,64higher. Same-game/player dependence and1,264insufficient-history exclusions remain important. These are not wagering win rates or independent unseen trials.

## Next useful test

Bring the four intervening completed college games into the HISTORY only, with exact receipts; never grade them as post-freeze holdouts. Freeze explicit candidate calculations before each next eligible game, preserve their source cutoff and original release-time uncertainty, then join verified final player rows and run this unchanged H1/H2/H3 scorer. Record every absent/unknown appearance as ungradable and all losses. Role/volume causality still requires timestamped snaps/routes/availability that the current pack lacks. Keep all NFL2025+ holdouts sealed.

No extra worker job was queued on the final run: a new queued job could outlive the finite series and there is no justified need to retry either failed branch. Local reference code is research tooling; it has not been deployed to SHOTIME.

## Reproduce local verification

The standalone code copies here retain their provenance from audit_run3. Put the unchanged parent COLLEGE_PATTERN_PACK.json next to this directory, then run:

```sh
python3 run_isolated.py
```

The launcher preloads only reviewed source, source pack and LATER_INPUT.json, installs kernel seccomp rules and executes the tests/audit. Original source SHA25605e0b40e3a7446338d93065ffa7dd831de620768df0c1731ed9f294c17ff989d. AUDIT_RESULTS.json contains all76candidate calculations, no eligible outcomes, exclusions and schedule provenance. VALIDATION.log records the actual eight test results. The collector is separate network-enabled primary-authored code that fetches public schedules; it is never executed inside the generated-code sandbox.
