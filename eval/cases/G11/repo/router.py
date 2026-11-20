from security import verify_signature
from idempotency import check_and_store_event
from handlers import handle_payment_succeeded, handle_dispute_created, handle_refund_issued

def receive_webhook(payload_bytes: bytes, headers: dict) -> tuple[int, dict]:
    sig = headers.get("X-Signature-SHA256", "")
    if not verify_signature(payload_bytes, sig):
        return 401, {"error": "Invalid signature"}
    import json
    data = json.loads(payload_bytes.decode("utf-8"))
    event_id = data.get("event_id", "")
    if not check_and_store_event(event_id):
        return 200, {"status": "deduplicated", "event_id": event_id}
    event_type = data.get("type")
    if event_type == "payment.succeeded":
        res = handle_payment_succeeded(data)
        return 200, res
    if event_type == "dispute.created":
        res = handle_dispute_created(data)
        return 200, res
    if event_type == "refund.issued":
        res = handle_refund_issued(data)
        return 200, res
    return 200, {"status": "ok"}
