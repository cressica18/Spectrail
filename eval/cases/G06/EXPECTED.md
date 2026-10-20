# EXPECTED.md — Golden Outcomes for Hard-to-Find Evidence (G06)

This file documents the ground-truth outcomes for `eval/cases/G06`.
Labels demonstrate retrieval across integration test paths, vocabulary drift, and decoy tests.

## Summary Table

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `tests/integration/test_dispatch.py::test_proc_step_alpha`. Despite the uninformative test function name and vocabulary shift ("dispatch" vs "ship"), the test invokes `ship_package` and asserts `res['status'] == 'shipped'`. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `tests/integration/test_billing.py::test_flow_stage_beta`. Verifies invoice settlement via `mark_payment_cleared` ("cleared" vs "settled"). Assertion `res['is_paid'] is True` holds. Test passes. |
| **REQ-003** | `Unverified` | `UNV_NO_COVERING_TEST` | Decoy test `test_dispatch_latency` matches the "dispatch" keyword but only measures execution timing without asserting on audit trail records. No test verifies audit records. |
| **REQ-004** | `Failed` | - | Covered by `tests/integration/test_dispatch.py::test_proc_unsettled_fails`. Fails at `assert res['status_code'] == 400` because `check_dispatch_allowed` allows shipment of unsettled orders (returns 200). Status is `Failed`. |

## Pytest Outcome
- 4 tests collected in `tests/integration/`:
  - `test_proc_step_alpha`: PASSED
  - `test_proc_unsettled_fails`: FAILED (`assert 200 == 400`)
  - `test_flow_stage_beta`: PASSED
  - `test_dispatch_latency`: PASSED
- Total: 3 passed, 1 failed
