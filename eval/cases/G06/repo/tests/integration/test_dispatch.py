import pytest
from app import ship_package, check_dispatch_allowed


def test_proc_step_alpha():
    # Integration test with uninformative name covering carrier package dispatch
    res = ship_package("PKG-101")
    assert res["status"] == "shipped"


def test_proc_unsettled_fails():
    # Integration test covering prevention of unsettled dispatch; fails because bug returns 200
    res = check_dispatch_allowed(is_settled=False)
    assert res["status_code"] == 400
