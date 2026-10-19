"""
examples/orders_api/tests/test_orders.py
========================================
Pytest test suite for orders_api.

Yields exactly 5 tests:
- 4 PASS
- 1 FAIL (test_ship_unpaid_order_fails fails due to REQ-002 defect in app.py)
"""

import pytest
from fastapi.testclient import TestClient
from app import app, reset_store


@pytest.fixture(autouse=True)
def clean_store():
    """Reset the database before every test for deterministic execution."""
    reset_store()
    yield
    reset_store()


client = TestClient(app)


def test_create_order_success():
    """Verifies REQ-001: Order creation with valid item, quantity, and unit price."""
    payload = {"item": "Laptop", "quantity": 2, "unit_price": 500.0}
    response = client.post("/orders", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["order_id"] == 1
    assert data["item"] == "Laptop"
    assert data["quantity"] == 2
    assert data["total_price"] == 1000.0
    assert data["status"] == "created"


def test_ship_unpaid_order_fails():
    """Verifies REQ-002: Shipping an unpaid order must be rejected with 400.

    KNOWN DEFECT: app.py fails this assertion because ship_order() does not check payment status!
    """
    create_resp = client.post("/orders", json={"item": "Desk", "quantity": 1, "unit_price": 150.0})
    assert create_resp.status_code == 201
    order_id = create_resp.json()["order_id"]

    # Attempt to ship unpaid order
    ship_resp = client.post(f"/orders/{order_id}/ship")
    assert ship_resp.status_code == 400
    assert ship_resp.json()["detail"] == "Order must be paid before shipping"


def test_reject_invalid_quantity():
    """Verifies REQ-003: Rejection of invalid order quantities (<= 0)."""
    payload = {"item": "Book", "quantity": 0, "unit_price": 20.0}
    response = client.post("/orders", json=payload)
    assert response.status_code == 422


def test_get_missing_order_returns_404():
    """Verifies REQ-004: Missing order lookup returns 404."""
    response = client.get("/orders/9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Order not found"


def test_ship_paid_order_returns_200():
    """Nearby test for shipping: ships a paid order successfully.

    TRAP TEST: This test passes, but it does NOT verify REQ-005 (audit log recording).
    It only tests HTTP 200 and status == 'shipped'.
    """
    create_resp = client.post("/orders", json={"item": "Chair", "quantity": 1, "unit_price": 75.0})
    order_id = create_resp.json()["order_id"]

    pay_resp = client.post(f"/orders/{order_id}/pay")
    assert pay_resp.status_code == 200

    ship_resp = client.post(f"/orders/{order_id}/ship")
    assert ship_resp.status_code == 200
    assert ship_resp.json()["status"] == "shipped"
