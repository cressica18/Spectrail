# EXPECTED.md — Golden Outcomes for Orders API (G01)

This file documents the ground-truth outcomes for `examples/orders_api`.
These labels are established by static analysis of the code and running `pytest` directly, independent of SpecTrail.

## Summary Table

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_create_order_success`. Validates HTTP 201, status `'created'`, and total price calculation. Test passes. |
| **REQ-002** | `Failed` | - | Covered by `test_ship_unpaid_order_fails`. Fails at `assert ship_resp.status_code == 400` because `ship_order()` in `app.py` has a known defect (missing payment validation check). |
| **REQ-003** | `Verified` | - | Covered by `test_reject_invalid_quantity`. Validates HTTP 422 on `quantity <= 0`. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_get_missing_order_returns_404`. Validates HTTP 404 and detail message on unknown order. Test passes. |
| **REQ-005** | `Unverified` | `UNV_NO_COVERING_TEST` | Code in `app.py` records to `AUDIT_LOG`, and nearby test `test_ship_paid_order_returns_200` passes, but that test NEVER asserts on `AUDIT_LOG`. No test asserts on audit logging. |
| **REQ-006** | `Unverified` | `UNV_NOT_TESTABLE` | Subjective, non-measurable performance clause ("respond quickly"). Not verifiable via unit assertions. |

## Pytest Outcome
Running `pytest` directly inside `examples/orders_api/` yields:
- Total: 5 tests
- Passed: 4
- Failed: 1 (`test_ship_unpaid_order_fails` with `AssertionError`)
