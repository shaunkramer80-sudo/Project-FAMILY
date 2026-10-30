# First‑Quarter Evidence Contract & Validator – Review

## 1. Purpose of the Repository
The repository contains a **reference implementation** of the Q1 evidence contract validator (`q1_contract.py`) and a unit‑test suite (`test_q1_contract.py`).  The validator is intended to be a *structural* pre‑filter: it checks that a record contains the required fields, that those fields have the expected types and simple semantic constraints, and that the record is internally consistent.  It does **not** verify that the data actually came from a real game, that the counts are calibrated, or that the source URL points to a trustworthy source.

## 2. Contract Summary
The contract requires the following fields:

| Field | Type | Constraints |
|-------|------|-------------|
| `player_id` | non‑empty string | required |
| `game_id` | non‑empty string | required |
| `source_url` | HTTPS URL with host, no credentials | required |
| `captured_at` | timezone‑aware ISO‑8601 timestamp | required |
| `kickoff_at` | timezone‑aware ISO‑8601 timestamp | required |
| `quarter` | integer `1` | required |
| `snaps` | non‑negative integer | required |
| `routes` | non‑negative integer | required |
| `targets` | non‑negative integer | required |
| `active_status` | string `"active"` | required |

Additional semantic rules:
* `targets` ≤ `routes` ≤ `snaps`.
* `captured_at` must not be after `kickoff_at`.
* If `active_status` is the literal string `"unknown"`, the field is treated as missing.

The validator returns a dictionary:
```python
{
    "eligible": bool,          # True iff no missing fields and no errors
    "missing": list[str],      # Sorted list of missing field names
    "errors": list[str]        # List of human‑readable error messages
}
```

## 3. Adversarial Input Cases & Handling
Below are three adversarial scenarios that exercise the edge‑cases of the validator.  The behaviour is taken directly from the implementation, not from test output.

| # | Adversarial Input | Expected Behaviour | Verdict |
|---|-------------------|--------------------|---------|
| 1 | **Empty string for `player_id`**
```json
{"player_id":"", "game_id":"g1", "source_url":"https://example.com", ...}
```
The validator treats an empty string as missing because it checks `not record[k].strip()`.  The field is added to `missing`, no error is produced for the field itself. | `eligible` = False, `missing` contains `player_id`, `errors` empty. | **PASS_FOR_FURTHER_REVIEW** – The contract intentionally treats empty strings as missing, but a downstream component might want a dedicated error message.

| 2 | **`source_url` with credentials**
```json
{"player_id":"p1", "game_id":"g1", "source_url":"https://user:pass@example.com", ...}
```
`urlsplit` parses the URL; `u.username` and `u.password` are non‑None, so the error message *"source_url must be an HTTPS URL with a host and no credentials"* is appended. | `eligible` = False, `errors` contains the credentials error. | **PASS_FOR_FURTHER_REVIEW** – Correctly rejects credentials, but the error message could be more precise.

| 3 | **`captured_at` after `kickoff_at`**
```json
{"player_id":"p1", "game_id":"g1", "source_url":"https://example.com", "captured_at":"2024-01-01T12:00:00+00:00", "kickoff_at":"2024-01-01T11:00:00+00:00", ...}
```
Both timestamps parse successfully; the validator compares the two `datetime` objects and appends *"captured_at cannot be after kickoff_at"*. | `eligible` = False, `errors` contains the temporal error. | **PASS_FOR_FURTHER_REVIEW** – The rule is enforced, but the validator does not check that `captured_at` is *before* the start of the quarter, only before kickoff.

### Additional Observations
* The validator treats `active_status == "unknown"` as a missing field, but still records an error if the status is anything other than `