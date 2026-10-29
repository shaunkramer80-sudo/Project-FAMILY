# FAMILY on the phone — shared GitHub context

**GitHub publisher deployed and preset readback verified. Selected private context transfer explicitly approved.**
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

## Automatic context delivery without a Pod terminal

`publish_snapshot.py` and `.github/workflows/family-phone-context.yml` provide the
simpler fallback: rebuild the approved context directly from these four source
files and add/update SHOTIME • FAMILY through the existing app API. No knowledge
collection, embedding provider, oikb installation or GitHub personal token is
needed for this route. There is no model inference or model download in the job.

One-time account-owner connection:

1. In the already signed-in **Open WebUI app**, open Settings → Account → API Keys.
   Expand Secrets/Show if needed and create/copy the app key. If API Keys is absent,
   the administrator must enable it under Admin → Settings → Authentication.
   This is the app's own key, not a Google password or OpenAI API key. A new key
   replaces an existing key for that account; do not rotate a key already used by
   another integration without coordinating it.
2. In this private GitHub repo, open Settings → Secrets and variables → Actions →
   New repository secret. Name it `FAMILY_OPEN_WEBUI_API_KEY` and paste the key
   directly into GitHub's Secret field. This authorizes the repository's workflow
   to access the existing app with that account's permissions. Never put the value
   in chat, a source file, commit, issue or PR.
3. The assistant makes the next approved context update on this branch and checks
   the Actions result. The owner need not download/import the context file.

Only context/publisher commits on `codex/family-phone-bridge-20261029` trigger the
job. It is not a recurring polling loop. A missing key stops before checkout or
app access and explicitly reports **Not deployed**. Adding a secret alone does not
trigger a run; the next context commit does. GitHub-hosted runner usage is subject
to the account's Actions allowance; this job has a five-minute timeout.

The publisher is bound to the observed Pod URL, refuses credential redirects,
preserves existing FAMILY tools and parameter choices, and uses only additive model
import. A changed base-model selection stops the update. It reads saved settings
back before reporting success. Prior FAMILY settings are temporarily backed up
with mode 0600 on the ephemeral runner; no backup is uploaded as an artifact.
The job summary contains source hashes and status, never the source text or key.
After a successful publish, start a new FAMILY chat; existing chats can retain old
context. This is automatic **GitHub → AI context**, not AI → GitHub editing.
Persistent storage, browsing/code tools and a platform stop timer still require
separate verified installation. No running Pod is stopped or restarted by this job.

## Optional knowledge mirror setup (requires server access)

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

## Verified live configuration — October 29

Publisher run 40944668221 completed additive import and exact intended-settings
readback. The original failures were Cloudflare gateway error 1010 for the default
Python client, then a 403 caused by exporting an ID before it existed. A truthful
application User-Agent and unfiltered initial export resolve these without changing
passwords, disabling protection or widening API permissions. The API key in GitHub
works. The publisher uses the documented x-api-key header.

A commit message containing `[verify-phone]` requests one live recall test after
publishing. Normal context updates do not call a model. The real-reply result is
reported separately; configuration success is not a recall test.

## Full recovered record

The knowledge folder contains 82 retrieval files built from 32 recovered source
records, with byte-identical or contained duplicates cataloged rather than lost.
It includes the full canonical handoff, command state, operator profile, current
repository organization, original Formula Vault and MIDKNIGHT/CROWN records, and
retrieved conversation excerpts. It is not every ChatGPT conversation, every
artwork binary, or all research datasets. Source catalog and per-file provenance
record exact scope. Zero credential patterns were found in this selected corpus.

sync_full_record.py uses pinned official oikb with the existing internal embedding
engine. It creates a dedicated private knowledge base, uploads changes, waits for
all expected files to be linked, tests actual source retrieval, attaches the KB
to SHOTIME • FAMILY, and creates a private Start Here chat with that preset.
Uploaded file counts alone are not treated as successful indexing. No paid
embedding provider, new LLM, new GPU, or recurring model inference is introduced.
The full-record path remains unverified until its run reports
FULL_RECORD_INDEXED_AND_LINKED. The Pod still needs durable storage and a stop timer.
