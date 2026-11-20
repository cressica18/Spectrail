def handle_product_updated(cache, product_id: str) -> tuple[int, dict]:
    if product_id in cache.cache:
        del cache.cache[product_id]
    return 200, {"invalidated": product_id}

def handle_price_drop_event(cache, category: str) -> bool:
    # Defect: only removes exact category key, forgets subcategory keys like category:shoes
    if category in cache.cache:
        del cache.cache[category]
    return True
