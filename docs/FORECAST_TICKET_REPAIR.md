# Forecast and ticket repair — 13 November 2026

## Concrete problem
The current main CLI stores evidence but cannot run the separate research-branch
forecast/value/ticket tooling. Daily manual boards can therefore be mistaken for
model output. Leg-level hit counts also do not show how whole tickets performed.

## Changes
- Add a standard-library team-margin ridge baseline and chronological replay.
  Every evaluation day uses strictly earlier New York calendar days; all games
  on the same day are predicted before any result from that day is admitted.
- Estimate home win frequency using only earlier out-of-sample margin residuals.
  Return unknown until 20 residuals exist; finite-sample smoothing avoids 0/100%.
- Emit the model implementation hash, input hash, training cutoff, sample counts,
  both team probabilities and winner. Odds never enter the rating fit. Unknown
  teams and missing personnel assessment remain visible.
- Bring the existing signal-value, parlay-value and append-only ticket storage
  from codex/clint-ops-01 into the main-based development branch. Original files
  are preserved separately by Git history and recorded source hashes.
- Add whole-ticket sport-result, cash-settlement and overlap reporting. A known
  losing leg resolves an ordinary parlay's sport result even while other games
  remain open; it does not invent a sportsbook cash payment.

## Fixed development protocol
Before the first new replay, freeze these assumptions: minimum 60 prior games,
team ridge penalty 10, home advantage prior 3 with penalty 10, minimum 20 earlier
out-of-sample residuals. Do not search parameters against the evaluation results.
Compare predicted winners with always-home and paired Brier with the prior-history
home-win-rate baseline. Include every eligible game and retain warm-up exclusions.

Any run on the previously inspected 2026 NBA ledger is RETROSPECTIVE DEVELOPMENT,
not an untouched validation set. The model omits lineup, fatigue, matchup tracking
and injury effects. The calendar-day availability assumption is not a verified
historical publication clock. No historical prices means no historical ROI test.
The original experimental rest/absence-coefficient model is not overwritten.

## Commands
    python -m family game-backtest --file games.json
    python -m family game-forecast --file forecast-input.json --as-of 2026-11-13T23:00:00Z
    python -m family ticket-import --file receipts.json --store runtime/tickets
    python -m family ticket-observe --store runtime/tickets --ticket ID --leg 1 --status LOST --source SOURCE --observed-at ISO_TIME
    python -m family ticket-audit --store runtime/tickets
    python -m family parlay-value --file scenario.json
    python -m family signal-value --file signal.json --train-season 2023 --test-season 2024
    python -m family serve --tickets runtime/tickets

The input declares 'league' (NBA, NFL or CFB) and has 'games' and 'events' arrays.
Only the NBA baseline has a development replay in this change. Other leagues
require their own data and evaluation; a supported input tag is not validation.
Mixed leagues are rejected. Game fields:
'id', offset-aware 'date', 'home', 'away', 'home_points', 'away_points', optional
boolean 'neutral'. Event fields omit outcomes. The model does not mix leagues:
supply one explicitly chosen league per invocation. The ticket page is local at
/tickets, with the complete audit in /api/tickets. It is not a live sportsbook.

## Remaining boundary
This repairs a reproducible execution/evaluation path. It does not establish a
profitable edge, certify winner probabilities, authorize wagers, or deploy a
public service. Existing independent release controls remain unchanged.
