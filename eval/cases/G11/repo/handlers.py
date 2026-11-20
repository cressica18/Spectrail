INVOICE_DB: dict[str, str] = {}
DISPUTE_DB: dict[str, dict] = {}
REFUND_DB: dict[str, float] = {}

def handle_payment_succeeded(event_data: dict) -> dict:
    inv_id = event_data.get("invoice_id")
    INVOICE_DB[inv_id] = "paid"
    return {"status": "paid", "invoice_id": inv_id}

def handle_dispute_created(event_data: dict) -> dict:
    disp_id = event_data.get("dispute_id")
    DISPUTE_DB[disp_id] = {"status": "opened", "amount": event_data.get("amount", 0)}
    return DISPUTE_DB[disp_id]

def handle_refund_issued(event_data: dict) -> dict:
    ref_id = event_data.get("refund_id")
    amt = event_data.get("amount", 0.0)
    REFUND_DB[ref_id] = amt
    return {"status": "refunded", "amount": amt}
