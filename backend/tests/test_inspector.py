"""
backend/tests/test_inspector.py
===============================
Unit tests for Python AST inspection and EvidenceItem extraction.
Validates:
- Correct evidence prefixes: S: (symbol), T: (test), D: (doc), F: (file)
- Line numbers (1-based exact start and end)
- Assertion statement extraction with code snippets and quotes
- Support for ast.Assert and pytest.raises
- Syntax error handling (warning recorded, no crash)
- Structural links between tests and symbols
"""

from __future__ import annotations

from pathlib import Path

from backend.app.inspector.ast_inspector import inspect_repository
from backend.app.schemas import EvidenceKind

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API_DIR = REPO_ROOT / "examples" / "orders_api"


def test_inspect_orders_api_fixture() -> None:
    index = inspect_repository(ORDERS_API_DIR)

    symbols = index.get_symbols()
    tests = index.get_tests()
    docs = index.get_docs()

    assert len(symbols) >= 4  # create_order, get_order, pay_order, ship_order
    assert len(tests) >= 5    # 5 test functions in test_orders.py
    assert len(docs) >= 1     # requirements.md or EXPECTED.md

    # Check symbol ID format
    create_sym = next(s for s in symbols if "create_order" in (s.qualname or ""))
    assert create_sym.id.startswith("S:")
    assert create_sym.kind == EvidenceKind.SYMBOL
    assert create_sym.start_line is not None
    assert create_sym.end_line is not None
    assert create_sym.start_line <= create_sym.end_line
    assert "/orders" in create_sym.http_endpoints

    # Check test ID format and assertion statements
    unpaid_test = next(t for t in tests if "test_ship_unpaid_order_fails" in (t.qualname or ""))
    assert unpaid_test.id.startswith("T:")
    assert unpaid_test.kind == EvidenceKind.TEST
    assert len(unpaid_test.assertions) >= 2

    # Check assertion line range
    status_assert = next(a for a in unpaid_test.assertions if "status_code == 400" in a.source)
    assert status_assert.line >= unpaid_test.start_line
    assert status_assert.end_line <= unpaid_test.end_line
    assert "assert ship_resp.status_code == 400" in status_assert.quote

    # Check structural links
    assert unpaid_test.id in index.test_to_symbol_links
    linked_symbols = index.test_to_symbol_links[unpaid_test.id]
    assert any("ship_order" in s for s in linked_symbols)


def test_inspector_handles_syntax_error(tmp_path: Path) -> None:
    broken_file = tmp_path / "broken.py"
    broken_file.write_text("def invalid_syntax(:")

    index = inspect_repository(tmp_path)
    assert len(index.warnings) == 1
    assert "Syntax error" in index.warnings[0].message
    assert "broken.py" in index.warnings[0].path


def test_inspector_extracts_pytest_raises(tmp_path: Path) -> None:
    test_file = tmp_path / "tests" / "test_raises.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text(
        "import pytest\n"
        "\n"
        "def test_division_by_zero():\n"
        "    with pytest.raises(ZeroDivisionError):\n"
        "        1 / 0\n"
    )

    index = inspect_repository(tmp_path)
    tests = index.get_tests()
    assert len(tests) == 1
    t = tests[0]
    assert len(t.assertions) == 1
    assert "pytest.raises(ZeroDivisionError)" in t.assertions[0].source
