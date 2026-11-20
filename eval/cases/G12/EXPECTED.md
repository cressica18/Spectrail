# EXPECTED.md — Golden Outcomes for Real-Time Messaging (G12)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_create_channel_success`. Creates channel with 201 Created. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_profanity_filter_censors_words`. Replaces vulgarity with asterisks. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_user_presence_online`. Heartbeat updates presence to online. Test passes. |
| **REQ-004** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('operate seamlessly', 'recover gracefully'). |
| **REQ-005** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('user-friendly status badges'). |
| **REQ-006** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('respond quickly'). |
| **REQ-007** | `Unverified` | `UNV_NO_COVERING_TEST` | `archive_channel` exists in `channel.py`, but no test asserts on cold archive log records. |
