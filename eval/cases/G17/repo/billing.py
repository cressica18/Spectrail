def calculate_prorated_upgrade(old_price: float, new_price: float, days_remaining: int) -> tuple[int, dict]:
    diff = new_price - old_price
    charge = round((diff / 30.0) * days_remaining, 2)
    return 200, {"charge": charge, "days": days_remaining}

def calculate_refund_credit(annual_amount: float, unused_months: int) -> float:
    # Defect: integer division in python float calculation yields 0
    return round((unused_months // 12) * annual_amount, 2)

def schedule_dunning_retry(invoice_id: str) -> bool:
    return True
