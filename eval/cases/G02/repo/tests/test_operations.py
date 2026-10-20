import pytest
from app import legacy_batch_operation, sync_data, calculate_metric, execute_slow, ping


@pytest.mark.skip(reason="Legacy batch processing is currently disabled")
def test_legacy_batch():
    res = legacy_batch_operation()
    assert res["archived"] is True


def test_db_sync(broken_db_session):
    res = sync_data(broken_db_session)
    assert res["synced"] is True


def test_calculate_metric_type_error():
    # Calling calculate_metric with mismatched types raises TypeError at call time
    res = calculate_metric(10, "invalid_factor")
    assert res == 10


def test_computation_timeout():
    # Simulates test execution exceeding time limit
    res = execute_slow()
    assert res == 42


def test_ping_control():
    res = ping()
    assert res == "pong"
