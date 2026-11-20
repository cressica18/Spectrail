# EXPECTED.md — Golden Outcomes for Password Policy (G14)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_password_minimum_length_enforced`. Rejects < 12 characters. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_password_character_sets_required`. Requires 4 char classes. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_common_passwords_rejected`. Rejects common wordlists. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_hash_and_verify_password`. Produces salted hash. Test passes. |
| **REQ-005** | `Verified` | - | Covered by `test_max_login_attempts_locks_account`. Locks after 5 attempts. Test passes. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `send_breach_alert` is implemented in `policy.py`, but no test asserts on alert audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Subjective non-testable clause ('robustly comply'). |
