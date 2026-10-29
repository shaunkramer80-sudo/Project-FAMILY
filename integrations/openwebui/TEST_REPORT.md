# Integration verification — October 29, 2026

Nineteen focused Python tests passed locally, including publisher transport and first-run regressions. They cover dry-run behavior, scoped
knowledge sync, refusing a missing local model without downloading one, not
changing model settings after a sync failure, additive import with preserved
tools/settings, private backups, failed readback reporting, and URL/credential
transport boundaries, and blocking all network/writes until context is approved.
These use mocks; they are not a live host acceptance test.

No live integration API update, GitHub-to-host sync, embedding-provider configuration,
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

## GitHub-hosted publisher

Six additional tests cover a credential-free, network-free preview; rejection of a
missing key or different host before any API call; additive updates with preserved
tools, user parameters and private backups; no write when the base model is
unavailable or changed; and failure rather than a success claim on bad readback.
The existing nine knowledge-mirror tests still pass. The workflow skips without
the repository secret and performs no LLM call, model download or compute purchase.
Local tests use mocked app APIs. A GitHub run and live app readback are required
before marking github_publisher_verified true. Two-way GitHub tools, durable
storage and timed platform stop remain unconfigured.

## Publisher fixes and first live success

Live run 40944668221 passed import and readback. Cloudflare error1010 was resolved
using the vendor-documented truthful client User-Agent. The next 403 came from
requesting `/models/export?ids=shotime-family` before that model existed, not a
missing account permission. The publisher now lists existing writable models first
and requests the scoped ID only after import. Readback permits additional server
defaults while verifying every intended value. Three API transport tests and one
first-run regression were added; all 19 local tests pass. No app security settings
were changed. The upcoming commit explicitly requests one real model reply check.
