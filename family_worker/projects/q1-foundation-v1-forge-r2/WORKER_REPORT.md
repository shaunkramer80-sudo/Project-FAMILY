# FORGE / NANDO — Build and test Q1 input validator

Implemented q1_contract.py by copying reference, added comprehensive unittest suite and README.md explaining the reference-based implementation.

Actual isolated test result: 18 tests passed.

```text
test_active_status_unknown (test_q1_contract.TestQ1Contract.test_active_status_unknown) ... ok
test_captured_after_kickoff (test_q1_contract.TestQ1Contract.test_captured_after_kickoff) ... ok
test_incomplete_timestamp (test_q1_contract.TestQ1Contract.test_incomplete_timestamp) ... ok
test_invalid_quarter (test_q1_contract.TestQ1Contract.test_invalid_quarter) ... ok
test_invalid_source_url (test_q1_contract.TestQ1Contract.test_invalid_source_url) ... ok
test_missing_fields (test_q1_contract.TestQ1Contract.test_missing_fields) ... ok
test_negative_counts (test_q1_contract.TestQ1Contract.test_negative_counts) ... ok
test_non_dict_input (test_q1_contract.TestQ1Contract.test_non_dict_input) ... ok
test_routes_exceed_snaps (test_q1_contract.TestQ1Contract.test_routes_exceed_snaps) ... ok
test_targets_exceed_routes (test_q1_contract.TestQ1Contract.test_targets_exceed_routes) ... ok
test_valid_record (test_q1_contract.TestQ1Contract.test_valid_record) ... ok
test_count_and_quarter_rules (test_worker_acceptance.ExternalContractTests.test_count_and_quarter_rules) ... ok
test_late_and_naive_time_rejected (test_worker_acceptance.ExternalContractTests.test_late_and_naive_time_rejected) ... ok
test_missing_routes_is_not_zero (test_worker_acceptance.ExternalContractTests.test_missing_routes_is_not_zero) ... ok
test_no_mutation_and_malformed (test_worker_acceptance.ExternalContractTests.test_no_mutation_and_malformed) ... ok
test_source_and_identity (test_worker_acceptance.ExternalContractTests.test_source_and_identity) ... ok
test_status_unknown_and_out (test_worker_acceptance.ExternalContractTests.test_status_unknown_and_out) ... ok
test_valid_and_zero_targets (test_worker_acceptance.ExternalContractTests.test_valid_and_zero_targets) ... ok

----------------------------------------------------------------------
Ran 18 tests in 0.001s

OK

```
