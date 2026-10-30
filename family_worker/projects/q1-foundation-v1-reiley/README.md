# First‑Quarter Evidence Contract & Validator

## Purpose
This document defines the JSON schema for a *first‑quarter evidence record* that will be consumed by downstream FAMILY forecasters.  The schema is intentionally minimal, focusing on the fields that are required for a valid, in‑eligible record.

## Field Definitions
| Field | Type | Constraints | Notes |
|-------|------|-------------|-------|
| **player_id** | string | non‑empty, HTTPS source required | Unique identifier for the player. |
| **game_id** | string | non‑empty, HTTPS source required | Unique identifier for the game. |
| **source_url** | string | must start with `https://` | URL of the source that produced the record. |
| **captured_at** | string | ISO‑8601, timezone‑aware, *must be ≤ kickoff_at* | Timestamp when the record was captured. |
| **kickoff_at** | string | ISO‑8601, timezone‑aware | Timestamp of the game kickoff. |
| **quarter** | integer | must equal `1` for eligibility | Only first‑quarter records are eligible. |
| **snaps** | integer | non‑negative, integer | Total offensive snaps in the quarter. |
| **routes** | integer | non‑negative, integer | Total routes run by the player in the quarter. |
| **targets** | integer | non‑negative, integer | Total targets received by the player in the quarter. |
| **active_status** | string | must equal `"active"` | Only active players are eligible. |

### Derived Constraints
* `targets <= routes <= snaps` – a player cannot be targeted more times than routes run, and cannot run more routes than the team had snaps.
* `captured_at` cannot be after `kickoff_at` – the record must be captured before or at kickoff.
* All fields are **required**; missing or `null` values are treated as *missing evidence*.
* `active_status` of `"unknown"` or any value other than `"active"` renders the record *ineligible*.

## Eligibility
A record is **eligible** for downstream forecasting only if:
1. `quarter == 1`.
2. All numeric fields (`snaps`, `routes`, `targets`) are non‑negative integers.
3. `targets <= routes <= snaps`.
4. `active_status == "active"`.
5. `captured_at <= kickoff_at`.
6. `source_url` starts with `https://` and both `player_id` and `game_id` are non‑empty strings.

If any of the above conditions fail, the record is considered *ineligible* and must be discarded or flagged for review.

## Example Records

### 1. Synthetic Valid Example
```json
{
  "player_id": "player_12345",
  "game_id": "game_67890",
  "source_url": "https://example.com/evidence/record/12345",
  "captured_at": "2024-09-10T13:45:00-04:00",
  "kickoff_at": "2024-09-10T14:00:00-04:00",
  "quarter": 1,
  "snaps": 20,
  "routes": 12,
  "targets": 8,
  "active_status": "active"
}
```

### 2. Missing‑Routes Example (Ineligible)
```json
{
  "player_id": "player_54321",
  "game_id": "game_09876",
  "source_url": "https://example.com/evidence/record/54321",
  "captured_at": "2024-09-10T13:30:00-04:00",
  "kickoff_at": "2024-09-10T14:00:00-04:00",
  "quarter": 1,
  "snaps": 18,
  "routes": 0,
  "targets": 5,
  "active_status": "active"
}
```
*Explanation:* `targets (5) > routes (0)` violates the derived constraint, so this record is **ineligible**.

## Data‑Quality Notes
* The 2023/24 season summaries **do not** contain first‑quarter counts; therefore, any forecast that relies on Q1 data must acknowledge this absence.
* Provider injury data are not official clearance; they should be treated as *unverified* and not used for deterministic forecasting.
* Because of the missing Q1 counts and unverified injury data, **no current prediction** can be justified from the supplied evidence alone.

## Scope
This contract is intentionally narrow: it only defines the record format and eligibility rules.  Validation logic, storage, and downstream forecasting are outside the scope of this document.

---

**Author:** SHOTIME PROJECT FAMILY – Evidence Steward
**Date:** 2026‑10‑30