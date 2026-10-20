# EXPECTED.md — Golden Outcomes for Untested Repository (G08)

This file documents the ground-truth outcomes for `eval/cases/G08`.
This case represents a repository with business logic but zero test files.

## Summary Table

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Unverified` | `UNV_NO_COVERING_TEST` | Implementation exists in `app.py::apply_discount`, but zero test files exist in the repository. |
| **REQ-002** | `Unverified` | `UNV_NO_COVERING_TEST` | Implementation exists in `app.py::generate_invoice`, but zero test files exist in the repository. |
| **REQ-003** | `Unverified` | `UNV_NO_COVERING_TEST` | Implementation exists in `app.py::process_callback`, but zero test files exist in the repository. |

## Pytest Outcome
- 0 tests collected (no test files matching `test_*.py` or `*_test.py`).
- All requirements are deterministically classified as `Unverified` with `UNV_NO_COVERING_TEST`.
