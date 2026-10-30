# FAMILY Build Plan (≤240 words)

## Strongest Direction
The **Q1 Opportunity Evidence** module (`q1_validator.py`) is the most actionable. It requires only a synthetic CSV, has a clear numeric success metric, and directly supports the sprint goal of establishing a reproducible Q1 baseline.

## Three Concrete Failure Modes
1. **Missing or malformed CSV** – the validator crashes or returns NaN.
2. **Non‑numeric score values** – the sum operation raises a `ValueError`.
3. **Large file size** – memory exhaustion or long runtime.

## Better Tests for Each Failure Mode
1. **CSV Integrity Test** – supply an empty file and assert the program exits with a graceful error message instead of a stack trace.
2. **Data Validation Test** – feed a CSV with a string in the `score` column and assert the output contains a clear “invalid data” warning.
3. **Performance Test** – generate a 1‑million‑row CSV, run the validator, and assert the runtime is below a configurable threshold (e.g., 5 s) and memory usage stays under 200 MB.

## Additional Notes
- All tests use only the Python standard library and write temporary files to `/tmp`.
- The `q1_validator.py` implementation is intentionally minimal to keep the test surface small.
- Future modules (`agenda_generator.py`, `cost_tracker.py`, `tree_sync.py`) can be added once the Q1 baseline is stable.

---

**Next Action**: Implement the three tests in `test_q1_validator.py` and run them locally to confirm the validator behaves as documented.
