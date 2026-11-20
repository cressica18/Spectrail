# EXPECTED.md — Golden Outcomes for Auth Middleware (G10)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_valid_token_authentication`. Authenticates valid token and returns 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_expired_token_rejected`. Expired token rejected with 401. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_admin_permission_granted`. Admin role resolves write permissions. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_missing_header_rejection`. Missing Authorization header returns 401. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_viewer_write_forbidden`. Fails because `authorize_action` mistakenly returns 200 for viewer instead of 403. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `record_failed_attempt` tracks lockout counter, but no test in `tests/test_auth.py` asserts on lockout state. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Subjective non-testable phrase ('operate seamlessly', 'recover robustly'). |
