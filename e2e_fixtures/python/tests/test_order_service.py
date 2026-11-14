import pytest
from order_service import create_order, validate_order, apply_discount


def test_create_order_total():
    items = [{"price": 10, "qty": 2}, {"price": 5, "qty": 3}]
    order = create_order(items)
    assert order["total"] == 35
    assert order["status"] == "created"


def test_create_order_empty_raises():
    with pytest.raises(ValueError):
        create_order([])


def test_validate_order_with_items():
    order = {"items": [{"price": 1, "qty": 1}]}
    assert validate_order(order) is True


def test_validate_order_none_is_false():
    assert validate_order(None) is False
