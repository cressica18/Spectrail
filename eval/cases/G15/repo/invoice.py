from discounts import apply_volume_discount

def format_invoice_id(seq: int, year: int) -> str:
    return f"INV-{year}-{seq:04d}"

def calculate_invoice_total(lines: list[dict]) -> tuple[int, dict]:
    if not lines:
        return 422, {"error": "Empty invoice lines"}
    subtotal = sum(l["quantity"] * l["unit_price"] for l in lines)
    total_qty = sum(l["quantity"] for l in lines)
    disc_rate = apply_volume_discount(total_qty)
    disc_amount = subtotal * disc_rate
    # Defect: uses 0.08 tax rate instead of 0.095
    tax = round((subtotal - disc_amount) * 0.08, 2)
    total = round((subtotal - disc_amount) + tax, 2)
    return 200, {
        "subtotal": subtotal,
        "discount": disc_amount,
        "tax": tax,
        "total": total
    }

def schedule_payment_reminder(invoice_id: str) -> bool:
    return True
