import pytest
from app import mark_payment_cleared


def test_flow_stage_beta():
    # Integration test covering invoice settlement confirmation
    res = mark_payment_cleared("INV-202")
    assert res["is_paid"] is True
