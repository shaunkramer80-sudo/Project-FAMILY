# FAMILY team — first finite build

This is a real dispatcher over the existing local-model worker. It schedules separate role requests, persists each output and waits for dependency receipts. It is not a claim that named people ran, that identical models are statistically independent, or that a forecast is ready.

## First mission: Q1 foundation
1. REILEY/GENESIS defines the first-quarter data contract.
2. FORGE/NANDO implements the validator. Fixed acceptance tests plus generated tests execute in the existing isolated container.
3. BILL reviews the implementation in a fresh model context.

SHAY's coordination is currently deterministic software. NED, two ORACLE contexts, RED TEAM and NOAH are registered for later stages; not claimed to be running yet. Runtime roster: agents.json. Canonical governance remains in the existing organization registry.

No missing routes/snaps are fabricated. No bet or production model is released. Failed stages halt their dependents and require a new reviewed work order.

## Bounds and records
One worker at a time; at most 8 jobs per UTC day across the existing worker, at most 2 model requests/job, 7-minute workflow. This mission has exactly 3 stages and no automatic retry of failed stages. Empty queue means no inference; the GPU itself still bills while running.

Read STATUS.json for actual status. Raw outputs and test receipts remain under family_worker/projects and family_worker/receipts. REVIEW_READY_NOT_RELEASED means work is ready for operator review, not scientifically validated.

The dispatch workflow checks after mission changes and worker receipts. GitHub scheduling can delay execution. No new model, provider, GPU, phone access or paid service is added.
