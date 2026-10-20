# Ticket evidence attachment

`family.ticket_evidence.assess` checks a supplied observation against an exact
saved ticket leg, a dated event and a stable provider identity. It is offline and
read-only. It never edits the receipt, books money, calls a feed, forecasts an
outcome or grants release. Even a passing attachment has `release: HOLD`,
`vault: NO_PROMOTION`, `automatic_clearance: false` and
`independent_reviews: NOT_RECEIVED`.

The initial scope is NBA and NHL. It does not read or reopen protected research
holdouts. Source content and identity declarations require separate verification;
a supplied hash is not proof that a source says what an input claims.

## Exact contract and inputs

Use `TicketStore.snapshot()` from the existing checked local ledger. The snapshot
must carry `integrity: PASS_LOCAL_CHAIN_ONLY`. This marker describes local chain
integrity only, not receipt authenticity. Derive each binding's hash with
`contract_fingerprint(ticket, leg_number)`. The fingerprint includes the saved
ticket's immutable fields and the exact leg, including its name and market.
Changing the line, receipt metadata, stake, ticket ID or leg changes the hash.
Mutable statuses, update histories and returned cash are excluded.

The bundle is an object with `schema: FAMILY_TICKET_EVIDENCE_V1` and two arrays:
`bindings` and `observations`. Empty arrays are valid and expose all ticket legs
as missing evidence; they cannot clear anything.

Every binding contains:

- `ticket_id`, positive integer `leg`, and `contract_sha256`.
- `event`: string `provider`, `id`, `league` (`NBA` or `NHL`),
  `home_team_id`, `away_team_id`, and offset-aware `starts_at`.
- `subject`: string `kind` (`PLAYER` or `TEAM`), `provider`, `id`, `team_id`.
- `source`: string `id`, `locator`, 64-hex-character `sha256`, and separate
  offset-aware `published_at` and `captured_at` clocks.

Every observation repeats those fields and adds:

- A unique string `id`.
- `evidence_type`: `AVAILABILITY` or `ROLE`.
- `evidence_class`: `OFFICIAL_REPORT`, `DIRECT_COACH`, `TEAM_RELAYED`,
  `OBSERVED_START` or `HYPOTHESIS`.
- `value`: a nonempty known string; availability accepts `AVAILABLE`, `OUT`,
  `QUESTIONABLE`, `DOUBTFUL`, `PROBABLE`, `INACTIVE`, `SUSPENDED` or `LIMITED`
  (case insensitive).
- `conflicts`: an explicit list. A nonempty list prevents admission.

Event and subject identities must match the binding exactly, including provider
namespace, teams and event time. Additional event/subject fields are also compared;
they are not silently discarded. Offset-equivalent start times compare equally.
The subject provider must equal the event provider; a team subject's ID must equal
its `team_id`. Missing IDs and strings such as `null`, `unknown` or `TBD` are
rejected. Display names never create an identity join. Cross-provider conversion
must be resolved in a separately verified adapter, not guessed by this contract.

## Clocks and conflicts

The caller supplies an offset-aware `decision_at`. Ticket `source_as_of` cannot
postdate that decision. Every binding and observation requires:

`published_at <= captured_at <= decision_at < event.starts_at`.

Age is measured from publication, not from a recent recapture. The caller's
`max_age_hours` must be finite and positive; its default is 24 hours. This is a
configurable operational limit, not an empirically validated prediction rule.
Optional source `report_at` and `modified_at` are retained and checked as separate
clocks. A supplied report clock also must be within the age limit. Neither a
report, modification, game nor capture clock fills a missing publication clock.
An optional `capture_status` must be `CAPTURED` or `SUCCESS`.

The BULK06 injury archive illustrates why this distinction matters: its capture
table leaves publication clocks unknown, while typed historical-availability and
coach-role tables carry separately sourced report or publication fields. An
adapter must establish those semantics explicitly. Recapturing a historical
report cannot establish current availability. The archive's unresolved ESPN
crosswalks stay null; the contract never fabricates them.

Duplicate binding targets and duplicate observation IDs fail closed. Differing
availability values for the same target are retained as a conflict; the contract
does not pick a winner or silently replace an older row. `HYPOTHESIS` is rejected
as operational evidence. `OBSERVED_START` is also rejected in this pregame
contract: a future event's actual start cannot already have been observed.
Direct coach, team-relayed and other source classes remain distinct. No causal
replacement label is inferred.

## Result and error handling

The result has schema `FAMILY_TICKET_EVIDENCE_ASSESSMENT_V1` and includes every
saved leg in `legs`, even when no evidence maps to it. Each leg has its exact hash,
`binding_status`, retained `binding`, `accepted_observations`, machine-readable
`reasons`, counts by evidence type in `coverage`, and `missing_evidence`.

Rejected rows remain in `rejected_bindings` or `rejected_observations` with their
original `record`, input `index` and reasons. A rejection associated with a leg
keeps that leg's status at `HOLD`, while retaining any otherwise valid observation
for inspection. A leg without such a blocker may show
`EVIDENCE_ATTACHED_NO_CLEARANCE`; missing evidence types are still explicit.
That status means only that supplied declarations met the contract.

The top status is `GAPS` unless every leg has attached evidence and no row was
rejected. A completely attached bundle still grants no health, readiness,
probability, receipt-authenticity or release claim. Aggregate coverage counts
describe attached rows, not independent sources or predictive accuracy.

Malformed bundle headers, non-finite JSON, invalid decision/policy inputs, or
invalid snapshots raise `ValueError`. Malformed individual declarations become
retained rejections so they do not erase the remaining evidence. The function
does not alter either input or write to the ticket store. The input bundle's
canonical SHA-256 is included for reproducible comparison.

## Operational use

```bash
python -m family ticket-evidence --store runtime/tickets \
  --file /path/to/evidence.json --decision-at 2026-10-20T12:00:00-04:00
```

The command reads saved tickets and writes the assessment to standard output.
It does not append ledger events. Exit code 0 means the assessment completed;
read its status and release fields. Invalid input or ledger corruption returns
exit code 1. Successful command execution never means clearance.

This is the admission boundary for a later verified source adapter. It is not
that adapter, a live injury service or a result feed. Keep raw/private receipts
and source bundles outside Git. Independent validation, audit, ethics, security,
custody and FORTRESS controls remain separate.
