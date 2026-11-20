import pytest
from plan import get_plan_features
from billing import calculate_prorated_upgrade, calculate_refund_credit
from lifecycle import cancel_subscription, reactivate_subscription

def test_upgrade_prorated_billing():
    status, res = calculate_prorated_upgrade(10.0, 30.0, 15)
    assert status == 200
    assert res["charge"] == 10.0

def test_cancel_subscription_sets_status():
    status, res = cancel_subscription("acc_001")
    assert status == 200
    assert res["status"] == "canceled"

def test_reactivate_within_grace_period():
    status, res = reactivate_subscription("acc_002", 14)
    assert status == 200
    assert res["status"] == "active"

def test_downgrade_revokes_features():
    features = get_plan_features("basic")
    assert "sso" not in features
    assert "audit" not in features

def test_cancellation_refund_proration():
    # 6 unused months on 120.0 annual fee should refund 60.0
    refund = calculate_refund_credit(120.0, 6)
    assert refund == 60.0
