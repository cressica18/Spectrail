from app import get_health


def test_health_check_passes():
    res = get_health()
    assert res["status_code"] == 200
    assert res["status"] == "ok"
