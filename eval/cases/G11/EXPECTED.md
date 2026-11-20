# EXPECTED.md — Golden Outcomes for Payment Webhooks (G11)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_valid_signature_accepted`. Valid HMAC signature verified and returns 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_invalid_signature_rejected`. Invalid signature rejected with 401. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_duplicate_event_deduplicated`. Retransmitted event marked deduplicated. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_payment_succeeded_event`. Payment status marks invoice paid. Test passes. |
| **REQ-005** | `Unverified` | `UNV_NO_COVERING_TEST` | `handle_dispute_created` is implemented in `handlers.py`, but no test asserts on dispute creation. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `handle_refund_issued` is implemented, but test suite contains no refund assertions. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Subjective non-testable phrase ('respond quickly', 'handle bursts gracefully'). |
