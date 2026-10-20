"""
app.py for G06 hard_to_find fixture
Implements package shipment, billing clearance, and dispatch rules with vocabulary shift.
"""

AUDIT_RECORDS = []


def ship_package(package_id: str) -> dict:
    """Dispatches package to carrier."""
    return {"package_id": package_id, "status": "shipped", "carrier": "FedEx"}


def mark_payment_cleared(invoice_id: str) -> dict:
    """Settles invoice upon funds transfer."""
    return {"invoice_id": invoice_id, "is_paid": True}


def record_dispatch_audit(package_id: str) -> dict:
    """Persists audit record."""
    AUDIT_RECORDS.append(package_id)
    return {"recorded": True}


def check_dispatch_allowed(is_settled: bool) -> dict:
    """
    Defect: Should reject when is_settled is False with 400,
    but bug causes it to return 200 allowed!
    """
    return {"allowed": True, "status_code": 200}
