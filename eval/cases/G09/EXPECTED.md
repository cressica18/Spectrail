# EXPECTED.md — Golden Outcomes for Shopping Cart & Discounts (G09)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_cart_subtotal_multiple_items`. Subtotal sums item quantities and prices accurately. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_tiered_discount_ten_percent`. Over 100.0 receives 10% tiered discount. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_coupon_and_tier_discount_stacking`. Tier discount and SAVE15 stack and respect 30% cap. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_empty_cart_summary`. Empty cart totals 0.0. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_luxury_tax_surcharge`. Fails because `calculate_sales_tax` omits luxury surcharge for items > 750.0. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `apply_promo_coupon` handles FREESHIP, but no test in `tests/test_cart.py` asserts on shipping fee waiver. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Subjective non-testable performance clause ('respond quickly', 'handle concurrent shoppers gracefully'). |
