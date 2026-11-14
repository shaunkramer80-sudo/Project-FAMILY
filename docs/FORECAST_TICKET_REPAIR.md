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

## Frozen forecast and result lifecycle

`forecast-run` executes the baseline and preserves its full input, output,
source reference and hashes in an append-only SQLite event log. It cannot create
a new pregame forecast after kickoff or use future history. Reusing the same ID
is idempotent only when inputs match; a changed forecast needs a new ID. Each run
is graded separately so that rerunning a game cannot pad the overall record.
The local hash chain detects modification; it is not external custody or proof
that the original source was factually correct.

```bash
python -m family forecast-run --run nba-day-v1 --file forecast-input.json --source source-ledger.json --store runtime/forecasts
python -m family forecast-refresh --run nba-day-v1 --store runtime/forecasts
python -m family forecast-status --run nba-day-v1 --store runtime/forecasts
python -m family serve --forecasts runtime/forecasts --tickets runtime/tickets
```

The bounded result collector uses ESPN summary endpoints for numeric event IDs.
It checks event identity, home/away team IDs, source start time and final scores,
and retains source bytes by SHA-256. Pending games and download errors are not
losses. A changed final requires an explicit correction reference and reason;
the earlier observation remains in the log. Tied finals are unsupported and
remain ungraded. Refresh runs only on command; there is no scheduled worker.
`/forecasts` and `/api/forecasts` expose the experimental tracker locally.

## Explicit selections only

`forecast-board` freezes analyst decisions separately from model forecasts:

```bash
python -m family forecast-board --run nba-day-v1 --board picks-v1 --file selections.json --source analyst-notes.json --output runtime/board.html --store runtime/forecasts
```

The input is an array of `event_id`, `side` (`home` or `away`), `american_odds`,
`quoted_at`, `quote_source`, `reason` and `risk`. A board cannot add games after
kickoff or overwrite its original decisions. Prices must honor the standing
-700 maximum favorite price. The renderer shows only those explicit selections,
in Pacific time, with adjacent supporting and opposing cases; no HOLD/SKIP/PASS
filler. A selection may disagree with the model and is graded on its actual side.
This is a simple local HTML view, not a replacement approved artwork template.
It does not verify personnel, automatically approve bets or establish an edge.

## A 2x target is a payout constraint

```bash
python -m family parlay-search --run nba-day-v1 --file offers.json --decision-at 2026-11-14T18:00:00Z --minimum-return 2 --max-legs 2 --store runtime/forecasts
python -m family parlay-freeze --run nba-day-v1 --comparison double-v1 --file offers.json --minimum-return 2 --max-legs 2 --store runtime/forecasts
python -m family parlay-status --comparison double-v1 --store runtime/forecasts
```

Offers are an array of `event_id`, `side`, `book`, integer `american_odds`,
offset-aware `quoted_at` and `source`. They are supplied evidence, not a live
Circa quote feed. The comparator uses model winners on either side, rejects
started games, stale quotes (60-minute policy), unseen teams and prices beyond
-700, and prevents same-game and cross-book combinations. At most three legs
are supported; two is the default. It never forces a candidate to fill a count.

1U to 2U means 2U **total return**, or +1U net if it wins and -1U if it loses.
Products of individual prices are indicative arithmetic; the actual combined
book offer must be obtained. Joint probability and EV remain unknown by default.
`--independence-scenario` explicitly enables a hypothetical product of model
probabilities, labeled as assumed and unvalidated. Dependence bounds remain
available. Ranking favors the higher scenario probability within the payout
target, but negative or unknown EV is never relabeled as an edge.

`parlay-freeze` preserves candidate comparisons before kickoff; `parlay-status`
tracks their paper outcomes using the frozen run. Candidates overlap, so they
must not be counted as independent actual tickets. Real receipts, actual book
settlement and confirmed cash remain in the separate ticket ledger. No stakes
are sized or changed and no wager is transmitted.

## Remaining boundary
This repairs a reproducible execution/evaluation path. It does not establish a
profitable edge, certify winner probabilities, authorize wagers, or deploy a
public service. Existing independent release controls remain unchanged.
