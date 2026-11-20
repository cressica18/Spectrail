# EXPECTED.md — Golden Outcomes for Financial Ledger (G21)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_balanced_journal_entry_posts`. Posts balanced entry with 201. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_unbalanced_entry_rejected`. Unbalanced entry returns 422. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_account_balance_calculation`. Returns balance with 200. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_posted_entries_are_immutable`. Delete attempt returns 403. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_multi_currency_conversion_balancing`. Defect: truncation causes verify_balance to return False. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `lock_fiscal_period` exists in `ledger.py`, but no test asserts on lock audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('respond quickly', 'seamlessly'). |
