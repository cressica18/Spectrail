"""
examples/orders_api/app.py
==========================
In-memory FastAPI application for the orders_api golden fixture.
Deliberately contains one specific defect for verification testing:
- REQ-002: Shipping an order requires it to be in 'paid' status.
  Defect: ship_order() does NOT verify payment status before marking as shipped!
"""

from __future__ import annotations

from typing import Any
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

app = FastAPI(title="Orders API", version="1.0.0")

# In-memory store
ORDERS: dict[int, dict[str, Any]] = {}
AUDIT_LOG: list[dict[str, Any]] = []
_order_id_counter = 0


def reset_store() -> None:
    """Reset the in-memory store between test runs."""
    global _order_id_counter
    ORDERS.clear()
    AUDIT_LOG.clear()
    _order_id_counter = 0


class CreateOrderRequest(BaseModel):
    item: str = Field(..., min_length=1, description="Name of the item")
    quantity: int = Field(..., gt=0, description="Quantity must be positive")
    unit_price: float = Field(..., gt=0.0, description="Unit price must be positive")


class OrderResponse(BaseModel):
    order_id: int
    item: str
    quantity: int
    unit_price: float
    total_price: float
    status: str


@app.post("/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(req: CreateOrderRequest) -> dict[str, Any]:
    """REQ-001: Create an order with valid item, quantity, and unit price."""
    global _order_id_counter
    _order_id_counter += 1
    total = round(req.quantity * req.unit_price, 2)
    order = {
        "order_id": _order_id_counter,
        "item": req.item,
        "quantity": req.quantity,
        "unit_price": req.unit_price,
        "total_price": total,
        "status": "created",
    }
    ORDERS[_order_id_counter] = order
    return order


@app.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(order_id: int) -> dict[str, Any]:
    """REQ-004: Retrieve an order by ID or return 404."""
    if order_id not in ORDERS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )
    return ORDERS[order_id]


@app.post("/orders/{order_id}/pay")
def pay_order(order_id: int) -> dict[str, Any]:
    """Mark an order as paid."""
    if order_id not in ORDERS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )
    order = ORDERS[order_id]
    order["status"] = "paid"
    return {"status": "paid", "order_id": order_id}


@app.post("/orders/{order_id}/ship")
def ship_order(order_id: int) -> dict[str, Any]:
    """Ship an order.

    REQ-002 DEFECT:
    Specification states: 'Shipping requires the order to be paid.
    If the order is unpaid, return 400 Bad Request with detail: Order must be paid before shipping.'
    DEFECT: This implementation omits the payment check and immediately ships!
    """
    if order_id not in ORDERS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )
    order = ORDERS[order_id]

    # DEFECT: Missing `if order["status"] != "paid": raise HTTPException(400, ...)`
    order["status"] = "shipped"

    # REQ-005: Code records an audit entry, but the test does not inspect AUDIT_LOG.
    AUDIT_LOG.append({"event": "order_shipped", "order_id": order_id})

    return {"status": "shipped", "order_id": order_id}
