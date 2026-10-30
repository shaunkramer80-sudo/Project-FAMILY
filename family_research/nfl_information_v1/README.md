# FAMILY — NFL information and mismatch research

SHAUN's instruction: learn player movements, advanced usage and matchup signals,
then find a measurable advantage before the market catches up. Start with real
information. A receiver clearing25 yards does not imply75 yards or two touchdowns.
Estimate those different events separately and keep uncertainty visible.

## Acquired and measured

Ten source files, **106,069 rows**:11,250 player-stat rows,2,732 NextGen rows and
92,087 participation rows, from the **2023–2024 development seasons only**.
The32 team cards are historical reference, not today's lineups. Full raw files
are preserved separately; hashes and exact URLs are in source_receipts.json.

The2024 NextGen provider files contain only16 rows including season summaries.
That is partial coverage, not a full season. Missing metrics remain UNKNOWN.
Participation gives formation, personnel, coverage, pressure and primary-target
route labels. It does not provide all-player route counts or continuous player
tracking. It is released after the postseason; do not pretend it was available
before historical games. Attribution: **FTN Data via nflverse**, CC-BY-SA4.0.

## Actual first diagnostic

An additive receiving-yardage challenger uses prior workload, target change, air
yards, team targets and opponent position production. Train2023:1,376 cases;
reused2024 diagnostic:1,348 cases. Baseline MAE21.3419 yards; challenger21.1577,
an improvement of0.1842 yards (about0.86%). This small descriptive result has no
independent significance or priced-value validation. It does not replace FAMILY's
older models. Complete masks, coefficients and limitations: model_diagnostic.json.

## What FAMILY should work on

1. Opportunity first: snaps/dropbacks/routes, target and carry shares, role changes,
   teammate absences and team pace. An injury is a signal to investigate workload,
   never an automatic transfer of all missing touches to one backup.
2. Matchup second: opponent personnel and coverage, pressure vs protection, route
   fit, depth of target, defensive alignment and field position. Compare like
   roles and opponents; raw defensive rankings can reflect schedule strength.
3. Efficiency third: catches per target, yards per catch, YAC, rushing success and
   explosive-play tails. Regress small samples; separate opportunity from skill.
4. Price last: exact player, market, threshold, direction, book, time and settlement
   rules. Compare a validated event probability to that quote. No quote means
   value is UNKNOWN. No calibrated forecast means a numerical EV is conditional.
5. Preserve every miss, rejected row and failed hypothesis. Freeze each next test
   before scoring, compare on the same eligible cases, and show coverage alongside
   accuracy. Do not sell a selected hot streak as a general predictive system.

Read DATA_BRIEF.md, FEATURE_REGISTRY.json, PROTOCOL.md and SOURCE_GUIDE.md first.
Existing main app, original Formula Vault and research branch remain preserved.
Raw player-history and exclusion tables stay outside Git; public derived summaries
and reproducible source code are stored here. This is not a current betting sheet.

## Reproduce

```bash
python family_research/nfl_information_v1/acquire_sources.py --raw-dir runtime/nfl/raw --include-participation
python family_research/nfl_information_v1/build_pack.py --raw-dir runtime/nfl/raw --output runtime/nfl/pack
python -m unittest discover -s family_research/nfl_information_v1/tests -v
```

No paid feeds or model calls are used by these commands. They fetch only the
declared season files. New provider revisions create different source hashes;
use the preserved original bytes for an exact replay. The existing RunPod still
bills while running; these data tools do not control its power state.

## Checked opportunity arithmetic

opportunity_projection.py implements expected receiving production from supplied
routes, target rate, catch rate and yards per catch; a clearly labelled Poisson
at-least-one benchmark; and quote EV with pushes. Missing inputs stay None.
The primary assistant wrote this helper and its five fixed acceptance checks
pass (19 feature/helper tests total). Two worker code attempts failed before
publication; they remain in the receipt history, not disguised as successes.
The next worker job is a bounded source and hypothesis review.
