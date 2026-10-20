"""
app.py for G08 no_tests fixture
Repository containing application logic but zero test files.
"""

def apply_discount(amount: float, tier: str) -> float:
    discount = 0.20 if tier == "vip" else 0.05
    return amount * (1.0 - discount)


def generate_invoice(customer_id: str, items: list[dict]) -> dict:
    total = sum(i.get("price", 0) for i in items)
    return {"customer_id": customer_id, "items": items, "total": total}


def process_callback(payload: dict) -> dict:
    return {"received": True, "event_id": payload.get("id")}
