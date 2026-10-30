# First‑Quarter Evidence Contract & Validator

This repository contains a **reference implementation** of the Q1 evidence contract validator used by the SHOTIME FAMILY project.  The implementation is a direct copy of the approved `q1_contract_reference.py` and is **not** a new design.  The accompanying unit tests exercise the contract’s behaviour, ensuring that any future changes preserve the original semantics.

## Files
- `q1_contract.py` – The validator implementation.
- `test_q1_contract.py` – Unittest suite covering all contract rules.
- `README.md` – This documentation.

## Usage
```python
from q1_contract import validate
result = validate(record)
print(result['eligible'])  # True or False
print(result['missing'])   # List of missing fields
print(result['errors'])    # List of validation error messages
```

## Scope
The validator only checks structural and basic semantic constraints.  It does **not** verify source provenance, calibration, or any real‑world event data.  It is intended as a pre‑filter for downstream forecasting components.

---

*Author: SHOTIME PROJECT FAMILY – Evidence Steward*