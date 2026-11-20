# EXPECTED.md — Golden Outcomes for Subscription Policy (G17)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_upgrade_prorated_billing`. Calculates upgrade charge with 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_cancel_subscription_sets_status`. Sets canceled status with 200. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_reactivate_within_grace_period`. Reactivates in grace period with 200. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_downgrade_revokes_features`. Excludes enterprise perks on basic plan. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_cancellation_refund_proration`. Defect: calculate_refund_credit returns 0.0 due to integer truncation. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `schedule_dunning_retry` exists in `billing.py`, but no test asserts on dunning audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('user-friendly', 'handle feedback gracefully'). |
