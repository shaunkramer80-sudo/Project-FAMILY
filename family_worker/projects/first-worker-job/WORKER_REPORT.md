# Make FAMILY task requests easy

Implemented task_request module with validation and unit tests, plus README.

Actual isolated test result: 10 tests passed.

```text
test_invalid_job_id (test_task_request.TestBuildTask.test_invalid_job_id) ... ok
test_invalid_mode (test_task_request.TestBuildTask.test_invalid_mode) ... ok
test_task_length_bounds (test_task_request.TestBuildTask.test_task_length_bounds) ... ok
test_valid_code_request (test_task_request.TestBuildTask.test_valid_code_request) ... ok
test_valid_report_request (test_task_request.TestBuildTask.test_valid_report_request) ... ok
test_modes (test_worker_acceptance.WorkerAcceptance.test_modes) ... ok
test_task_boundaries (test_worker_acceptance.WorkerAcceptance.test_task_boundaries) ... ok
test_unsafe_ids (test_worker_acceptance.WorkerAcceptance.test_unsafe_ids) ... ok
test_valid_code (test_worker_acceptance.WorkerAcceptance.test_valid_code) ... ok
test_valid_report (test_worker_acceptance.WorkerAcceptance.test_valid_report) ... ok

----------------------------------------------------------------------
Ran 10 tests in 0.001s

OK

```
