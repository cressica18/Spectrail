import pytest
from stock import allocate_stock, release_stock, INVENTORY
from warehouse import find_nearest_location
from orders import process_order_allocation

def test_allocate_in_stock_success():
    INVENTORY["SKU-A"] = 100
    status, res = allocate_stock("SKU-A", 10)
    assert status == 200
    assert res["remaining"] == 90

def test_out_of_stock_raises_error():
    INVENTORY["SKU-B"] = 5
    status, res = allocate_stock("SKU-B", 20)
    assert status == 409

def test_warehouse_selects_nearest_location():
    status, loc = find_nearest_location("SKU-A")
    assert status == 200
    assert loc["name"] == "West Hub"

def test_release_stock_restores_exact_amount():
    INVENTORY["SKU-A"] = 90
    new_stock = release_stock("SKU-A", 10)
    # 90 + 10 should equal 100
    assert new_stock == 100

def test_split_allocation_across_warehouses():
    warehouses = [
        {"name": "W1", "stock": {"SKU-A": 30}},
        {"name": "W2", "stock": {"SKU-A": 50}},
    ]
    allocated, remaining = process_order_allocation("SKU-A", 60, warehouses)
    assert remaining == 0
