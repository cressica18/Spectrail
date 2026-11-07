"""
backend/tests/fixtures/phase6/tests/test_phase6.py
===================================================
Structural unit tests for Phase 6 (interprocedural call graph, CFG, data-flow,
custom assertion helpers). Inspects the phase6 fixture repo and asserts that
call edges resolve across files, nested functions, self./cls. dispatch, and
forward references, and that custom assertion helpers are flagged.
"""

from __future__ import annotations

from pathlib import Path

from backend.app.inspector.ast_inspector import inspect_repository

from ..asserts import assert_equal, assert_true
from ..service import (
    apply_discount,
    caller_uses_later,
    process_order,
    total_price,
)

FIXTURE_DIR = Path(__file__).resolve().parents[1]


def test_total_price():
    result = total_price([10, 20, 30], 0.1)
    assert_equal(result, 66.0)


def test_apply_discount():
    assert_true(apply_discount(100, 20) == 80)


def test_process_order():
    result = process_order(1, 50)
    assert result == 50


def test_caller_uses_later():
    assert caller_uses_later() == 42


def _index():
    return inspect_repository(FIXTURE_DIR)


def _symbol(index, qualname):
    return next(s for s in index.get_symbols() if s.qualname == qualname)


def _test(index, qualname):
    return next(t for t in index.get_tests() if t.qualname == qualname)


def test_call_graph_resolves_self_dispatch():
    index = _index()
    compute = _symbol(index, "Calculator.compute")
    targets = {e["callee_name"]: e["resolved_symbol_id"] for e in compute.call_graph_edges}
    assert targets["add"] == "S:calculator.py::Calculator.add"
    assert targets["subtract"] == "S:calculator.py::Calculator.subtract"
    assert targets["multiply"] == "S:calculator.py::Calculator.multiply"
    assert targets["divide"] == "S:calculator.py::Calculator.divide"


def test_call_graph_resolves_cross_module_imports():
    index = _index()
    helper = _symbol(index, "compute_total_with_nested._helper")
    targets = {e["callee_name"]: e["resolved_symbol_id"] for e in helper.call_graph_edges}
    assert targets["add"] == "S:calc.py::add"


def test_call_graph_resolves_forward_reference():
    index = _index()
    caller = _symbol(index, "caller_uses_later")
    targets = {e["callee_name"]: e["resolved_symbol_id"] for e in caller.call_graph_edges}
    assert targets["later_defined"] == "S:service.py::later_defined"


def test_call_graph_nested_function_not_attributed_to_outer():
    index = _index()
    outer = _symbol(index, "compute_total_with_nested")
    callee_names = {e["callee_name"] for e in outer.call_graph_edges}
    # outer calls its nested helper and total_price, but NOT calc.add directly.
    assert "total_price" in callee_names
    assert "_helper" in callee_names
    assert "add" not in callee_names


def test_call_graph_incoming_and_reverse():
    index = _index()
    total_price = _symbol(index, "total_price")
    assert "S:service.py::compute_total_with_nested" in total_price.call_graph_incoming
    assert "S:service.py::compute_total_with_nested" in index.call_graph_reverse["S:service.py::total_price"]


def test_custom_assertion_helper_flagged():
    index = _index()
    assert _symbol(index, "assert_equal").is_assertion_helper is True
    assert _symbol(index, "assert_true").is_assertion_helper is True
    assert _symbol(index, "total_price").is_assertion_helper is False


def test_test_indirect_assertions_recorded():
    index = _index()
    t = _test(index, "test_total_price")
    helpers = {(a["helper_symbol_id"], a["helper_name"]) for a in t.indirect_assertions}
    assert ("S:asserts.py::assert_equal", "assert_equal") in helpers


def test_cfg_has_loop_and_return_blocks():
    index = _index()
    total_price = _symbol(index, "total_price")
    kinds = {n["kind"] for n in total_price.cfg_nodes}
    assert "loop" in kinds
    assert "return" in kinds
    assert "exit" in kinds
    edge_types = {e["edge_type"] for e in total_price.cfg_edges}
    assert "loop_back" in edge_types
    assert "loop_exit" in edge_types


def test_data_flow_tracks_aug_assign_and_var_to_return():
    index = _index()
    total_price = _symbol(index, "total_price")
    df = total_price.data_flow
    aug = [a for a in df["assignments"] if a["kind"] == "aug_assign"]
    assert aug and aug[0]["var"] == "subtotal" and aug[0]["op"] == "Add"
    vtr = df["var_to_return"]
    assert any(v["var"] == "total" for v in vtr)


def test_data_flow_skips_nested_function_assignments():
    index = _index()
    outer = _symbol(index, "compute_total_with_nested")
    df = outer.data_flow
    vars_ = {a["var"] for a in df["assignments"]}
    # _helper's local `values`/`add` call must not appear in outer's data flow.
    assert "values" not in vars_
