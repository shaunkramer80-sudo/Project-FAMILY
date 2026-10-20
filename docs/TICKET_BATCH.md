# Bulk ticket identity checks

`family.ticket_batch.batch_bind` runs the captured-source identity adapter across
an explicit target list. It preserves every original portfolio leg, including
legs for which no supported target exists. It performs no target discovery,
network request, wager, settlement update or file write.

```python
report = batch_bind(
    ticket_store.snapshot(),
    [
        {"ticket_id": "synthetic-ticket", "leg": 1,
         "event_id": "900001", "player_id": "900002",
         "sources": "/local/captures/receipts.json"},
    ],
    decision_at="2026-10-20T16:30:00Z",
)
```

Each target must be prepared from reviewed event, team and full-player-name
evidence. It supplies the exact ticket/leg, ESPN event/player IDs, and the source
manifest accepted by `ticket_binding.bind_player`. The wrapper does not guess an
ID from a name. `sources` may be a manifest path or a `SourceSet` locator; the
underlying adapter re-reads and verifies the source bytes.

## Complete portfolio accounting

The result schema is `FAMILY_TICKET_BATCH_V1`. `legs` follows the original
portfolio order and contains exactly one row for each original leg:

- `MATCHED_IDENTITY_HOLD`: the underlying adapter returned an identity match;
  its full result is retained in `binding_result`.
- `REJECTED`: an explicit target failed, was malformed or duplicated.
- `NOT_TARGETED`: no explicit source-backed target was supplied. This remains
  an evidence gap, not a healthy or eligible selection.

Each row retains its exact contract fingerprint, name/market, `target_indices`,
machine-readable `reason_code` and `reason_class`, and error details where
applicable. Receipt contents and source clocks are not rewritten.

`attempts` retains every target in input order, including unknown ticket/leg
references that cannot become portfolio rows. A successful attempt has a JSON
`result_path` pointing to its original leg's `binding_result`; failures retain
their actual error message and category. Unsupported malformed objects are
represented safely for review rather than passed to the adapter.

Duplicate `(ticket_id, leg)` references reject **every occurrence**. None is
silently chosen, and the underlying adapter is not called for those duplicates.
One failure does not stop independent targets. Invalid global snapshots,
duplicate snapshot ticket IDs, invalid decision clocks or a non-list target
container raise `ValueError` before running targets.

## Counts and repeated evidence

`summary` includes:

- `portfolio_ticket_count` and `portfolio_leg_count`.
- `target_count`, `binder_calls`, `successful_target_count`, and
  `rejected_target_count`.
- `matched_leg_count`, `rejected_leg_count`, and `not_targeted_leg_count`, which
  sum to the original portfolio leg count.
- `orphan_target_count` for targets without an identifiable original leg,
  including malformed references, and `duplicate_target_count` for all
  occurrences of repeated valid references.
- `outcome_counts` and `category_counts` for portfolio rows, plus
  `attempt_category_counts` for supplied targets. Row and target denominators
  remain separate.

`patterns` exposes repeated operational facts:

- `evidence_gap_counts` counts each retained blocker once per matched leg.
- `identity_groups` groups repeated provider/player/team/event identities and
  lists the original ticket legs sharing them.
- `shared_source_groups` groups source role and raw-file hash, showing which
  legs rely on the same captured bytes.

These are evidence and exposure summaries. Repeated legs, players or source
files do not constitute independent observations or prove a predictive pattern.
No hit rate, win probability or model-improvement claim is derived from them.

## Inherited holds

The existing single-binding and ticket-evidence contracts remain unchanged.
Missing publication clocks, date-from-receipt assumptions and absent player
availability evidence remain explicit. Every portfolio row and the overall
report retain `release: HOLD` and `automatic_clearance: false`; the report also
sets `predictive_accuracy_established: false`.

The wrapper preserves successful identity matches even when clinical or release
evidence remains missing. It does not turn a bulk identity count into medical
clearance, betting eligibility, a settlement or independent approval.
