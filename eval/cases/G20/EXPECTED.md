# EXPECTED.md — Golden Outcomes for Catalog Cache (G20)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_cache_hit_returns_product`. Returns product with 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_lru_eviction_when_capacity_exceeded`. Evicts least recent item. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_product_update_invalidates_cache_entry`. Invalidates product with 200. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_ttl_expiration_causes_miss`. Expired TTL returns None. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_price_drop_clears_subcategory_cache`. Defect: handle_price_drop_event fails to purge subcategory key. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `get_hit_ratio` exists in `lru.py`, but no test asserts on hit ratio audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('operate seamlessly', 'recover gracefully'). |
