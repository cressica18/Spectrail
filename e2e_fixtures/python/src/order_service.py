"""Order service production code."""


def create_order(items):
    """Create an order from items; total = sum(price * qty); status 'created'."""
    if not items:
        raise ValueError("No items")
    total = 0
    for item in items:
        total += item["price"] * item["qty"]
    return {"id": "ord-1", "items": items, "total": total, "status": "created"}


def validate_order(order):
    """Return True if order has items, False for None/empty."""
    if order is None:
        return False
    if not order.get("items"):
        return False
    return True


def apply_discount(order, percent):
    """Apply a percentage discount to the order total."""
    if percent < 0 or percent > 100:
        raise ValueError("Invalid discount")
    discount_amount = order["total"] * (percent / 100.0)
    return {
        "id": order["id"],
        "items": order["items"],
        "total": order["total"] - discount_amount,
        "status": order["status"],
        "discount": percent,
    }
