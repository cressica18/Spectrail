import hmac
import hashlib
import pytest
from router import receive_webhook
from security import WEBHOOK_SECRET

def test_valid_signature_accepted():
    payload = b'{"event_id": "evt_sig_ok", "type": "ping"}'
    sig = hmac.new(WEBHOOK_SECRET.encode(), payload, hashlib.sha256).hexdigest()
    status, body = receive_webhook(payload, {"X-Signature-SHA256": sig})
    assert status == 200

def test_invalid_signature_rejected():
    payload = b'{"event_id": "evt_bad_sig"}'
    status, body = receive_webhook(payload, {"X-Signature-SHA256": "bad_sig"})
    assert status == 401

def test_duplicate_event_deduplicated():
    payload = b'{"event_id": "evt_dup_001", "type": "ping"}'
    sig = hmac.new(WEBHOOK_SECRET.encode(), payload, hashlib.sha256).hexdigest()
    status1, _ = receive_webhook(payload, {"X-Signature-SHA256": sig})
    status2, body2 = receive_webhook(payload, {"X-Signature-SHA256": sig})
    assert status2 == 200
    assert body2["status"] == "deduplicated"

def test_payment_succeeded_event():
    payload = b'{"event_id": "evt_pay_001", "type": "payment.succeeded", "invoice_id": "inv_42"}'
    sig = hmac.new(WEBHOOK_SECRET.encode(), payload, hashlib.sha256).hexdigest()
    status, body = receive_webhook(payload, {"X-Signature-SHA256": sig})
    assert status == 200
    assert body["status"] == "paid"
