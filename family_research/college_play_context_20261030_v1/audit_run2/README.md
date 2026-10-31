# College engineering audit — run 2, October 31, 2026

## What actually ran

The initial feature job **failed** its own tests: shuffle count 1 vs expected2 and `20/30` passing parsing raised ValueError. The evaluation job **failed**: zero discoverable tests. Neither published source code. They therefore could not be independently rerun; no reconstruction is represented as their output. The challenge job **completed** one model call and produced `review.txt`, which was checked against the original pack and contains factual mistakes. Exact receipts and logs are retained in WORKER_RECEIPTS_SNAPSHOT.json and their original repository paths.

A separate primary-assistant reference normalizer, `college_history.py`, was implemented and tested here. **15 unit checks passed** under a clean-environment process with Linux seccomp denying all new file opens, sockets, process creation and filesystem mutation after preloading the reviewed modules and input. Self-checks verified file-read/write and socket denial. This is an actual local run, not a SHOTIME model result or independent agent signoff. Network/user-namespace and chroot launch attempts were unavailable in this host; no unisolated fallback was used for the audit. The successful seccomp launcher is included.

The full pack matched Git blob `4a2022e86bbc9ce9c3ee03af14f1cecfe1687a80`, SHA256 `05e0b40e3a7446338d93065ffa7dd831de620768df0c1731ed9f294c17ff989d`. A transfer-added final newline was removed before the final verified run. Source pack remains in the parent directory; no raw archive or protected NFL data was opened.

## Results and coverage

- All **1,706 observed rows**, **56 games**, **780 player IDs**, **1,051 player/category histories** normalized; no exact duplicates or malformed required numeric values found.
- Categories: 180 passing, 684 rushing, 842 receiving. All180 passing rows have unknown longest-gain value; that is missing, not zero.
- Missing appearances remain absent, never zero. Different-team identities are retained; no actual multi-team histories were found in this pack. Catches are not targets, and carries/attempts do not prove routes, snap shares or assignments.
- All **262** previously eligible rolling baseline cases were reproduced, with identical estimates and errors. All history timestamps precede the target game's timestamp. Retained 1,264 insufficient-history exclusions and180 passing rows outside this yardage diagnostic. These are retrospective calculations: original release timestamps remain unavailable.
- Receiving MAE: last game26.4255, last3median24.2270, last3mean23.0875 yards. Rushing MAE:24.4380,20.6612,21.8567 respectively. Methods share the same cases. These numbers are not new unseen validation, calibrated win probabilities, profitability or proof of an edge.

## Challenge report corrections

The original report is preserved at `family_worker/projects/college-build-20261030-03-challenge/review.txt`. Its completed status does not certify its claims.

| Claim | Actual source evidence |
|---|---|
| Freeman consistently12–15 catches; TD on Oct3 | Seven observed receiving games:6–12 catches. TDs Sept5 andSept26; Oct4UTC game has0 receivingTD. |
| Rutledge2–7 carries, noTD, no recent surge | Seven rushing games:2,5,7,3,6,12,17 carries in time order.111yards/1TD on6carries and123yards on17carries. Role cause remains unknown. |
| Hornes1–4 catches,15–21YPC stable | Six receiving games, latest6catches/137yards; earlier3/25 and4/34. These are not evidence of stable efficiency. |
| Hill4–5 catches, no outlier | Six receiving appearances:3–5 catches and11–91yards. A low11-yard game must be retained. |

The report's suggestion to compare2025 is **not executed** and does not authorize opening any protected NFL2025+ holdout. Prospective college test specifications are frozen separately in FUTURE_TEST_PROTOCOL.json; no later unseen game has yet been graded.

## One correction queued; limits unchanged

`college-fix-20261031-01-history` corrects the concrete parsing/shuffle failures with a clarified deterministic contract, max_requests1, max_output_tokens6000, use_webfalse, zero context_paths. Queue commit:58c757bfbdbfc782c8d81052137f081486e959cb. Its receipt now shows FAILED after one model request: 11 tests ran, six failed and two errored; histories were duplicated, missing means became zero, and duplicate handling raised wrong errors. This correction branch is CLOSED, with no further automatic resubmission. No correction to the failed evaluator was queued this run. At initial inspection3 receipts used today's ordinary8-job allowance; no cap exemption, model change, GPU purchase or new schedule.

Next run: continue from the independently tested local reference; do not requeue the failed history branch. Repair the evaluator's zero-test discovery once with a distinct bounded request if justified, and build/test a paired evaluation locally. No failed generated source was published or executed locally. Third-stage tests require future uninspected college games and real release-time/role evidence. Existing cohort is already inspected and cannot be relabeled unseen.

## Reproduce

From this directory on Linux with libseccomp2 and system `/usr/bin/python3`:

```sh
python3 run_isolated.py
```

The launcher reads the unchanged parent COLLEGE_PATTERN_PACK.json when no local copy exists, preloads only source and standard library, executes with kernel restrictions, and writes exact AUDIT_RESULTS.json plus optional NORMALIZED_HISTORY.json locally. The source pack and optional large normalized copy are not duplicated in this directory's committed files. Every evaluated case/error is in AUDIT_RESULTS.json. Passing tests establish the reference's data handling, not deployment readiness or predictive skill.
