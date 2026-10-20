# EXPECTED.md — Golden Outcomes for Ambiguous Requirements (G04)

This file documents the ground-truth outcomes for `eval/cases/G04`.
Labels reflect semantic requirement measurability and test verification.

## Summary Table

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Unverified` | `UNV_NOT_TESTABLE` | "user-friendly, modern, and aesthetically pleasing" is a subjective, non-measurable qualitative preference. Cannot be deterministically verified via automated assertions. |
| **REQ-002** | `Unverified` | `UNV_NOT_TESTABLE` | "handle all unexpected system errors gracefully" is a non-measurable generic clause without specific inputs, boundary conditions, or response contracts. |
| **REQ-003** | `Unverified` | `UNV_NOT_TESTABLE` | "respond quickly to user requests under normal operating conditions" lacks concrete latency thresholds (e.g. p99 < 50ms) or workload definitions. |
| **REQ-004** | `Verified` | - | Specific, measurable behavioral contract ("return status 200 and {'status': 'ok'}"). Covered by passing unit test `test_health_check_passes`. |

## Pytest Outcome
- 1 test collected: `test_health_check_passes`
- Outcome: PASSED
