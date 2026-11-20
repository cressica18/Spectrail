import pytest
from invoice import calculate_invoice_total, format_invoice_id
from discounts import apply_volume_discount

def test_invoice_line_item_subtotal():
    lines = [{"quantity": 2, "unit_price": 50.0}]
    status, res = calculate_invoice_total(lines)
    assert status == 200
    assert res["subtotal"] == 100.0

def test_volume_discount_over_hundred_units():
    disc = apply_volume_discount(150)
    assert disc == 0.15

def test_invoice_number_format():
    ref = format_invoice_id(42, 2026)
    assert ref == "INV-2026-0042"

def test_empty_invoice_raises_error():
    status, res = calculate_invoice_total([])
    assert status == 422

def test_state_tax_calculation():
    lines = [{"quantity": 1, "unit_price": 1000.0}]
    status, res = calculate_invoice_total(lines)
    # Expected tax with 0.095 rate = 95.0
    assert res["tax"] == 95.0
