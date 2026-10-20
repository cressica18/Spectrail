# EXPECTED.md — Golden Outcomes for Execution Modes (G02)

This file documents the ground-truth outcomes for `eval/cases/G02`.
Labels are established independently by running `pytest` directly and analyzing failure modes.

## Summary Table

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Unverified` | `UNV_TEST_SKIPPED` | Linked test `test_legacy_batch` is decorated with `@pytest.mark.skip`. Test outcome is skipped, so verification cannot be established. |
| **REQ-002** | `Unverified` | `UNV_TEST_ERROR` | Linked test `test_db_sync` fails during fixture setup with `RuntimeError` (`broken_db_session`). Pytest reports outcome `error`. |
| **REQ-003** | `Unverified` | `UNV_NON_ASSERTION_FAILURE` | Linked test `test_calculate_metric_type_error` raises `TypeError` during invocation of `calculate_metric()`. This is not an `AssertionError`, so conservative semantics classify it as an unverified execution failure. |
| **REQ-004** | `Unverified` | `UNV_TEST_TIMEOUT` | Linked test `test_computation_timeout` raises a `TimeoutError` simulating execution exceeding time bounds. Outcome is `timeout`. |
| **REQ-005** | `Unverified` | `UNV_EXECUTION_UNAVAILABLE` | Linked test module `test_unimportable.py` fails pytest collection due to missing import (`ModuleNotFoundError`). Unimportable module results in collection error; test cannot run. |
| **REQ-006** | `Verified` | - | Plain passing control test `test_ping_control` executes and asserts `res == "pong"`. Assertion holds and test passes. |

## Pytest Outcome
When pytest collects and executes the suite:
- `test_unimportable.py`: Collection error (`ModuleNotFoundError`)
- `test_operations.py`:
  - `test_legacy_batch`: SKIPPED
  - `test_db_sync`: ERROR (setup phase)
  - `test_calculate_metric_type_error`: FAILED (`TypeError`, not `AssertionError`)
  - `test_computation_timeout`: FAILED / TIMEOUT (`TimeoutError`)
  - `test_ping_control`: PASSED
