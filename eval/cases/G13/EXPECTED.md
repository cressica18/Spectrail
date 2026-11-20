# EXPECTED.md — Golden Outcomes for Inventory Allocation (G13)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_allocate_in_stock_success`. Decreases stock and returns 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_out_of_stock_raises_error`. Out of stock returns 409 Conflict. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_warehouse_selects_nearest_location`. Selects nearest facility with 200. Test passes. |
| **REQ-004** | `Failed` | - | Covered by `test_release_stock_restores_exact_amount`. Defect in `release_stock` multiplies restored stock by 2 (110 != 100). |
| **REQ-005** | `Failed` | - | Covered by `test_split_allocation_across_warehouses`. Defect in `process_order_allocation` truncates secondary allocation. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `check_safety_buffer` exists in `stock.py`, but no test asserts on safety buffer audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('respond quickly', 'gracefully'). |
