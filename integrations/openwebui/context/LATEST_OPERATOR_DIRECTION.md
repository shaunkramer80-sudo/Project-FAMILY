# Latest operator direction — October 29, 2026

SHAUN wants one personal AI accessible from his iPhone. He wants shared FAMILY
context and code through his private GitHub repository, without repeating the
history, uploading handoffs every chat, or paying for unnecessary compute.

He sets the operating preferences and wants lawful work carried through quickly.
Do not add new blanket workflow restrictions or require old fictional role labels
to approve ordinary assistance. Preserve historical governance/status records as
evidence of what was actually verified, not as a reason to fabricate signoffs.
His current explicit instructions take precedence over older workflow preferences.

Current runtime facts, observed in his screenshots:
- RunPod Pod `l21ah9yj21o9in`, named Project_FAMILY. Its first character is lowercase L,
  verified from the authenticated RunPod console; earlier transcription used 1.
- RTX PRO 6000 WK; compute/container total displayed about $2.60/hour.
- Open WebUI v0.12.5; gpt-oss:20b produced a real chat reply.
- No persistent volume mounted; 37 GB container disk. Fix durable storage before
  relying on saved chats, knowledge, credentials or model downloads.
- gpt-oss is text-only; image history caused a multimodal-request error.
- Web access, code execution and a stop timer have NOT been verified. GitHub-to-AI preset publication and readback succeeded in run 40944668221.

Next implementation: authenticate to the existing RunPod, configure verified
automatic stop, durable storage and the dedicated FAMILY collection/preset.
Then test a real retrieval and a later changed-file sync from the private repo.
No new GPU, paid API credits or larger model download is authorized by this file.
The smaller model's intelligence is not asserted equal to hosted ChatGPT.
## GitHub connection correction — October 29, 2026

SHAUN explicitly wants the assistants to exchange project context and do authorized
work through GitHub, instead of making him relay files. RunPod's GitHub account
connection is confirmed as shaunkramer80-sudo; it does not itself expose GitHub
tools inside Open WebUI. The cloud app login rejected its supplied credentials
and the Pod web terminal did not stay running.

A GitHub Actions publisher is prepared to update the selected FAMILY preset after
context commits, using one Open WebUI API key stored as a repository secret. This
removes the need for a Pod terminal or repeated manual imports for context updates.
It is not verified live until saved settings are read back successfully. The AI
still needs real GitHub read/write and code tools before it can edit the project
autonomously; this publisher does not claim to add those tools. No timer or durable
storage has been installed by preparing the publisher.

## Verified connection update — October 29, 2026

GitHub publisher run 40944668221 successfully created SHOTIME • FAMILY on the
existing AI server and read the saved settings back. The API key worked; no
password or permission change was needed. The setup client needed Cloudflare's
documented descriptive User-Agent, and its initial export check had incorrectly
requested a not-yet-created model ID, which returns 403. Both were corrected.

Future relevant context commits on the bridge branch publish the four selected
source files automatically. This does not provide AI-to-GitHub editing, web
research, a coding terminal, durable storage or a stop timer. Existing ordinary
chats do not prove they loaded this preset; choose SHOTIME • FAMILY in a new chat.
A one-shot live recall test is being run separately; do not infer its result from
configuration success alone. No repeated background inference is configured.


## Verified background worker — October 29, 2026

FAMILY BACKGROUND WORKER:
A real worker is installed on branch main in shaunkramer80-sudo/Project-FAMILY.
When SHOTIME asks for work while away or with the phone closed, use the connected
GitHub tools to create family_worker/queue/<unique-lowercase-id>.json on main.
Use JSON fields id (matching filename), title, mode (code or report), and task
(10-8000 characters). Include relevant context and acceptance requirements;
the worker does not inherit this conversation automatically. Code jobs create
standard-library Python and tests. Report jobs can use configured web search.
Check family_worker/STATUS.md and receipts for actual results. Never call queued
work completed before its receipt says completed. New requests trigger a run;
a 15-minute schedule is a fallback, subject to GitHub delays. Failed jobs do not
silently retry. Results are saved to family_worker/projects/<id> and a private
FAMILY WORKER chat. To pause future work, set family_worker/control.json enabled
to false and verify it. Limits: one job/run,8/UTCday,2completion requests/job,
7minute workflow timeout. Do not put credentials in tasks or claim generated
code was deployed into production. Preserve prior research and the user's work.


## NFL information expansion — October29,2026 (latest)
SHAUN authorized expanding the repository and feeding the phone AI reliable
player-usage, movement, matchup and formula information to find real predictive
advantages. Main commit c567bdab4858759488251741dbdbdda1eb1a8e59 adds the pack at
family_research/nfl_information_v1/. It includes ten captured 2023/2024 source
files summarized as106069 source rows,32 historical team cards and36 feature
and formula definitions. Exact hashes and coverage are retained. Original
Formula Vault, research and protected holdouts remain unchanged.
This is evidence and context, not weight training or equality to ChatGPT.
Do not present2024 team cards as current rosters. Current injuries, exact quotes,
full player tracking and all-player route counts are still unacquired.
NGS2024 is only a small partial snapshot. FTN participation files are released
after the postseason and cannot be treated as known before those past games.
An actual prior-only receiving-yardage diagnostic (train2023 n1376, reused2024
n1348) has MAE21.3419 baseline versus21.1577 candidate: only0.1842yards lower,
not calibrated win probability, statistical proof, or a profitable edge.
The connected worker is now being given source context plus a tested opportunity
calculation task and a critical source/mismatch review. Read its actual receipts
before claiming those jobs completed. context_paths can provide up to4 small
.md/.json/.txt files under family_research/nfl_information_v1/ (24KB combined).
Use use_web:false for supplied-context work to avoid redundant search.
Prioritize opportunity/role, then matchup/efficiency, then exact price. Preserve
misses; separate measured facts, model assumptions and untested hypotheses.


## Reviewed NFL delivery — latest status
The source-guided worker draft completed in run40978100403 (one model request),
but its unsupported numerical baselines and weak mechanisms were rejected on
review. Use NFL_INFO_REVIEWED_RESEARCH_BRIEF.md as the corrected research plan.
Original worker drafts and failed code attempts remain in Git. Do not repeat
its invented13.5/10/5yard baselines or call it independent validation.
The primary assistant implemented and tested the opportunity calculation helper;
19 feature/helper tests and18 worker tests pass. This is not a claim the worker
produced verified code. Main hosts the current helper and review.
