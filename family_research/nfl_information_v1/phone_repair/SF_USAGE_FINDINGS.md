# 49ers — completed historical usage check

Analyzed 46 eligible player-games from the existing 2023/2024 development data. This is a historical exploratory result, not a current roster report or betting recommendation.

Rule fixed for this inspection: the last three games averaged at least one more target per game than the preceding three, while average receiving yards did not rise. Require an observed player row in all six preceding team games; use only prior games to flag the next game.

| Player / next game | Targets before → recent | Yards before → recent | Actual next-game yards |
|---|---:|---:|---:|
| Christian McCaffrey — 2023 W13 vs PHI | 4.33 → 7.00 | 41.33 → 32.33 | 40 |
| Deebo Samuel Sr. — 2023 W17 vs WAS | 5.67 → 9.33 | 86.00 → 81.33 | 37 |
| Deebo Samuel Sr. — 2023 W18 vs LA | 7.33 → 8.33 | 114.67 → 44.00 | 21 |
| Brandon Aiyuk — 2023 W16 vs BAL | 4.33 → 7.00 | 87.00 → 69.67 | 113 |
| Jauan Jennings — 2024 W18 vs ARI | 6.67 → 8.33 | 62.00 → 49.67 | 52 |

**Finding:** Five cases matched. Only two of the five next-game yardage outcomes exceeded their six-game average. The simple workload-rise rule does not establish a reliable breakout signal. Aiyuk W16 was a positive example; Deebo W17/W18 were counterexamples. No threshold tuning or profit claim is made.

**Missing:** The captured player-stat files contain no snap counts, all-player route counts or first-quarter targets. Those CSV columns are blank, not zero. FTN on-field participation also contains special-team plays, so counting all its rows as offensive snaps would be wrong. No current injury/role verification or visual film analysis was done.

**Files:** SF_USAGE_TREND_2023_2024.csv contains every one of the 46 eligible cases, not only the five selected examples. Source files and hashes: family_research/nfl_information_v1/source_receipts.json. The existing original exclusions are retained; strict six-game continuity drops injured/missing players and limits generalization. Seasons 2025+ remain unopened.
