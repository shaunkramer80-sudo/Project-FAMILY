# FAMILY background worker

Requests are processed on a new queue-file push, on manual Run workflow, and at
minutes 7/22/37/52 of each hour. GitHub scheduling may be delayed. The worker runs
on GitHub while the existing RunPod model supplies the answer; the phone can close.

The assistant can use its existing GitHub tools to create a new file on **main**:
`family_worker/queue/<unique-lowercase-id>.json`, containing `id`, `title`,
`mode` (`code` or `report`), and a concrete `task` (10–8000 characters). The ID must
match the filename. Read `family_worker/STATUS.md` or the matching receipt to check
the actual result. A receipt means an attempt has occurred: failed/running jobs
are not silently rerun. Submit a new ID when explicitly retrying a corrected job.

Code jobs generate standard-library Python and tests. Generated Python only runs
inside a separate Docker container with network disabled, no credential mounts,
read-only filesystem, bounded CPU/RAM/processes and a 60-second test limit.
Passing files are saved under a new `family_worker/projects/<job-id>` directory.
They do not overwrite the app, prior research, forecasts or the worker itself.
Report jobs write text without executing code. Neither mode places bets, sends
messages to other people, purchases services or deploys generated applications.

Completed jobs create a private result chat in Open WebUI when the app is available.
GitHub retains the result even if chat delivery fails. A job summary includes actual
test results, output URL and chat link, not a simulated review.

Limits enforced in trusted code: **one job/run, 8 jobs/UTC day, 2 completion requests
per job, 7 minutes/workflow run, 6 output files, 80 KB output**. No pending work means
no model request. Set `enabled` to `false` in `family_worker/control.json` to pause
future jobs. Existing RunPod billing continues until the Pod is stopped; this
worker does not provision GPUs, buy credits or manage RunPod billing. GitHub
Actions usage is subject to the existing account allowance.

The initial job builds and tests a small reusable task-request helper. Its fixed
independent acceptance tests are separate from the model's own tests.

## Research context

Jobs can add up to four context_paths under family_research/nfl_information_v1/
(.md/.json/.txt, at most24KB combined). Exact content hashes are recorded in the
job receipt. Set use_web:false for an offline report using supplied facts.
Existing call/time limits remain. The information pack provides acquired
historical coverage and36 feature/formula definitions, with gaps explicit.

