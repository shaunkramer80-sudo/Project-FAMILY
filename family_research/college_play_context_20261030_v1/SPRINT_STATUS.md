# College sprint — run3 completed, November1

[Exact evaluator code, tests and results](audit_run3/README.md).

Local paired evaluator:14tests PASS under seccomp file/network/process restrictions. Actual1706-row input produces262eligible cases/32games/86players, same cohort for both methods. Three-game mean vs last-game: MAE22.5191 vs25.5076yards;144lower-error,5ties,113higher-error. Later134-case date partition:66lower,4ties,64higher. These are retrospective already-inspected observations, not unseen validation or winning bets. All losses and1264short-history exclusions retained.

Initial worker states unchanged: featuresFAILED, evaluationFAILED, challengeCOMPLETEDwith documented factual errors. History correctionFAILED and CLOSED. Exactly one evaluator correction this run,college-fix-20261101-02-evaluation:FAILED3of9tests(timezone,invalidnumber,win-count); no codepublished. Evaluator retry branch now CLOSED too. Both local reference components work; neither failed worker branch should be resubmitted. OneNov1attempt; ordinary8/daycap,model,infrastructureunchanged.

Final remaining run: preserve these components; test frozen prospective H1/H2/H3 only against genuinely later uninspected college outcomes if retrievable with provenance, otherwise hand over exact data/timing gap. Existing pack is not unseen. No NFL2025+holdout, COAdesign,wager,productionrelease,creditpurchase,newautomation. Finite series ends afterrun4.

--- Previous status preserved ---

# College sprint — run 2 completed, October 31

[Exact results, tests and failures](audit_run2/README.md).

Local reference history normalizer: 15 tests PASS, all1706 rows/56games validated,262 paired baseline cases reproduced with losses retained. This is primary-assistant code, not a successful SHOTIME output. Original release timestamps absent: retrospective only.

Initial worker jobs: features FAILED (shuffle/attempt parsing); evaluation FAILED (zero tests); challenge COMPLETED but fact-check found incorrect Freeman/Rutledge/Hornes claims. Their receipts and report are preserved.

Exactly one new job this run: college-fix-20261031-01-history. It FAILED (11tests;6failures,2errors), so the history retry branch is CLOSED. No further resubmission of that branch. No pending college job or running college job at last receipt check; four Oct31 attempts total. Model/infrastructure/ordinary8-job daily cap unchanged; no extra exemption or purchase.

Next: use tested local code and independently finish paired chronological evaluator; only one distinct evaluator correction if justified on next run. Three prospective college hypotheses frozen in audit_run2/FUTURE_TEST_PROTOCOL.json; no later unseen outcomes graded. Protected NFL holdouts and COA design untouched. Existing finite four-run series only; do not extend.

--- Previous run preserved ---

# First audit completed — Oct 30

[Full audit and reproducible code](audit_run1/README.md). 7 tests passed. 262 eligible rushing/receiving cases; 1,264 lacked three prior observed games. Simple lagged baselines evaluated without model calls; all per-case misses retained. No calibration or profit claim. Three initial SHOTIME jobs still had no receipts at this inspection; the existing cap remains exhausted, so do not submit duplicates. No new worker job this run.

Initial job IDs:
- college-build-20261030-01-features
- college-build-20261030-02-evaluation
- college-build-20261030-03-challenge

Existing limit: 8 ordinary jobs/day; earlier date-specific four-job allowance unchanged. 12 Oct30 receipts existed at inspection. Automatic queue eligibility resumes next UTC day; GitHub timing may be delayed. Continue existing finite four-run follow-up series; do not extend it.
