# Source guide — checked October29,2026 (America/Chicago)

- nflverse weekly player statistics: https://github.com/nflverse/nflverse-data/releases/tag/player_stats
  Acquisition uses player_stats_2023.csv.gz and player_stats_2024.csv.gz only.
  This is an open-data distribution, not proof of a real-time official feed.
- NFL Next Gen Stats definitions: https://nextgenstats.nfl.com/glossary
  Readable provider dictionary: https://nflreadr.nflverse.com/articles/dictionary_nextgen_stats.html
  Source copies: https://github.com/nflverse/nflverse-data/releases/tag/nextgen_stats
  IDs are GSIS; week0 is a season aggregate and is excluded from lagged features.
  Captured2024 subset has very limited coverage. Targeted separation is measured
  around the catch/incompletion, not proof a receiver beat every route or defender.
- FTN participation via nflverse: https://nflreadr.nflverse.com/reference/load_participation.html
  Dictionary: https://nflreadr.nflverse.com/articles/dictionary_participation.html
  Files: https://github.com/nflverse/nflverse-data/releases/tag/pbp_participation
  This data is published after the postseason. Primary-target route labels and
  player presence cannot be converted into all-player routes run. Aggregate
  counts include plays of different types; pressure percentages require a
  matched valid dropback denominator before use.
- Provider refresh/coverage documentation:
  https://nflreadr.nflverse.com/articles/nflverse_data_schedule.html
  Documentation of a refresh schedule does not prove our captured file is fresh
  or complete. Our own source_receipts.json and coverage.json govern that claim.

## Next information to acquire prospectively

Official team injury reports, dated transactions, depth/role statements, weather
near kickoff and exact current book quotes must each retain event ID, player ID,
published_at, captured_at, known_before and conflicts. Never manufacture a source
publication time from a file download time. A source outside our accessible data
remains a named gap. No new paid subscription has been purchased or promised.

Full-field XY tracking, all routes and high-quality live coverage splits are
not included here. They may require separate licensed data. Do not advertise
those capabilities from these public files.

## Data attribution

Participation source and derived participation summaries: FTN Data via nflverse,
Creative Commons Attribution-ShareAlike4.0:
https://creativecommons.org/licenses/by-sa/4.0/
Player stats and NextGen source attribution remain attached to their nflverse
release URLs and to NFL NextGen Stats; no claim of proprietary ownership is made.
The source files are preserved byte-exactly outside Git with SHA256 receipts.
