# NFL Predictive Insight Research Report

## 1. Data Acquired vs. Missing

| Category | Acquired (2023‑24) | Missing / Unavailable |
|----------|--------------------|-----------------------|
| Player‑level stats | 11,250 rows of weekly receiving/carry counts, targets, yards, catch rate, YAC, ADOT, etc. | Route‑level counts, snap‑by‑snap participation, live pre‑game timestamps, injury status, live play‑by‑play, full tracking data, weather, travel, and live odds.
| Team‑level context | 2,732 Next‑Gen rows, 92,087 participation rows, team six‑game receiving yards, targets, opponent six‑game position receiving yards allowed. | Red‑zone opportunity, play‑type breakdowns, formation personnel, alignment matchup, pressure protection, weather/rest/travel, live pre‑game clock data.
| Matchup / coverage | Participation counts for man/zone, defensive position yards (schedule‑confounded proxy). | Full route‑coverage fit, alignment matchup, pressure‑protection denominator, formation personnel frequencies, weather‑rest‑travel.
| Probability & value | Five‑band baseline, Poisson/negative‑binomial count distributions, calibration metrics (Brier, log loss). | No calibrated touchdown probability, no live odds, no profitable edge calculation.

The diagnostic model uses only the above‑acquired features; all missing data are explicitly flagged as **UNKNOWN**.

## 2. Five Ranked Testable Mismatch Hypotheses

| Rank | Hypothesis | Mechanism | Required Source / Denominator | Pregame Timing Rule | Target Outcome | Baseline | Evaluation Metric | Falsification Condition |
|------|------------|-----------|------------------------------|---------------------|----------------|----------|-------------------|------------------------|
| 1 | **Target Share Boost** – Players whose target share rises >10% over the last 3 weeks will exceed baseline receiving yards by ≥5 yards. | Increased offensive focus leads to more opportunities. | `target_share` (player targets / team targets) – weekly stats. | Must be calculated from the last 3 weeks before the game. | +5 yards over baseline. | Baseline MAE 21.34 yards. | MAE reduction, t‑test on residuals. | If any player with >10% share increase has residual ≤0, hypothesis falsified. |
| 2 | **Catch‑Rate Efficiency** – Players with catch‑rate >0.75 will have yards per target >1.2× baseline. | High catch skill translates to more yardage. | `catch_rate` (receptions / targets). | Calculated from all prior weeks. | 20% increase in YPT. | Baseline YPT 13.5 yards. | Relative improvement in YPT, R². | If any player with catch‑rate >0.75 has YPT ≤ baseline, falsified. |
| 3 | **Red‑Zone Opportunity** – Players with ≥3 red‑zone targets in the last 6 games will average ≥15 yards per red‑zone target. | Red‑zone play yields higher yardage. | `red_zone_opportunity` (targets inside 20/10/5) – requires play‑by‑play, not yet acquired. | Must be computed from the last 6 games. | 15 yards per red‑zone target. | Baseline 10 yards. | Mean yards per red‑zone target, confidence interval. | If any qualifying player averages <15 yards, falsified. |
| 4 | **Man‑Zone Mix Advantage** – Players facing a man‑zone mix >0.6 (eligible coverage snaps by type / matched coverage snaps) will have YAC > baseline by ≥3 yards. | Man‑zone coverage easier to exploit. | `man_zone_mix` – participation counts, retrospective only. | Must be available for the last 6 games. | +3 yards YAC. | Baseline YAC 5.0 yards. | MAE on YAC, t‑test. | If any player with mix >0.6 has YAC ≤ baseline, falsified. |
| 5 | **Pressure‑Protection Effect** – Players whose teams generate >2 pressures per game will see a 10% drop in yards per target. | Defensive pressure reduces yardage. | `pressure_protection` – participation indicators, denominator join missing. | Must be computed from the last 6 games. | 10% decrease in YPT. | Baseline YPT 13.5 yards. | Percentage change in YPT, regression. | If any qualifying player shows >10% increase, falsified. |

All five hypotheses are **untested**; they are presented as potential mechanisms to explore once the missing data become available.

## 3. Why 25+ Yards Is Not a Claim of 75 Yards or 2 Touchdowns

The diagnostic model reports a **0.184‑yard MAE gain** over the baseline. This is a *mean‑absolute‑error* improvement, not a probability of exceeding any yardage threshold. A 25‑yard prediction would require a calibrated probability distribution and a separate model for touchdown likelihood. The current data and model do **not** provide either, so asserting that a player will gain 25+ yards, 75+ yards, or score two touchdowns would be unsupported and misleading.

## 4. Next Acquisition Priorities (Existing / Free Sources First)

1. **Route‑level participation** – obtain player‑route counts to compute `route_participation` and `targets_per_route`.
2. **Snap‑by‑snap participation** – acquire `snap_share` to measure offensive involvement.
3. **Red‑zone play‑by‑play** – extract inside‑20/10/5 target counts for `red_zone_opportunity`.
4. **Man‑zone mix & pressure protection** – join participation with defensive coverage data to fill `man_zone_mix` and `pressure_protection` denominators.
5. **Alignment & formation personnel** – map player positions to defensive alignments for `alignment_matchup` and `formation_personnel`.
6. **Live pre‑game clock & injury status** – integrate real‑time data to enforce the pre‑game timing rule.

These steps use only publicly available, free datasets (e.g., NFL play‑by‑play, Pro Football Reference, Next‑Gen Stats) and respect the protocol’s restrictions on data timing and scope.

---

**Note:** The 0.184‑yard MAE gain is reported as a diagnostic improvement. No claim of profitability, calibration, or live prediction is made. All hypotheses remain untested pending data acquisition.
