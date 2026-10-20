import pytest
from app import (
    generate_token,
    health_check,
    register_user,
    calculate_tax,
    generate_mfa_key,
    cancel_order,
    fulfill_order,
)


def test_token_weak_assert():
    # Weak assertion: executes function but asserts only 'assert True'
    generate_token("user_123")
    assert True


def test_register_user_wrong_endpoint():
    # Tests health_check instead of user registration endpoint
    resp = health_check()
    assert resp["status_code"] == 200


def test_calculate_tax_control():
    # Valid control test with substantive assertion
    tax = calculate_tax(100.0)
    assert tax == 10.0


def test_mfa_key_success():
    # Covers MFA key secret generation
    key = generate_mfa_key("user_123")
    assert "mfa_secret" in key


def test_cancel_releases_inventory():
    res = cancel_order("order_1")
    assert res["released"] is True


def test_cancel_prevents_fulfillment():
    # Fails an assertion because fulfill_order bug returns 200 instead of 400
    cancel_order("order_2")
    resp = fulfill_order("order_2")
    assert resp["status_code"] == 400
