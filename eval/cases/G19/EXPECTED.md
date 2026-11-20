# EXPECTED.md — Golden Outcomes for Data Pipeline (G19)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_missing_required_fields_rejected`. Missing fields returns 422. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_iso8601_timestamp_parsed_to_utc`. Parses ISO string to UTC epoch with 200. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_currency_normalized_to_cents`. Converts 49.95 to 4995. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_invalid_records_quarantined`. Routes invalid row to quarantine with 200. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_negative_quantity_quarantined`. Defect: process_batch ignores negative quantity, quarantine count is 0 != 1. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `detect_header_drift` exists in `schema.py`, but no test asserts on drift audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('seamlessly', 'perform robustly'). |
