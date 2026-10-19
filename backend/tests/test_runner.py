"""
backend/tests/test_runner.py
============================
Unit tests for test execution runner and results parsing.
Validates:
- Structured parsing of results.json from spectrail_plugin
- Distinguishing assertion failures from non-assertion exceptions and timeouts
- Execution mode boundaries (disabled, trusted_only)
"""

from __future__ import annotations

from pathlib import Path

from backend.app.sandbox.modes import ExecutionMode
from backend.app.sandbox.runner import parse_results_json, run_tests
from backend.app.schemas import TestOutcome

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API_DIR = REPO_ROOT / "examples" / "orders_api"


def test_parse_results_json_various_outcomes() -> None:
    raw = {
        "executed": True,
        "total": 4,
        "passed": 1,
        "failed": 2,
        "errors": 1,
        "skipped": 0,
        "items": [
            {
                "nodeid": "tests/test_sample.py::test_pass",
                "outcome": "passed",
                "phase": "call",
                "duration": 0.01,
            },
            {
                "nodeid": "tests/test_sample.py::test_assert_fail",
                "outcome": "failed",
                "phase": "call",
                "exc_type": "AssertionError",
                "is_assertion_failure": True,
                "failing_file": "tests/test_sample.py",
                "failing_line": 42,
                "message_tail": "assert 200 == 400",
                "duration": 0.02,
            },
            {
                "nodeid": "tests/test_sample.py::test_type_error",
                "outcome": "failed",
                "phase": "call",
                "exc_type": "TypeError",
                "is_assertion_failure": False,
                "failing_file": "tests/test_sample.py",
                "failing_line": 55,
                "message_tail": "TypeError: unsupported operand",
                "duration": 0.01,
            },
            {
                "nodeid": "tests/test_sample.py::test_timeout",
                "outcome": "timeout",
                "phase": "call",
                "exc_type": "TimeoutError",
                "is_assertion_failure": False,
                "duration": 15.0,
            },
        ],
        "collection_errors": [],
    }

    results = parse_results_json(raw, exec_mode="docker")
    assert results.executed
    assert results.total == 4
    assert results.passed == 1
    assert results.failed == 2
    assert results.errors == 1

    items = results.items
    assert items[0].outcome == TestOutcome.PASSED
    assert items[1].outcome == TestOutcome.FAILED
    assert items[1].is_assertion_failure
    assert items[1].failing_line == 42

    assert items[2].outcome == TestOutcome.FAILED
    assert not items[2].is_assertion_failure
    assert items[2].exc_type == "TypeError"

    assert items[3].outcome == TestOutcome.TIMEOUT


def test_runner_mode_disabled(tmp_path: Path) -> None:
    results = run_tests(
        repo_dir=ORDERS_API_DIR,
        out_dir=tmp_path / "out",
        mode=ExecutionMode.DISABLED,
    )
    assert not results.executed
    assert results.exec_mode == "disabled"
    assert "disabled" in (results.raw_error or "").lower()


def test_runner_mode_trusted_only_refuses_untrusted_repo(tmp_path: Path) -> None:
    fake_repo = tmp_path / "fake_repo"
    fake_repo.mkdir()
    (fake_repo / "test.py").write_text("print('untrusted')")

    results = run_tests(
        repo_dir=fake_repo,
        out_dir=tmp_path / "out",
        mode=ExecutionMode.TRUSTED_ONLY,
    )
    assert not results.executed
    assert results.exec_mode == "trusted_only"
    assert "not in the trusted allowlist" in (results.raw_error or "").lower()


def test_runner_mode_trusted_only_executes_bundled_orders_api(tmp_path: Path) -> None:
    """The bundled orders_api is trusted and must run cleanly in trusted_only mode."""
    results = run_tests(
        repo_dir=ORDERS_API_DIR,
        out_dir=tmp_path / "out",
        mode=ExecutionMode.TRUSTED_ONLY,
    )
    assert results.executed
    assert results.exec_mode == "trusted_only"
    assert results.total == 5
    assert results.passed == 4
    assert results.failed == 1

    failing_item = next(i for i in results.items if i.outcome == TestOutcome.FAILED)
    assert "test_ship_unpaid_order_fails" in failing_item.nodeid
    assert failing_item.is_assertion_failure
    assert failing_item.failing_line is not None
