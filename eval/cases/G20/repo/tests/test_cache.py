import time
import pytest
from lru import LRUCache
from events import handle_product_updated, handle_price_drop_event

def test_cache_hit_returns_product():
    cache = LRUCache(capacity=2)
    cache.put("prod_1", {"name": "Shoe"})
    status, item = cache.get("prod_1")
    assert status == 200
    assert item["name"] == "Shoe"

def test_lru_eviction_when_capacity_exceeded():
    cache = LRUCache(capacity=2)
    cache.put("k1", {"v": 1})
    cache.put("k2", {"v": 2})
    cache.put("k3", {"v": 3})  # k1 should be evicted
    status, item = cache.get("k1")
    assert status == 404
    assert item is None

def test_product_update_invalidates_cache_entry():
    cache = LRUCache(capacity=2)
    cache.put("prod_42", {"price": 100})
    status, res = handle_product_updated(cache, "prod_42")
    assert status == 200
    assert "prod_42" not in cache.cache

def test_ttl_expiration_causes_miss():
    cache = LRUCache(capacity=2)
    cache.put("temp_key", {"v": "data"})
    cache.timestamps["temp_key"] = time.time() - 100
    res = cache.get_with_ttl("temp_key", ttl_seconds=10)
    assert res is None

def test_price_drop_clears_subcategory_cache():
    cache = LRUCache(capacity=5)
    cache.put("apparel:shoes", {"listing": [1, 2]})
    handle_price_drop_event(cache, "apparel")
    status, item = cache.get("apparel:shoes")
    # Subcategory listing should be purged
    assert item is None
