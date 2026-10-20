# Ticket Command

Ticket Command records a user's saved slips and later source-attributed observations.
It does not connect to a sportsbook, place wagers, cash out, verify a receipt's authenticity,
or forecast winners. The existing research runtime and release controls remain separate.

## Start with an existing saved portfolio

```bash
python -m family ticket-import --file /path/to/portfolio.json
python -m family ticket-status
python -m family serve
```

Open `http://127.0.0.1:8765/tickets` on the same computer. Select All tickets,
Main tickets, or Moonshot. Each ticket exposes its source clock and observation history.
The page reloads every 30 seconds; this reload does not fetch sporting results.
This is still an unauthenticated local application, not a phone-hosted deployment.

Input format: an offset-aware `as_of`, a nonempty `source` object and either a
`tickets` array or the existing `moonshot` plus `other_tickets` fields. Every
ticket needs `id`, `title`, `stake`, `potential_return`, and `legs`. Each leg needs
`name` and `market`; unknown status stays `UNKNOWN`. Other source metadata is preserved.
Use exact accepted contracts, never reconstruct an input from generated artwork.

## Append observations

```bash
python -m family ticket-observe --ticket EXAMPLE-ID --leg 1 --status WON \
  --observed-at 2026-10-20T20:30:00-04:00 --source receipt-reference
python -m family ticket-observe --ticket EXAMPLE-ID --status CASHED_OUT \
  --cash-returned 30.12 --observed-at 2026-10-20T20:35:00-04:00 --source paid-receipt-reference
```

A leg win never books cash or settles its ticket. A cash-out **offer** must not
be entered as a paid cash-out. Terminal ticket observations require an actual
reported cash amount, including zero for a loss. Repeating the same observation
or importing the same bytes has no effect. New source bytes with identical
contracts retain a source receipt without duplicating tickets.

Older or changed terminal observations require `--correction-of EVENT_NUMBER`
and `--reason TEXT`. History remains append-only. These are recorded observations,
not independent source verification. Existing contracts cannot be overwritten by
re-importing a changed ticket under the same ID.

## Storage and boundaries

`runtime/tickets/tickets.sqlite3` stays local and is excluded from Git. SQLite
transactions serialize concurrent writers; the append-only event table has
update/delete guards and a verified SHA-256 chain. This detects local alteration,
not authenticated custody: a local operator can replace the entire database.

`GET /api/tickets` is read-only. Corrupt chains return HTTP 503. Other Host values
are rejected to limit DNS rebinding; no write HTTP endpoint is exposed. Saved
values are HTML escaped. Source strings, receipt files, private identities and
runtime databases must not be committed. No protected research holdouts are read.

Original all-win gross is a conditional historical ceiling, not expected income,
a live cash-out quote or a probability. Recorded returned cash is separate from
unsettled stakes. The application does not infer settlement from leg colors.
