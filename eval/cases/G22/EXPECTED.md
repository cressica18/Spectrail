# EXPECTED.md — Golden Outcomes for OAuth Tokens (G22)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_issue_token_pair_success`. Issues pair with 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_refresh_token_rotation`. Rotates refresh token with 200. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_revoked_token_rejected`. Revoked token returns 401. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_expired_refresh_token_fails`. Expired token returns 401. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_reused_refresh_token_revokes_family`. Defect: misses sibling token revocation. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `bind_device_fingerprint` exists in `store.py`, but no test asserts on fingerprint audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('user-friendly', 'respond quickly'). |
