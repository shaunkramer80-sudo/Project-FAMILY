# Primary review and reference repair

The first generated implementation failed acceptance: None input raised an exception, bool True passed as quarter 1, and malformed source/identity inputs were accepted. Its own missing-fields test also contradicted the output contract. Preserve that failed receipt; it was not released.

The first REILEY draft's "missing-routes" example incorrectly used routes=0. A missing route count must be None/absent, never fabricated as zero. Its prose also used an unclear phrase "in-eligible." This draft is background material, not an approved prediction schema.

Use q1_contract_reference.py as the corrected structural-check implementation. Copy it into q1_contract.py unchanged and supply tests consistent with its contract. A missing field may be represented in missing without also appearing in errors; eligibility must still be false.

Scope correction: this is a pregame snapshot of historical Q1 feature observations, not future target-game Q1 counts somehow known before kickoff. The minimal schema does NOT prove the source-game identity, publication time, current injury clearance, or that a statistical model is calibrated. A richer event/as-of lineage contract is required before live forecasting. No source URL or numeric count alone proves an authentic observation.

Do not call this a functioning forecast engine, profitable strategy, completed source acquisition or production release. Passing the fixed structural tests permits a separate code review only.
