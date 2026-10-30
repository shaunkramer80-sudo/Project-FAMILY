# FAMILY Build Plan (≤240 words)

## Build Order
1. **Q1 Opportunity Evidence** – `q1_validator.py` (synthetic CSV → numeric score). 2. **Agenda Workflow** – `agenda_generator.py` (JSON schedule → text agenda). 3. **Cost Tracker** – `cost_tracker.py` (hourly counter → warning). 4. **Tree Sync** – `tree_sync.py` (JSON tree → append node).

## Module Inputs & Outputs
- `q1_validator.py`: input CSV with column `score`; output: printed total score.  
- `agenda_generator.py`: input JSON schedule; output: plain‑text agenda file.  
- `cost_tracker.py`: simulated hours; output: console warning after threshold.  
- `tree_sync.py`: input JSON tree; output: updated JSON file with new node.

## Acceptance Cases
1. **Valid CSV** – 5‑row CSV → score > 0, no errors.  
2. **Empty Schedule** – JSON with no events → agenda file created, contains header only.  
3. **Threshold Exceeded** – simulate 3 hours → warning printed after 2 hours.

## Backup Direction
If the Q1 validator fails, fall back to a **synthetic score generator** that writes a fixed score to a CSV, ensuring downstream modules can still run.

## Cost Decision
Use the lightweight `cost_tracker.py` to enforce a 2‑hour budget; if exceeded, halt further processing and log a warning.  This keeps GPU/GPU‑time usage predictable.

---

**Note**: The above plan is a *proposal* based on the supplied evidence.  No code has been executed or verified in this environment.  The modules referenced are described in the accompanying README files in the `family-intent-sprint-v1-*` directories.  Future work will implement the tests and run the modules against synthetic fixtures to confirm compliance with the acceptance cases.
