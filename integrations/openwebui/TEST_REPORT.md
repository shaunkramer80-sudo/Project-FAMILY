# Integration verification — October 29, 2026

Nine focused Python tests passed locally. They cover dry-run behavior, scoped
knowledge sync, refusing a missing local model without downloading one, not
changing model settings after a sync failure, additive import with preserved
tools/settings, private backups, failed readback reporting, and URL/credential
transport boundaries, and blocking all network/writes until context is approved.
These use mocks; they are not a live host acceptance test.

No live Open WebUI request, GitHub-to-host sync, embedding-provider configuration,
RunPod automatic-stop configuration, or durable-storage migration has been tested.
No LLM request, model download, additional GPU or paid API credit was purchased.

## Live setup result

RunPod console authentication succeeded. Existing Pod ID was verified as
`l21ah9yj21o9in` (lowercase L). Its web terminal returned to Stopped on two startup
attempts. The existing chat app remained accessible, but remote Open WebUI sign-in
reported an incorrect email or password; no app configuration was changed.
The selected private context was explicitly approved and committed separately.
No automatic compute stop or durable storage migration is claimed.

The one-file SHOTIME_FAMILY_IMPORT.json fallback parsed successfully and was checked
for its selected source sections, FAMILY motto/systems, existing gpt-oss:20b base,
32768 context setting and vision=false. The fallback has not been imported live.
