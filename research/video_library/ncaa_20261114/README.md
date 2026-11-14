# NCAA player and film batch — 14NOV2026

Target: Saturday 14 November 2026, America/Los_Angeles. Acquisition cutoff is recorded in `SCOPE.json`. Six matchups: Duke–Miami, Alabama–Vanderbilt, Tennessee–Texas A&M, Missouri–Georgia, Michigan–Oregon, Texas–LSU.

## Completed

- All 56 FBS scheduled games mapped. The initial scoreboard request returned only 25; an explicit limit recovered the full feed. The Ole Miss–Oklahoma date was corrected to Saturday at 1:15 PM PT using both schools, retaining the original feed hash and correction evidence.
- 12 current-season rosters captured (1,398 entries), not inferred from older film. `ROSTER_IDENTITIES.json` retains names, IDs and positions; presence is not availability clearance.
- 48 player cards describe recent recorded participation. A dual-threat QB cannot take the RB slot. 21 distinct completed-game summaries support the cards.
- 93 full-name-matched play clips cataloged; 24 selected and visually inspected in three groups of eight. 16 full source files were acquired; eight initial 40-MB-cap failures were recovered as 0–16-second transcoded windows. Original-file and derived-window hash scopes are explicit.
- Actual observations registered in 15 completed-event film cases. The first reviewer label is ASSISTANT_VISUAL_SAMPLE; only that submission is sealed. SECOND_REVIEW_PENDING has no notes or approval. Reviewer labels are not human identity or independent validation.
- Batch receipt appended to the existing GENESIS store and read back exactly. No original historical workers, current-game simulations, EDGE or RED TEAM predictions were rerun by this film task.

## Evidence limits

Frames were sampled at roughly two-second intervals in the first 16 seconds, not watched as continuous full clips. Transcoded window offsets are approximate. Game clocks are broadcast readings. `event_ended_at` in the workbench is an upper bound: the games were marked final by acquisition time, not a fabricated exact final-whistle time.

The clips overwhelmingly show touchdowns; three concern turnovers. This is highlight bias, not a representative success/failure sample. Source captions, current roster matches and direct visual observations have separate roles. We do not infer hidden assignments, motivation, health, causation, calibrated probabilities or recurring patterns.

One player-card source stat line is internally inconsistent: Mark Fletcher Jr. is listed with one catch for six yards and a longest gain of four in event 401858291. `STAT_FLAGS.json` preserves it for verification. No number was silently fixed. Current injuries, confirmed starters and expected workload are not independently verified.

## Files

`SLATE.json` — complete FBS schedule with source/date correction.
`SCOPE.json` — fixed 12-team scope and cutoff.
`ROSTER_IDENTITIES.json`, `PLAYER_CARDS.json`, `STAT_FLAGS.json` — descriptive player evidence.
`CANDIDATES.json` — source URLs, roster bindings and actual review status.
`OBSERVATIONS.json` — original visible-action notes, lessons to test and limits.
`CAPTURE_RECEIPTS.json`, `SOURCE_FILE_HASHES.json` — source/window provenance and retained failed-attempt context.
`REVIEW_CASES.json`, `REVIEW_STORE_EXPORT.json` — source-bound workbench records; second review pending.
`BATCH_RECEIPT.json` — execution scope and next request.

Source video bytes and screenshots are not redistributed in the repository. Reacquire public source media or provide lawfully held footage and match hashes before resuming those frozen cases. Derived windows require the recorded acquisition recipe; their hashes are not original-source hashes. A source may move or disappear.

## Next build

Review failed plays and complete drives for these teams, compare matched score/clock situations, verify game-day availability from primary reports, resolve the flagged stat line, and obtain an independent review. Keep observations separate from hypotheses. Never backfill yesterday’s forecasts or claim that a sampled highlight proves tomorrow’s outcome.

Render the portable report with:
`python scripts/render_film_library.py --output runtime/PROJECT_FAMILY_FILM_LIBRARY.html`

Protected NFL 2025+, S22/2020 composite and Minnesota–Purdue remain closed. No calendar sync, paid acquisition, message, wager or other commitment was executed.
