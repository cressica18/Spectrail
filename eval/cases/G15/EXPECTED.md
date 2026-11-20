# EXPECTED.md — Golden Outcomes for Modern Billing (G15)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_invoice_line_item_subtotal`. Multiplies quantity and rate with 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_volume_discount_over_hundred_units`. Over 100 units receives 15% discount. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_invoice_number_format`. Formats INV prefix with year. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_empty_invoice_raises_error`. Empty lines return 422. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_state_tax_calculation`. Defect: uses 0.08 rate instead of 0.095 rate. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `schedule_payment_reminder` exists in `invoice.py`, but no test asserts on reminder audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('respond quickly', 'gracefully'). |
