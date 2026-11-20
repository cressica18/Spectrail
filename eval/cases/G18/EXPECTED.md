# EXPECTED.md — Golden Outcomes for Notification Dispatcher (G18)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_email_channel_dispatch`. Dispatches email with 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_sms_channel_truncation`. Truncates message > 160 chars. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_slack_channel_markdown_format`. Formats blocks with 200. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_dispatcher_broadcasts_to_all_channels`. Broadcasts across all providers with 200. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_channel_failure_falls_back_to_email`. Defect: returns error status instead of invoking backup email. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `record_read_receipt` exists in `dispatcher.py`, but no test asserts on read receipt audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('respond quickly', 'gracefully'). |
