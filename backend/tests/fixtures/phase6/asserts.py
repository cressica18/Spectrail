"""Custom assertion helpers used by phase6 tests."""


def assert_equal(actual, expected):
    assert actual == expected, f"expected {expected!r}, got {actual!r}"


def assert_true(value):
    assert value, f"expected truthy, got {value!r}"


def assert_status(response, expected_status):
    assert response.status_code == expected_status
