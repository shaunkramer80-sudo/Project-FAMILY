# Captured-source player binding

`family.ticket_binding.bind_player` links a caller-selected exact event and
player ID to one immutable accepted ticket leg using captured ESPN JSON. It
reads files and returns a result. It does not fetch sources, edit the ticket
store or establish medical availability.

An identity match is separate from evidence admission. The captured ESPN NBA
scoreboard and roster endpoints do not establish their publication time. Their
`published_at` therefore remains null, even when a response-generation timestamp
or HTTP date exists. The unchanged ticket-evidence gate rejects that binding
with `SOURCE_PUBLISHED_AT_MISSING_OR_INVALID` and keeps release at `HOLD`.

## API and source set

`load_source_set(manifest_path)` validates sources and returns a `SourceSet`
locator. `bind_player` accepts this locator or a manifest path and **re-reads the
manifest and bytes** on every call. Mutable decoded objects and caller-supplied
verification flags cannot bypass the checks.

```python
result = bind_player(
    ticket_store.snapshot(),
    load_source_set("/local/captures/receipts.json"),
    ticket_id="synthetic-ticket",
    leg=1,
    event_id="900001",
    player_id="900002",
    decision_at="2026-10-20T16:30:00Z",
)
```

The equivalent read-only CLI writes the JSON result to standard output:

```bash
python -m family ticket-bind --store /local/tickets \
  --sources /local/captures/receipts.json \
  --ticket synthetic-ticket --leg 1 --event 900001 --player 900002 \
  --decision-at 2026-10-20T16:30:00Z
```

The manifest is a JSON array with exactly two receipt objects: one scoreboard
and one roster. Each contains:

- `name`: relative JSON path beneath the manifest directory.
- `url`: the exact HTTPS ESPN NBA endpoint.
- `http_status`: integer `200`.
- `content_type`: `application/json`, optionally with charset parameters.
- `sha256`: the expected raw-file SHA-256.
- `bytes`: the exact positive integer byte count.
- `captured_at`: offset-aware completion clock.
- Optional `request_started_at`, `server_date`, and `last_modified`.

Allowed endpoints are exactly
`https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=YYYYMMDD`
and
`https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/TEAM_ID/roster`.
Additional parameters, redirects represented as another URL, fragments, ports,
other hosts and other sports are rejected. The scoreboard request date must
match the event's date in `America/New_York`.

Absolute paths, traversal, symlink components, invalid JSON, duplicate JSON
keys, ambiguous receipt sets, mismatched hashes and byte counts are rejected.
The manifest is limited to 1 MB and each source to 10 MB. The local files and
manifest remain caller-owned evidence; matching their hashes does not
independently authenticate the original network capture.

## Identity and receipt checks

The caller supplies numeric ESPN event and player IDs. They must occur uniquely
in the respective source arrays. The adapter never searches by name to obtain
an ID or tries fuzzy alternatives.

After the exact-ID lookup, the selected full/display name must occur on only one
roster row. Distinct IDs sharing that name remain ambiguous for a receipt that
contains no player ID, so the adapter rejects the link.

The scoreboard must identify NBA, contain exactly one competition for the
requested event, and agree on event/competition time. That event must be
scheduled before its start, with distinct home and away teams. The roster
endpoint's team ID, roster payload and event team ID must agree. The selected
player's full/display name and the source team labels must match the accepted
ticket leg exactly.

The accepted leg supplies `name`, `team`, `event`, and `time_et`. An away player
requires `event: "at " + opponent_label`; a home player uses
`event: "vs " + opponent_label`. The label must equal either the exact provider
`location` or exact provider `displayName`, preserving the required prefix.
No shortened nickname or fuzzy match is inferred. `time_et` is an explicit 12-hour clock such
as `3:00 PM`. The adapter compares it against the event in
`America/New_York`. It does not parse a matchup from an image or silently swap
home and away.

If the leg includes `event_date` or `date`, each must equal the event's ISO local
date. If neither exists, the adapter uses the local date of ticket
`source_as_of`, recording `DATE_FROM_RECEIPT_CONTEXT` as an assumption. It never
claims that inferred date was printed on the original slip.

The snapshot must be locally chain-checked. Its receipt clock and both source
capture clocks must be at or before `decision_at`, which must be before event
start. A supplied request-start clock cannot follow capture completion. A roster
response timestamp, when present, cannot follow its capture; its semantics stay
`GENERATED_RESPONSE_TIME_NOT_PUBLICATION`.

## Result and limitations

The result schema is `FAMILY_TICKET_BINDING_RESULT_V1`. It contains:

- `identity_state: LINKED_FROM_CAPTURED_PROVIDER_DATA` and
  `scope: IDENTITY_EVENT_ONLY`.
- The exact contract fingerprint, event and provider subject IDs.
- `supporting_sources`, with raw-file hashes, byte counts, clocks and JSON
  pointers to the selected event and player records.
- `source_bytes_verified: true`, with `identity_authenticated: false`.
- `assumptions`, including any date drawn from receipt context.
- `binding` and `bundle` in the existing ticket-evidence input schema.
- `assessment`, produced by the unchanged admission gate.
- `admission: HOLD`, `medical_availability: UNKNOWN`, and
  `original_placement_evidence: NOT_ESTABLISHED`.

The bundle has one candidate binding and **zero observations**. Roster membership,
an `Active` status or an empty injuries list never generates an availability or
role observation. A capture after the accepted receipt is labeled
`POST_RECEIPT_MONITORING`; it does not prove what evidence was used to place the
original wager. Even an earlier capture does not establish that fact.

Publication is null by design for these source adapters; an arbitrary
`published_at` added to the manifest is not promoted to verified publication.
Passing identity checks leaves the publication and player-availability blockers
intact. All existing independent validation, audit, ethics, security, custody and
FORTRESS controls remain required. No source adapter or generated report changes
them.
