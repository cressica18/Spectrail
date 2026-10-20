# EXPECTED.md — Golden Outcomes for Weak Tests and Partial Coverage (G03)

This file documents the ground-truth outcomes for `eval/cases/G03`.
Labels are established by static inspection of assertions and direct pytest execution.

## Summary Table

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Unverified` | `UNV_NO_COVERING_TEST` | `test_token_weak_assert` contains only `assert True`. It performs no substantive verification of token properties, structure, or signature. |
| **REQ-002** | `Unverified` | `UNV_NO_COVERING_TEST` | `test_register_user_wrong_endpoint` tests the `/health` endpoint rather than the user registration endpoint or HTTP 201 response. No covering test exists for user registration. |
| **REQ-003** | `Verified` | - | Valid control test `test_calculate_tax_control` verifies `calculate_tax(100.0) == 10.0` with substantive assertion. Passes. |
| **REQ-004** | `Unverified` | `UNV_PARTIAL_COVERAGE` | Requirement has two conditions. Condition C1 (MFA key) has passing test `test_mfa_key_success`. Condition C2 (backup codes) has no test. Under Section 6 rules, partial coverage yields Unverified with `UNV_PARTIAL_COVERAGE`. |
| **REQ-005** | `Failed` | - | Requirement has two conditions. Condition C1 passes. Condition C2 has a covering test `test_cancel_prevents_fulfillment` that fails at `assert resp['status_code'] == 400` because `fulfill_order` returns 200. Under Section 6 rules, if any condition is `FAILED`, the requirement is `Failed`. |

## Pytest Outcome
Direct execution of `pytest` in `eval/cases/G03/repo/`:
- 6 tests collected:
  - `test_token_weak_assert`: PASSED
  - `test_register_user_wrong_endpoint`: PASSED
  - `test_calculate_tax_control`: PASSED
  - `test_mfa_key_success`: PASSED
  - `test_cancel_releases_inventory`: PASSED
  - `test_cancel_prevents_fulfillment`: FAILED (`AssertionError: assert 200 == 400`)
- Total: 5 passed, 1 failed
