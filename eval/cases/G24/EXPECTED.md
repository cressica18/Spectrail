# EXPECTED.md — Golden Outcomes for API Rate Limiter (G24)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_requests_within_limit_allowed`. In quota returns 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_exceeding_limit_returns_429`. Exceeding returns 429. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_rate_limit_headers_present`. Includes X-RateLimit-Remaining with 200. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_token_bucket_refills_tokens`. Replenishes tokens to capacity. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_whitelist_ip_bypasses_limit`. Defect: rate_limit_request throttles whitelisted IP with 429 != 200. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `set_tier_quota` exists in `window.py`, but no test asserts on tier quota audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('respond quickly', 'gracefully'). |
