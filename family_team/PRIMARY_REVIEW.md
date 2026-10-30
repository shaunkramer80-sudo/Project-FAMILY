# FAMILY mission 01 — primary review

**Result: structural validator tested; forecasting release remains on hold.**

- REILEY/GENESIS produced a contract draft. Its missing-routes example used zero rather than a missing value; that example is rejected and superseded by the primary repair notes.
- The first generated FORGE validator failed tests and was not published.
- The reviewed repair copied the primary-assistant reference and passed **18 actual sandbox tests**, including seven unchanged external acceptance tests, in run40988284321.
- BILL's first review ended mid-sentence; it is retained as incomplete.
- BILL's short retry completed in run40988628205, but three claimed code bugs are contradicted by the implementation and fixed tests:
  1. `type(quarter) is not int` rejects boolean True; the fixed bool test passed.
  2. Missing numeric fields are skipped by `if field not in missing`; a missing route is not converted into zero.
  3. `date.tzinfo is None or date.utcoffset() is None` explicitly rejects naive timestamps; the fixed naive-time test passed.
- BILL's evidence-provenance warning is valid: this module cannot verify that counts came from a real source game or that a forecast is calibrated. Inactive players being ineligible is intended, not a defect.

**What exists:** a finite task coordinator, saved separate-role outputs, tested structural input code, and retained failures.
**What does not exist yet:** acquired/verified Q1 feature data, a calibrated predictor, demonstrated betting edge, or completed NED/ORACLE/RED TEAM/NOAH model work.

Next mission should acquire source-game and as-of lineage for Q1 observations, then compare a frozen simple baseline against later development cases. Keep protected holdouts sealed. Do not promote a reviewer's assertion into fact without checking its evidence.
