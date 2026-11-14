# Run PROJECT FAMILY — restored research execution

The [film review workbench](docs/FILM_REVIEW.md) now provides timecoded,
source-bound observations, separate reviewer views, sealed submissions and a
mobile-readable disagreement report. Try `python -m family film-review demo --output-root runtime/film-demo-01`.
The demo is synthetic; no actual footage
review or model improvement is claimed.

`python -m family run --archive /absolute/path/FAMILY_FOUR_SPORT_BACKWARD_03.zip`

This executes the preserved historical workers, original EDGE discovery, original
RED TEAM checks and persistent learning, with verified stage artifacts and an
exhaustive person/system footer. Read [the execution contract](docs/RUN_PROJECT_FAMILY.md).
The original 157-module research source is restored alongside the later forecast
and ticket tools. Historical execution is separate from a current-slate prediction
or evidence of betting accuracy. No named person is marked as having reviewed a
run solely because software assigned to that role exists.

# Forecast and ticket execution repair

The development branch connects reproducible team-game forecasts, chronological
evaluation, and whole-ticket results to the CLI and local dashboard. See
[the repair and its limits](docs/FORECAST_TICKET_REPAIR.md). The new baseline is
experimental; it is not the legacy ORACLE and has no established betting edge.

Forecast runs can now be frozen before kickoff, refreshed from source-bound
results and graded without changing the original predictions. Explicit analyst
selections have their own board. A separate comparison searches one-, two- and
three-leg moneyline scenarios for a target such as **1U to 2U total return**;
meeting that payout target does not establish an edge or place a wager.

Run `python -m family --help` to see forecast, backtest, ticket and value commands.
The existing research packs and original release controls remain intact.

# College pattern-information expansion — Oct 30, 2026

[Read the college data pack](family_research/college_play_context_20261030_v1/README.md) · [Structured pattern inputs](family_research/college_play_context_20261030_v1/COLLEGE_PATTERN_PACK.json)

56 completed college games, 9,897 unique play records, and 1,706 passing/rushing/receiving player-category rows are now retained. Quarter/field-position context is available; routes, individual coverage and calibrated forecasting remain unresolved. This makes data available to repository consumers; it does not claim the remote AI loaded it or learned new model weights. Raw responses and hashes: [saved source archive](https://chatgpt.com/library?file_id=libfile_96f2e12ded9c8191a2b348de80a1b0fd&account_id=personal).

---

# Current phone AI and NFL research

[Open FAMILY](https://l21ah9yj21o9in-8080.proxy.runpod.net/) · [Background worker](family_worker/README.md) · [NFL information and mismatch research](family_research/nfl_information_v1/README.md)

The NFL pack adds 106,069 historical source records, 32 team reference cards,
36 declared feature/formula definitions and an actual bounded development test.
Current lineup/price inputs and a validated profitable edge remain unestablished.

---

# Original PROJECT FAMILY Engineering Foundation v0.1

**Status:** Runnable local prototype, **RESEARCH_ONLY**. FORTRESS **HOLD**. VAULT **NO PROMOTION**.

The original foundation below did not place bets or make forecasts. The new
development commands above add experimental forecasts and reuse selected
research utilities; they do not deploy or authorize wagers. Original source
evidence and the separate legacy research branch remain preserved.

## Start (Python 3.10+)

```bash
python -m family init
python -m family status
python -m unittest discover -s tests -v
python -m family serve
```

Open `http://127.0.0.1:8765` **on the same computer** running the server. The dashboard is mobile-width but not remotely deployed. A public iPhone URL needs a separately authenticated hosting setup; **do not** expose this unauthenticated local server to the internet.

## Add a record

```bash
python -m family evidence --source 'record:original' --description 'Original time-stamped observation'
python -m family claim --text 'Hypothesis awaiting verification' --class ASSUMPTION
python -m family verify
```

For a source file on disk, add `--file /path/to/source` to record the byte-level SHA-256 (not proof of factual accuracy). Observed time must be offset-aware, e.g. `2026-10-19T17:00:00-04:00`.

A `FACT` classification requires a reference to an existing evidence sequence: `--class FACT --evidence 1`. Both the fact claim and evidence remain **UNVERIFIED** until independent source review. Classification is **not** approval.

## What works now

- Standard-library Python CLI and local read-only, iPhone-width status dashboard.
- Local append-only, SHA-256 linked JSON-lines ledger; does not rewrite prior entries.
- Source digest, timestamp and evidence classification; no assumption silently becomes a fact.
- Separate release gates, all **UNVERIFIED** by default; neither test success nor a JSON record promotes a release.
- Unit tests and GitHub Actions CI for when connected repository access is fixed.

## Important limits

- SHA link-chain detects accidental/local edits, but it does not establish immutable custody or independently authenticated provenance. Local users can replace the entire file.
- No authenticated people, signatures, access controls, independent audits, ORACLE forecasts, LENS approvals, live data sources or production runtime are connected.
- The named humans are organizational assignments **on paper**; they are **not** active software agents. JO is RED TEAM War Room director, **not** ethics signer. THE HEARTH (AP/JIRA/MOM) has unresolved formal ethics signing procedure; separate FORTRESS final signer remains unresolved. Both are held.
- The operator should inspect and authorize code before production deployment. Never put credentials, personal records, or raw proprietary evidence in public GitHub repos.

## Layout

- `family/core.py` — ledger and fail-closed release states
- `family/__main__.py` — CLI entry point
- `family/webapp.py` — local dashboard
- `tests/` — regression tests
- `docs/` — doctrine and implementation boundaries
- `.github/workflows/ci.yml` — CI testing, not deployment

## Next production milestones

1. Resolve GitHub installation access to the private `PROJECT-FAMILY` repo and commit this package without overwriting unrelated files.
2. Restore existing FAMILY executable engines **from verified source archives**; reconcile their actual tests and hashes rather than restarting FL02.
3. Add verified human identity and independent signed authorizations before any release workflow can become active.
4. Deploy an authenticated phone-accessible application with backups, observability, and secure credential management.

*Source references for doctrine: FAMILY_ORGANIZATIONAL_COMMAND_BASELINE_03, Oct 17, 2026; FAMILY_SHAUN_OPERATOR_PROFILE, Oct 19, 2026; latest FAMILY_MODE_HANDOFF_START_HERE, Oct 19, 2026. The doc references are not imported source files.*
