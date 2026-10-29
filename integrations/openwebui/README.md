# FAMILY on the phone — shared GitHub context

**Prepared, not deployed. Selected private context transfer explicitly approved.**
SHAUN approved terminal setup, bridge installation, and copying the FAMILY master
handoff, operator preferences and latest checkpoint (including private planning)
to this private GitHub repository and his AI Pod on October 29, 2026. This is a
dated source snapshot, not every original dataset, artwork or active integration.
No new compute or paid model is provisioned by this package.

The supported connection uses Open WebUI's official `oikb` companion to mirror
`integrations/openwebui/context` into one dedicated knowledge base. The bridge
adds the `SHOTIME • FAMILY` preset using the already installed `gpt-oss:20b`.
This is GitHub → knowledge. It is not a running coding agent, bidirectional Git
push, live sports feed, or transfer of every historical dataset and image.

## One-time operator setup (agent performs after secure sign-in)

1. Inspect the existing Pod/account, confirm the current hourly rate, and configure
   a 60-minute automatic compute stop. Do not claim it works until the platform
   shows it armed. Never enable credit top-ups or create another Pod by default.
2. Attach adequate persistent storage and preserve existing Open WebUI data and
   model files before any restart/mount change. Stop/termination can lose current
   container data; do not delete the current account/model during migration.
3. Create a dedicated private `PROJECT FAMILY` knowledge base. Use the existing
   local embedding provider; do not add a paid embedding provider. Enable API
   access through the legitimate admin UI and keep its key out of Git/chat.
4. Authorize a GitHub credential for this private repository only. Read access
   suffices for this mirror. Store credentials as host secrets, not source files.
   Open WebUI auth and the GitHub credential cannot be inherited from this chat.
5. Install the official `oikb` Python package in an isolated environment and record
   its installed version. The server screenshot shows 0.12.5 (oikb requires 0.9.6+).
6. Set `OPEN_WEBUI_URL`, `OPEN_WEBUI_API_KEY` and `GITHUB_TOKEN` securely on the host.
   Run `python family_bridge.py --kb-id <dedicated-id>` for a read-only preview;
   then repeat with `--apply`. The script has no paid-model or model-download call.
7. Select the saved `SHOTIME • FAMILY` preset in a **new text-only chat**. Verify
   motto, three systems and a specific latest correction against source files.
   If retrieval doesn't work, inspect the collection's indexing status and native
   knowledge-tool configuration; a successful upload alone is not proof of recall.
8. Configure incremental knowledge refresh with `oikb daemon --no-server` using
   the documented `.oikb.yaml` schema, a 30-minute interval and concurrency 1.
   Keep the daemon local; no public sync endpoint is needed. Verify one later
   changed-file sync and show its receipt. It runs only while its host is running.

The selected context is versioned under `context/`; SOURCE_MANIFEST.json records
the exact snapshot scope. Future updates on this branch can supply the other AI's
context. `deployment_state.json` distinguishes context readiness from a verified
host connection, durable storage and a working compute stop timer.
The bridge preserves configured tools when updating its own preset and never
uses `/models/sync` (which deletes unrelated model records). oikb mirrors only
the dedicated collection, so never point it at a mixed collection of personal files.

## Actual boundaries

- No secrets, account session, stop timer or credentials are stored here.
- `cost_policy.json` is an operator configuration, **not an enforced spending cap**.
- GPU time is billed while idle. Container shutdown is not a substitute for a
  verified platform Pod Stop. Retained storage can still cost money.
- No large model is pulled. No loop makes LLM calls or fabricates current COAs.
- Private raw datasets/models excluded from earlier repository transfers remain
  excluded. Their source locators are context, not proof those bytes are installed.
- A lawful request can still exceed this model's skills or available tools.
- Source tests cover the integration logic using mocks; real host acceptance is
  required before calling the phone connection operational.

## One-file import fallback

If remote setup access is blocked, `SHOTIME_FAMILY_IMPORT.json` is a complete
Open WebUI custom-model import (JSON array). On the existing signed-in phone,
open Workspace → Models → Create dropdown → Import JSON, select the file, then
start a new chat with SHOTIME • FAMILY. This directly supplies the selected
approved text snapshot without a separate attachment or embedding step. It uses
the existing gpt-oss:20b, requests a 32768-token context and marks vision false.
It does not train a new model, upgrade intelligence, connect live browsing,
automatically pull later GitHub changes or fix durable storage. Large context
can increase prefill latency; actual host acceptance remains to be tested.

## References

- https://docs.openwebui.com/ecosystem/knowledge-base-sync/
- https://docs.openwebui.com/ecosystem/knowledge-base-sync/daemon/
- https://docs.openwebui.com/reference/api-endpoints/
- https://docs.openwebui.com/features/workspace/models/

## Tests

`python -m unittest discover -s integrations/openwebui/tests -v`
