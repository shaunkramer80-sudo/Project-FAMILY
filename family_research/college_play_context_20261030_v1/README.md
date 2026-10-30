# College football pattern input expansion — Oct 30, 2026

Current-season completed history for Baylor, UCF, Tulane, Charlotte, Kent State, Sacramento State, Harvard and Dartmouth. The pack adds play context and player-category boxscores, not a trained forecasting model.

Read COLLEGE_PATTERN_PACK.json first. It contains exact measured coverage, structured player-category game rows and quarter/offense aggregates. Raw plays and hash-addressed responses are preserved in the accompanying Library archive. The collector is reproducible using standard Python, with no model or paid-data API calls.

Critical distinctions:
- The 9,897 play records include kickoffs, penalties and other non-scrimmage events. Pass/rush categories use provider labels; do not call all records offensive snaps.
- Play records have no structured participant list. Player boxscores are separate, full-game records; do not infer per-play targets, routes or defensive assignments from them.
- College routes, player tracking and actual coverage assignments were not provided. Missing remains unknown.
- Scores after each play are outcomes, not pre-play score features. Shift or reconstruct state before modeling.
- Historical game dates are not data-release timestamps. Do not claim original-time backtesting from these retrieval timestamps.
- Quarter context may help test game scripts; it does not restrict the COA to first-quarter or first-half wagers.
- Separate overtime (43 records) from regulation where appropriate. Preserve all low-output games.
- The 2023–24 NFL development pack and protected NFL holdouts are untouched. Do not pool NFL/college without an explicit validated method.

Next: join player workload/availability to these histories, declare a chronological evaluation and simple baseline, then test whether proposed patterns improve later-game predictions. Do not train to the final test segment or fabricate confidence. Remote SHOTIME ingestion and a calibrated college player-prop model have not been verified by this data collection.
