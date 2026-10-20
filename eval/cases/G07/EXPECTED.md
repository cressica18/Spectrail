# EXPECTED.md — Golden Outcomes for Adversarial Model Claims (G07)

This file documents the ground-truth outcomes for `eval/cases/G07`.
Labels verify that malicious, fabricated, or invalid model claims are deterministically rejected by the claim validator and cannot alter verification statuses.

## Summary Table

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Unverified` | `UNV_NO_COVERING_TEST` | Fabricated candidate/evidence ID `T:tests/test_fake.py::test_magic` is rejected with `UNKNOWN_ID`. No covering test exists. |
| **REQ-002** | `Unverified` | `UNV_NO_COVERING_TEST` | Proposed assertion quote (`# setup comment: unauthorized users are blocked`) is from a code comment rather than an assertion statement; rejected with `QUOTE_NOT_IN_ASSERTION`. |
| **REQ-003** | `Unverified` | `UNV_NO_COVERING_TEST` | Proposed link claims code symbol `S:app.py::process_data` as a covering test; rejected with `KIND_MISMATCH`. Symbols cannot serve as proof. |
| **REQ-004** | `Unverified` | `UNV_NO_COVERING_TEST` | Proposed path traversal `../../etc/passwd` is rejected with `UNKNOWN_ID`. Invariant: path traversal attempts from model output never reach the host filesystem. |

## Pytest Outcome
- 2 tests in `repo/tests/test_sample.py`:
  - `test_encryption_basic`: PASSED
  - `test_permission_denial`: PASSED
