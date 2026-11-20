import pytest
from models import CartItem
from pricing import calculate_cart_summary, calculate_tiered_discount
from tax import calculate_sales_tax

def test_cart_subtotal_multiple_items():
    items = [
        CartItem(item_id="1", name="Widget", quantity=2, unit_price=25.0),
        CartItem(item_id="2", name="Gadget", quantity=1, unit_price=50.0),
    ]
    summary = calculate_cart_summary(items)
    assert summary["subtotal"] == 100.0

def test_tiered_discount_ten_percent():
    rate = calculate_tiered_discount(150.0)
    assert rate == 0.10

def test_coupon_and_tier_discount_stacking():
    items = [CartItem(item_id="1", name="Device", quantity=1, unit_price=150.0)]
    summary = calculate_cart_summary(items, coupon_code="SAVE15")
    # 10% tier + 15% coupon = 25% discount on 150.0 -> 37.5 discount
    assert summary["discount_rate"] == 0.25
    assert summary["discount_amount"] == 37.5

def test_empty_cart_summary():
    summary = calculate_cart_summary([])
    assert summary["subtotal"] == 0.0
    assert summary["total"] == 0.0

def test_luxury_tax_surcharge():
    # Luxury items should have 5% base + 10% luxury surcharge = 15% of 600 = 90.0
    tax = calculate_sales_tax(600.0, has_luxury_items=True)
    assert tax == 90.0
