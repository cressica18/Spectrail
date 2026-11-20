# EXPECTED.md — Golden Outcomes for Task Queue (G23)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_priority_task_ordering`. Pops high priority first with 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_exponential_backoff_delay`. Computes 2^3 = 8 seconds. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_max_retries_moves_to_dlq`. Reaches DLQ on 3rd failure. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_successful_task_completed`. Completes task with 200. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_backoff_includes_random_jitter`. Defect: calculate_exponential_backoff omits jitter randomization. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `limit_concurrency` exists in `queue_mgr.py`, but no test asserts on concurrency audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('recover gracefully', 'seamlessly'). |
