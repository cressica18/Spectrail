INVENTORY: dict[str, int] = {"SKU-A": 100, "SKU-B": 5}

def allocate_stock(sku: str, quantity: int) -> tuple[int, dict]:
    current = INVENTORY.get(sku, 0)
    if quantity > current:
        return 409, {"error": "Insufficient stock"}
    INVENTORY[sku] = current - quantity
    return 200, {"sku": sku, "allocated": quantity, "remaining": INVENTORY[sku]}

def release_stock(sku: str, quantity: int) -> int:
    current = INVENTORY.get(sku, 0)
    # Defect: doubles the restored stock amount
    new_stock = current + (quantity * 2)
    INVENTORY[sku] = new_stock
    return new_stock

def check_safety_buffer(sku: str) -> bool:
    return INVENTORY.get(sku, 0) >= 10
