# PROJECT FAMILY — Historical Mining Runtime

The private repository connects the engineering foundation to preserved FAMILY research code. `family mine` reproduces the four-sport study offline, calculates all declared workload associations with date-block uncertainty, and imports the result through the current append-only GENESIS Repository.

## Run

Python 3.12 and the preserved checkpoint are required:

```bash
python -m pip install -r requirements-research.txt
python -m family mine --archive FAMILY_FOUR_SPORT_BACKWARD_03.zip --output-root runtime/mining --store runtime/genesis
```

The source checkpoint is retained in ChatGPT Library as FAMILY_FOUR_SPORT_BACKWARD_03.zip (libfile_3797b7021ab88191bb14224255f70ba5). Its SHA-256 is pinned in family/mining.py. Raw data, private account records and media files stay out of GitHub. Every execution gets a new runtime directory; original frozen workers, forecasts, losses and missing records remain intact. Replay network access is disabled.

Repeated import of a preserved result is duplicate-safe:

```bash
python -m family mining-import --report reports/FL01_HISTORICAL_MINING.json --store runtime/genesis
```

## Actual execution

- 7,369 NFL/NBA/NHL/NCAA-FBS historical games; 610 exact sealed packet/worker reproductions.
- 491,187 observed threshold rows; 47,703 missing candidate/stat appearances retained separately.
- All 21 original workload associations and their misses retained. All have a positive direction in both original periods; 18 have positive unadjusted date-block intervals in both periods.
- Original failed methods retained: workload scaling did not improve player methods. Small turnover/CFB-strength point changes retain intervals spanning no improvement.
- Actual Repository exact readback and repeated-import proof; earlier reports remain preserved.
- 727/727 eligible NFL identities linked by exact GSIS ID to public college identity metadata. College career performance tables are not acquired.
- The supplied 23.1-second recording was hashed and sampled at six exact offsets. Audio measured -91 dB. No new transcription or semantic film review claimed.

These are already inspected retrospective records. Original prior-stat timing uses a next-calendar-day/noon assumption rather than authenticated publication receipts. Historical prices are absent. Counts and intervals describe historical associations, not current player probabilities, causal effects, priced value or ROI. Exact results and failures are in reports/.

## Media

```bash
python -m family media --file authorized_clip.mp4 --kind video --source original-source-id --frames 0 4 8 --output-root runtime/media --store runtime/genesis
```

The current FilmDesk.frames and Repository are unmodified. Actual metadata, offsets and hashes are preserved. VTT/SRT captions retain their local media clock. Scans, microfilm and microfiche can be registered as source bytes; OCR or audio understanding is never invented. Event/source-clock bindings remain unknown until supported.

## Checks

```bash
python -m unittest discover -s tests -v
```

46 local focused checks cover foundation, source/network/timing guards, duplicate-safe storage, caption handling, exact-ID joining and source pins. Separately, 133 preserved FL03–FL07 software checks pass through compatibility/. Their fixtures are synthetic, not real forecasts, offers or named-person reviews. The source-only export runs 46 focused checks with one explicit skip for unavailable private model payloads, plus all 133 compatibility checks.

The complete preserved FL07 suite now passes: **908 tests, zero failures or errors**, reproduced against the unchanged current core. The missing original B23 NBA model and historical renderer/validation hook were recovered by exact hashes. A fresh source copy started with no private model directories; the recovery command restored all five pinned models and again passed all 908 tests. No assertion, frozen formula or approved design changed. Six new recovery guard tests bring focused local checks to 46. Source-only CI explicitly skips one unavailable private-model dependency check.

```bash
python -m family legacy-check --models-archive FAMILY_FL07_CANONICAL_HANDOFF_RUN_01.zip --renderer-archive FAMILY_FL16_PORTABLE_REPLAY_01.zip --output-root runtime/compatibility
```

This command uses already-authorized local checkpoints, preserves changed existing files rather than overwriting them, creates a fresh test workspace, retains complete logs and emits a hash-linked receipt. It does not download, upload, retrain, merge or publish artwork. The two archives remain in the existing checkpoint collection; their exact identities/hashes and actual execution are in reports/DEPENDENCY_REPAIR01.json. Historical FL15 renderer code is a test dependency, not a replacement for the current approved design.

Earlier failed runs remain preserved in private diagnostics; aggregate counts remain in reports/MIGRATION_RECEIPT.json. The newer 1,960-test suite is NOTRUN. Passing these software tests does not establish prediction accuracy or production deployment. The current 157 Python core modules remain byte-identical to their recovered source. Frozen model payloads and full diagnostic logs remain excluded from the GitHub tree after automatic approval review blocked their upload; original local payloads and verification pins remain intact. Earlier CFB/NBA blob objects are unreferenced by the published tree.

## Ticket Command — saved slips and result history

The local app now includes `/tickets`: an Army-style board with separate Main
tickets and Moonshot filters, exact accepted lines, source timestamps and
append-only observation history. Import the existing saved portfolio with
`python -m family ticket-import --file /path/to/portfolio.json`, then run
`python -m family serve`. Read [the guide](docs/TICKET_COMMAND.md) before entering
settlements. No sportsbook or live-result feed is connected; a page refresh
only reloads saved observations. Private receipt data stays outside Git.

Assess dated injury and role declarations against the exact saved legs with
`python -m family ticket-evidence --file /path/to/evidence.json --decision-at 2026-10-20T12:00:00-04:00`.
The offline [evidence contract](docs/TICKET_EVIDENCE.md) rejects mismatched IDs,
changed accepted lines, missing publication clocks, stale or late evidence, and
unresolved conflicts. It preserves missing coverage and always retains release
HOLD. This is source-declaration validation, not source authentication or a live feed.

`python -m family ticket-bind` links one saved player leg to captured ESPN
scoreboard and roster bytes after checking the source hashes, exact IDs,
opponent, venue direction and time. Read the [binding guide](docs/TICKET_BINDING.md).
A resolved identity is separate from evidence admission: unknown publication
clocks, implicit ticket dates and medical availability remain explicit holds.

`python -m family ticket-batch --targets /path/to/targets.json --decision-at 2026-10-20T16:28:00Z`
runs the same checks across explicit targets while retaining every saved leg,
including failures and untargeted rows. The [bulk guide](docs/TICKET_BATCH.md)
explains shared-player/source groups and the separate leg and attempt counts.

## Runtime boundary

The foundation dashboard remains localhost-only. No authenticated phone-hosted service is deployed. FORTRESS HOLD and VAULT NO PROMOTION remain. Organizational names are responsibilities, not independently executing people. JONNY is alongside VERNON in ORACLE; JO/JERRY are RED TEAM. Current commander corrections and canonical handoff govern over historical registry snapshots.

Protected NFL 2025+, S22/2020 composite and Minnesota–Purdue holdouts stay sealed. MLB/WNBA/college player props remain excluded. No wagers, transfers, purchases, outreach or new automation.

## Measure signal improvement and scenario value

`python -m family signal-value --file synthetic_signal.json --train-season 2023 --test-season 2024`
compares a training-season baseline and group signal on identical later-season
cases. [Signal Value](docs/SIGNAL_VALUE.md) documents the JSON array, paired
Brier/log-loss improvement, retained missing cases and fixed-fit cluster
intervals. Small positive gains can be measured even when accuracy is unchanged;
their uncertainty and source timing still matter. Role-outcome probabilities
do not become ticket-leg probabilities.

`python -m family parlay-value --file synthetic_parlay.json` calculates
assumption-dependent value or unknown-dependence bounds from supplied exact-leg
probabilities and a total decimal quote. [Parlay Value](docs/PARLAY_VALUE.md)
includes a clearly synthetic example and the formula `stake * (p_joint * odds - 1)`.
Neither command fetches prices, reads protected archives, changes tickets or
overrides release controls. Both output JSON to stdout and retain `HOLD`.
