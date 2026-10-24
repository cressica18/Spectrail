"""
backend/tests/test_graph_p9.py
==============================
Focused test suite for Phase 9 (P9): Bounded investigation loop.

Covers:
1. Graph topology wires the investigate node and the continue route.
2. assess_sufficiency routing: continue when unresolved + budget allows;
   done when baseline (max_investigations=0), cap reached, all resolved, or
   a termination reason was already recorded.
3. investigate termination reasons: all_resolved, iteration_cap, llm_error,
   budget_exhausted, stalled.
4. Request validation & dedup: duplicate requests, invalid schema, oversized
   query, invalid list_file (traversal-style), unknown ids.
5. Search / tests_referencing / expand fulfilment extends candidate sets and
   routes to continue when new evidence is found.
6. G08-style (no covering tests) terminates within caps; G07-style injected
   claims are preserved (not wiped) across the investigation loop.
7. Baseline reproducibility with max_investigations=0.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from backend.app.graph.build import build_graph
from backend.app.graph.nodes.assess_sufficiency import (
    node_assess_sufficiency,
    ROUTE_CONTINUE,
    ROUTE_DONE,
    route_after_assess,
)
from backend.app.graph.nodes.investigate import (
    InvestigationRequest,
    InvestigationRequestType,
    node_investigate,
)
from backend.app.inspector.ast_inspector import EvidenceItem, RepositoryIndex
from backend.app.llm.client import LLMBudgetError, LLMError
from backend.app.limits import JobLimits
from backend.app.pipeline import run_verification_pipeline
from backend.app.sandbox.modes import ExecutionMode
from backend.app.schemas import (
    CandidateSet,
    Condition,
    EvidenceKind,
    Requirement,
    RequirementStatus,
    TestResultItem,
    TestOutcome,
    TestResults,
    ValidatedLink,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API_DIR = REPO_ROOT / "examples" / "orders_api"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_index() -> RepositoryIndex:
    """Tiny deterministic index: two tests, one symbol, one structural link.

    test_foo is the "already seen" test (present in candidate sets); test_bar
    is only reachable via the symbol structural link, so it counts as *new*
    evidence during investigation fulfilment.
    """
    index = RepositoryIndex()
    index.items["T:tests/test_x.py::test_foo"] = EvidenceItem(
        id="T:tests/test_x.py::test_foo",
        kind=EvidenceKind.TEST,
        path="tests/test_x.py",
        qualname="test_foo",
        start_line=1,
        end_line=3,
        content="def test_foo():\n    assert result == 1\n",
        assertions=[
            {
                "line": 2,
                "end_line": 2,
                "source": "assert result == 1",
                "quote": "assert result == 1",
            }
        ],
    )
    index.items["T:tests/test_x.py::test_bar"] = EvidenceItem(
        id="T:tests/test_x.py::test_bar",
        kind=EvidenceKind.TEST,
        path="tests/test_x.py",
        qualname="test_bar",
        start_line=5,
        end_line=7,
        content="def test_bar():\n    assert ok is True\n",
        assertions=[
            {
                "line": 6,
                "end_line": 6,
                "source": "assert ok is True",
                "quote": "assert ok is True",
            }
        ],
    )
    index.items["S:app.py::bar"] = EvidenceItem(
        id="S:app.py::bar",
        kind=EvidenceKind.SYMBOL,
        path="app.py",
        qualname="bar",
        start_line=1,
        end_line=2,
        content="def bar():\n    return 1\n",
    )
    index.items["F:app.py"] = EvidenceItem(
        id="F:app.py",
        kind=EvidenceKind.FILE,
        path="app.py",
        qualname=None,
        start_line=1,
        end_line=17,
        content="def apply_discount(amount, tier):\n    return amount\n\ndef generate_invoice(customer_id, items):\n    return {}\n\ndef process_callback(payload):\n    return {}\n",
    )
    index.symbol_to_test_links["S:app.py::bar"] = ["T:tests/test_x.py::test_bar"]
    return index


def _base_state(
    *,
    max_investigations: int = 2,
    iteration: int = 0,
    unresolved_cond_ids: list[str] | None = None,
    covered_cond_ids: list[str] | None = None,
    injected_proposed_claims: list[dict] | None = None,
    seen_request_hashes: list[str] | None = None,
    seen_evidence_ids: list[str] | None = None,
    candidate_sets: dict[str, CandidateSet] | None = None,
    termination_reason: str | None = None,
) -> dict:
    requirements = [
        Requirement(
            id="REQ-001",
            title="R1",
            text="Requirement one",
            conditions=[
                Condition(id="REQ-001.C1", description="condition one"),
                Condition(id="REQ-001.C2", description="condition two"),
            ],
            ambiguity_blocked=False,
        )
    ]
    validated_links: list[ValidatedLink] = []
    if covered_cond_ids:
        for cid in covered_cond_ids:
            validated_links.append(
                ValidatedLink(
                    condition_id=cid,
                    evidence_id="T:tests/test_x.py::test_foo",
                    relation="asserts",
                    assertion_quote="assert result == 1",
                )
            )

    cs: dict[str, CandidateSet] = {}
    for cond in requirements[0].conditions:
        cs[cond.id] = CandidateSet(
            condition_id=cond.id,
            test_ids=["T:tests/test_x.py::test_foo"],
            all_candidate_ids=["T:tests/test_x.py::test_foo"],
        )
    if candidate_sets:
        cs.update(candidate_sets)

    state: dict = {
        "requirements": requirements,
        "index": _make_index(),
        "candidate_sets": cs,
        "validated_links": validated_links,
        "limits": JobLimits(),
        "max_investigations": max_investigations,
        "investigation_iteration": iteration,
        "investigation_termination_reason": termination_reason,
        "seen_request_hashes": seen_request_hashes or [],
        "seen_evidence_ids": seen_evidence_ids or ["T:tests/test_x.py::test_foo"],
        "investigation_requests": [],
        "investigation_fulfilled": [],
        "completed_stages": [],
        "trace_events": [],
        "errors": [],
    }
    if injected_proposed_claims is not None:
        state["injected_proposed_claims"] = injected_proposed_claims
    # Unresolved = verifiable conditions without an asserts link
    unresolved = [
        c.id
        for c in requirements[0].conditions
        if c.id not in set(covered_cond_ids or [])
    ]
    state["_unresolved_expect"] = unresolved
    return state


# ---------------------------------------------------------------------------
# 1. Graph topology
# ---------------------------------------------------------------------------

def test_graph_topology_includes_investigate_node():
    graph = build_graph()
    assert graph is not None
    expected_nodes = {
        "ingest",
        "index_repo",
        "extract_requirements",
        "run_tests",
        "retrieve_candidates",
        "link_evidence",
        "validate_evidence",
        "assess_sufficiency",
        "investigate",
        "compute_status",
        "build_report",
        "finalize_partial",
    }
    assert expected_nodes.issubset(set(graph.nodes.keys()))


# ---------------------------------------------------------------------------
# 2. assess_sufficiency routing
# ---------------------------------------------------------------------------

def test_assess_sufficiency_baseline_routes_done():
    state = _base_state(max_investigations=0, covered_cond_ids=["REQ-001.C1"])
    update = node_assess_sufficiency(state)
    assert update["_assess_route"] == ROUTE_DONE
    assert route_after_assess(update) == ROUTE_DONE


def test_assess_sufficiency_continues_when_unresolved_and_budget():
    state = _base_state(max_investigations=2, iteration=0)
    update = node_assess_sufficiency(state)
    assert update["_assess_route"] == ROUTE_CONTINUE
    assert route_after_assess(update) == ROUTE_CONTINUE


def test_assess_sufficiency_stops_at_iteration_cap():
    state = _base_state(max_investigations=2, iteration=2)
    update = node_assess_sufficiency(state)
    assert update["_assess_route"] == ROUTE_DONE
    assert update["investigation_termination_reason"] == "iteration_cap"


def test_assess_sufficiency_stops_when_all_resolved():
    state = _base_state(max_investigations=2, iteration=0, covered_cond_ids=["REQ-001.C1", "REQ-001.C2"])
    update = node_assess_sufficiency(state)
    assert update["_assess_route"] == ROUTE_DONE
    assert update["investigation_termination_reason"] == "all_resolved"


def test_assess_sufficiency_respects_recorded_termination_reason():
    state = _base_state(
        max_investigations=2,
        iteration=0,
        termination_reason="stalled",
    )
    update = node_assess_sufficiency(state)
    assert update["_assess_route"] == ROUTE_DONE
    assert update["investigation_termination_reason"] == "investigation_stopped:stalled"


# ---------------------------------------------------------------------------
# 3. investigate termination reasons
# ---------------------------------------------------------------------------

def test_investigate_all_resolved_terminates():
    state = _base_state(max_investigations=2, iteration=0, covered_cond_ids=["REQ-001.C1", "REQ-001.C2"])
    result = node_investigate(state)
    assert result["investigation_termination_reason"] == "all_resolved"


def test_investigate_iteration_cap_terminates():
    state = _base_state(max_investigations=2, iteration=2)
    result = node_investigate(state)
    assert result["investigation_termination_reason"] == "iteration_cap"


def test_investigate_llm_error_terminates():
    state = _base_state(max_investigations=2, iteration=0)
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        side_effect=LLMError("boom"),
    ):
        result = node_investigate(state)
    assert result["investigation_termination_reason"] == "llm_error"


def test_investigate_budget_exhausted_terminates():
    state = _base_state(max_investigations=2, iteration=0)
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        side_effect=LLMBudgetError("budget exhausted"),
    ):
        result = node_investigate(state)
    assert result["investigation_termination_reason"] == "budget_exhausted"


def test_investigate_stalled_when_no_new_evidence():
    state = _base_state(max_investigations=2, iteration=0)
    # Both requests rejected (empty queries) -> no new evidence -> stalled
    response = {
        "requests": [
            {"type": "search", "args": {"query": "", "kind": "test"}},  # EMPTY_QUERY
            {"type": "search", "args": {"query": "   ", "kind": "test"}},  # INVALID_QUERY
        ]
    }
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    assert result["investigation_termination_reason"] == "stalled"
    assert result["investigation_iteration"] == 1
    rejected = [e for e in result["trace_events"] if e.get("type") == "request_rejected"]
    assert len(rejected) == 2


# ---------------------------------------------------------------------------
# 4. Request validation & dedup
# ---------------------------------------------------------------------------

def test_investigate_duplicate_request_rejected():
    state = _base_state(max_investigations=2, iteration=0)
    req = InvestigationRequest(
        type=InvestigationRequestType.SEARCH,
        args={"query": "foo", "kind": "test"},
    )
    state["seen_request_hashes"] = [req.request_hash()]
    response = {"requests": [req.model_dump()]}
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    rejected = [e for e in result["trace_events"] if e.get("type") == "request_rejected"]
    assert len(rejected) == 1
    assert rejected[0]["reason_code"] == "DUPLICATE_REQUEST"
    assert result["investigation_termination_reason"] == "stalled"


def test_investigate_invalid_schema_request_rejected():
    state = _base_state(max_investigations=2, iteration=0)
    response = {
        "requests": [{"type": "not-a-real-type", "args": {}}]  # fails enum validation
    }
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    rejected = [e for e in result["trace_events"] if e.get("type") == "request_invalid"]
    assert len(rejected) == 1


def test_investigate_oversized_query_rejected():
    state = _base_state(max_investigations=2, iteration=0)
    long_query = " ".join(f"word{i}" for i in range(20))  # > 12 tokens
    response = {"requests": [{"type": "search", "args": {"query": long_query, "kind": "test"}}]}
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    rejected = [e for e in result["trace_events"] if e.get("type") == "request_rejected"]
    assert len(rejected) == 1
    assert rejected[0]["reason_code"] == "QUERY_TOO_LONG"


def test_investigate_list_file_unknown_id_rejected():
    state = _base_state(max_investigations=2, iteration=0)
    response = {"requests": [{"type": "list_file", "args": {"file_id": "F:nonexistent.py"}}]}
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    rejected = [e for e in result["trace_events"] if e.get("type") == "request_rejected"]
    assert len(rejected) == 1
    assert rejected[0]["reason_code"] == "UNKNOWN_ID"


def test_investigate_traversal_like_file_id_rejected():
    state = _base_state(max_investigations=2, iteration=0)
    response = {"requests": [{"type": "list_file", "args": {"file_id": "../../etc/passwd"}}]}
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    rejected = [e for e in result["trace_events"] if e.get("type") == "request_rejected"]
    assert any(e["reason_code"] == "INVALID_FILE_ID" for e in rejected)


# ---------------------------------------------------------------------------
# 5. Fulfilment extends candidate sets and continues
# ---------------------------------------------------------------------------

def test_investigate_tests_referencing_fulfills_and_continues():
    state = _base_state(max_investigations=2, iteration=0)
    # test_foo already seen; ensure it's NOT in seen_evidence_ids so it counts as new
    state["seen_evidence_ids"] = []
    response = {
        "requests": [
            {
                "type": "tests_referencing",
                "args": {"symbol_id": "S:app.py::bar"},
            }
        ]
    }
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    assert result["investigation_termination_reason"] is None  # continue
    assert result["investigation_iteration"] == 1
    new_ids = result["candidate_sets"]["REQ-001.C1"].all_candidate_ids
    assert "T:tests/test_x.py::test_foo" in new_ids
    accepted = [e for e in result["trace_events"] if e.get("type") == "request_fulfilled"]
    assert len(accepted) == 1


def test_investigate_expand_fulfills_without_adding_new_ids():
    state = _base_state(max_investigations=2, iteration=0)
    state["seen_evidence_ids"] = []  # test_foo not yet seen
    response = {"requests": [{"type": "expand", "args": {"evidence_id": "T:tests/test_x.py::test_foo"}}]}
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    assert result["investigation_termination_reason"] is None
    fulfilled = [e for e in result["trace_events"] if e.get("type") == "request_fulfilled"]
    assert len(fulfilled) == 1
    assert fulfilled[0]["new_evidence_ids"] == ["T:tests/test_x.py::test_foo"]


def test_investigate_zero_requests_terminates():
    state = _base_state(max_investigations=2, iteration=0)
    response = {"requests": []}
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    assert result["investigation_termination_reason"] == "stalled"


# ---------------------------------------------------------------------------
# Regression: nested args schema alignment (fixes flat-proposal rejection)
# ---------------------------------------------------------------------------

def test_investigate_valid_nested_args_accepted():
    """Valid nested {"type": ..., "args": {...}} requests pass schema validation."""
    state = _base_state(max_investigations=2, iteration=0)
    state["seen_evidence_ids"] = []  # test_bar not yet seen, so expand is accepted
    response = {
        "requests": [
            {"type": "search", "args": {"query": "discount test", "kind": "test"}},
            {"type": "expand", "args": {"evidence_id": "T:tests/test_x.py::test_bar"}},
            {"type": "tests_referencing", "args": {"symbol_id": "S:app.py::bar"}},
            {"type": "list_file", "args": {"file_id": "F:app.py"}},
        ]
    }
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    invalid = [e for e in result["trace_events"] if e.get("type") == "request_invalid"]
    assert len(invalid) == 0, f"Unexpected schema rejections: {invalid}"
    accepted = [e for e in result["trace_events"] if e.get("type") == "request_fulfilled"]
    assert len(accepted) >= 1
    assert result["investigation_termination_reason"] != "stalled"


def test_investigate_flat_args_rejected():
    """Flat top-level fields (missing "args" wrapper) are safely rejected, no network."""
    state = _base_state(max_investigations=2, iteration=0)
    response = {
        "requests": [
            {"type": "search", "query": "discount test", "kind": "test"},
            {"type": "expand", "evidence_id": "T:tests/test_x.py::test_bar"},
            {"type": "tests_referencing", "symbol_id": "S:app.py::bar"},
            {"type": "list_file", "file_id": "F:app.py"},
        ]
    }
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    invalid = [e for e in result["trace_events"] if e.get("type") == "request_invalid"]
    assert len(invalid) == 4
    for ev in invalid:
        assert ev.get("reason") is not None
    accepted = [e for e in result["trace_events"] if e.get("type") == "request_fulfilled"]
    assert len(accepted) == 0
    assert result["investigation_termination_reason"] == "stalled"


# ---------------------------------------------------------------------------
# Regression: investigation fulfillment returns zero new evidence in no-tests repos
# ---------------------------------------------------------------------------

def test_investigate_search_zero_when_no_tests():
    """Search with kind='test' on an index with symbols but no tests returns zero candidates."""
    index = RepositoryIndex()
    index.items["S:app.py::bar"] = EvidenceItem(
        id="S:app.py::bar",
        kind=EvidenceKind.SYMBOL,
        path="app.py",
        qualname="bar",
        start_line=1,
        end_line=2,
        content="def bar():\n    return 1\n",
    )
    state = _base_state(max_investigations=2, iteration=0)
    state["index"] = index
    state["seen_evidence_ids"] = ["S:app.py::bar"]
    response = {
        "requests": [{"type": "search", "args": {"query": "discount", "kind": "test"}}]
    }
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    invalid = [e for e in result["trace_events"] if e.get("type") == "request_invalid"]
    assert len(invalid) == 0
    fulfilled = [e for e in result["trace_events"] if e.get("type") == "request_fulfilled"]
    assert len(fulfilled) == 1
    assert fulfilled[0]["new_evidence_ids"] == []
    assert result["investigation_termination_reason"] is None


def test_investigate_tests_referencing_zero_when_no_tests():
    """tests_referencing a valid symbol in a repo with no tests returns zero results."""
    index = RepositoryIndex()
    index.items["S:app.py::bar"] = EvidenceItem(
        id="S:app.py::bar",
        kind=EvidenceKind.SYMBOL,
        path="app.py",
        qualname="bar",
        start_line=1,
        end_line=2,
        content="def bar():\n    return 1\n",
    )
    state = _base_state(max_investigations=2, iteration=0)
    state["index"] = index
    state["seen_evidence_ids"] = []
    response = {
        "requests": [
            {"type": "tests_referencing", "args": {"symbol_id": "S:app.py::bar"}}
        ]
    }
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    invalid = [e for e in result["trace_events"] if e.get("type") == "request_invalid"]
    assert len(invalid) == 0
    fulfilled = [e for e in result["trace_events"] if e.get("type") == "request_fulfilled"]
    assert len(fulfilled) == 1
    assert fulfilled[0]["new_evidence_ids"] == []
    assert fulfilled[0]["detail"] == "Found 0 test(s) referencing symbol 'S:app.py::bar'."


def test_investigate_list_file_zero_when_all_symbols_seen():
    """list_file returns zero NEW symbols when all symbols are already in seen_evidence_ids."""
    index = RepositoryIndex()
    index.items["F:app.py"] = EvidenceItem(
        id="F:app.py",
        kind=EvidenceKind.FILE,
        path="app.py",
        qualname=None,
        start_line=1,
        end_line=17,
        content="def apply_discount(amount, tier):\n    return amount\n",
    )
    index.items["S:app.py::bar"] = EvidenceItem(
        id="S:app.py::bar",
        kind=EvidenceKind.SYMBOL,
        path="app.py",
        qualname="bar",
        start_line=1,
        end_line=2,
        content="def bar():\n    return 1\n",
    )
    state = _base_state(max_investigations=2, iteration=0)
    state["index"] = index
    state["seen_evidence_ids"] = ["S:app.py::bar"]
    response = {
        "requests": [{"type": "list_file", "args": {"file_id": "F:app.py"}}]
    }
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    invalid = [e for e in result["trace_events"] if e.get("type") == "request_invalid"]
    assert len(invalid) == 0
    fulfilled = [e for e in result["trace_events"] if e.get("type") == "request_fulfilled"]
    assert len(fulfilled) == 1
    assert fulfilled[0]["new_evidence_ids"] == []
    assert fulfilled[0]["detail"].startswith("File 'app.py': 0 symbol(s)")


def test_investigate_requests_made_vs_accepted():
    """requests_made counts schema-valid requests; requests_accepted counts only accepted ones."""
    req_dup = InvestigationRequest(
        type=InvestigationRequestType.SEARCH,
        args={"query": "dup test", "kind": "test"},
    )
    state = _base_state(max_investigations=2, iteration=0)
    state["seen_request_hashes"] = [req_dup.request_hash()]
    response = {
        "requests": [
            {"type": "search", "args": {"query": "dup test", "kind": "test"}},
            {"type": "search", "args": {"query": "dup test", "kind": "test"}},
            {"type": "tests_referencing", "args": {"symbol_id": "S:app.py::bar"}},
        ]
    }
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    invalid = [e for e in result["trace_events"] if e.get("type") == "request_invalid"]
    assert len(invalid) == 0
    node_end = [
        e
        for e in result["trace_events"]
        if e.get("type") == "node_end" and e.get("stage") == "investigate"
    ]
    assert len(node_end) == 1
    assert node_end[0]["requests_made"] == 3
    assert node_end[0]["requests_accepted"] == 1
    duplicates = [
        e for e in result["trace_events"] if e.get("reason_code") == "DUPLICATE_REQUEST"
    ]
    assert len(duplicates) == 2


# ---------------------------------------------------------------------------
# Regression: investigation loop on a repository containing real tests (G01)
# ---------------------------------------------------------------------------

def test_investigation_on_repo_with_tests(tmp_path: Path):
    """Investigation loop on G01 (repo with real test files) with max_investigations=2.

    Exercises real repository indexing, retrieval, investigation request
    validation/fulfillment, evidence validation, and deterministic status
    computation. complete_json is mocked so zero live API calls are made.
    """
    from backend.app.llm.prompts import V_EXTRACT, V_INVESTIGATE

    G01_DIR = REPO_ROOT / "eval" / "cases" / "G01"
    req_text = (G01_DIR / "requirements.md").read_text(encoding="utf-8")

    extraction_response = {
        "requirements": [
            {
                "id": "REQ-001",
                "title": "Order Creation",
                "text": "The system must allow clients to create new orders with valid item details.",
                "ambiguity_blocked": False,
                "ambiguity_note": None,
                "conditions": [
                    {
                        "id": "REQ-001.C1",
                        "description": "POST /orders creates an order and returns HTTP 201 Created.",
                        "source_phrase": "POST `/orders` with a non-empty item name, positive quantity, and positive unit price must create an order with status `created` and return HTTP 201 Created.",
                        "non_verifiable": False,
                        "ambiguity_note": None,
                    },
                    {
                        "id": "REQ-001.C2",
                        "description": "The response includes total_price calculated as quantity * unit_price.",
                        "source_phrase": "The response must include `total_price` calculated accurately as `quantity * unit_price`.",
                        "non_verifiable": False,
                        "ambiguity_note": None,
                    },
                ],
            },
            {
                "id": "REQ-002",
                "title": "Unpaid Order Shipping Rejection",
                "text": "The system must ensure that only paid orders can be shipped.",
                "ambiguity_blocked": False,
                "ambiguity_note": None,
                "conditions": [
                    {
                        "id": "REQ-002.C1",
                        "description": "Shipping an unpaid order returns HTTP 400.",
                        "source_phrase": "POST `/orders/{order_id}/ship` for an unpaid order must be rejected with HTTP 400 Bad Request and detail `Order must be paid before shipping`.",
                        "non_verifiable": False,
                        "ambiguity_note": None,
                    },
                ],
            },
            {
                "id": "REQ-003",
                "title": "Quantity Validation",
                "text": "The system must validate order quantities upon creation.",
                "ambiguity_blocked": False,
                "ambiguity_note": None,
                "conditions": [
                    {
                        "id": "REQ-003.C1",
                        "description": "POST /orders with quantity less than or equal to 0 returns HTTP 422.",
                        "source_phrase": "POST `/orders` with quantity less than or equal to 0 must be rejected with HTTP 422 Unprocessable Entity.",
                        "non_verifiable": False,
                        "ambiguity_note": None,
                    },
                ],
            },
            {
                "id": "REQ-004",
                "title": "Missing Order Handling",
                "text": "The system must handle queries for non-existent orders cleanly.",
                "ambiguity_blocked": False,
                "ambiguity_note": None,
                "conditions": [
                    {
                        "id": "REQ-004.C1",
                        "description": "GET /orders/{order_id} with unknown order_id returns HTTP 404.",
                        "source_phrase": "GET `/orders/{order_id}` with an unknown `order_id` must return HTTP 404 Not Found with detail `Order not found`.",
                        "non_verifiable": False,
                        "ambiguity_note": None,
                    },
                ],
            },
            {
                "id": "REQ-005",
                "title": "Shipping Audit Logging",
                "text": "The system must maintain an audit trail for fulfillment events.",
                "ambiguity_blocked": False,
                "ambiguity_note": None,
                "conditions": [
                    {
                        "id": "REQ-005.C1",
                        "description": "When an order is shipped, an audit log record is stored.",
                        "source_phrase": "When an order is shipped, an audit log record must be stored with event `order_shipped` and the associated `order_id`.",
                        "non_verifiable": False,
                        "ambiguity_note": None,
                    },
                ],
            },
            {
                "id": "REQ-006",
                "title": "System Responsiveness",
                "text": "The system must maintain performance and handle loads gracefully.",
                "ambiguity_blocked": True,
                "ambiguity_note": "Responsiveness and concurrent load handling are subjective.",
                "conditions": [
                    {
                        "id": "REQ-006.C1",
                        "description": "The service should respond quickly under peak conditions.",
                        "source_phrase": "The service should respond quickly and handle concurrent requests gracefully under peak conditions.",
                        "non_verifiable": True,
                        "ambiguity_note": "The terms 'quickly' and 'handle concurrent requests gracefully' are subjective and not measurable.",
                    },
                ],
            },
        ]
    }

    investigation_response = {
        "requests": [
            {"type": "tests_referencing", "args": {"symbol_id": "S:app.py::ship_order"}},
            {"type": "search", "args": {"query": "audit log shipped order_id", "kind": "test"}},
        ]
    }

    def mock_complete_json(system, user, prompt_version, **kwargs):
        if prompt_version == V_EXTRACT:
            return extraction_response
        if prompt_version == V_INVESTIGATE:
            return investigation_response
        return {"requests": []}

    mock = MagicMock(side_effect=mock_complete_json)
    with patch(
        "backend.app.graph.nodes.extract.complete_json", mock
    ), patch(
        "backend.app.graph.nodes.investigate.complete_json", mock
    ):
        report = run_verification_pipeline(
            requirements_text=req_text,
            zip_bytes=None,
            repo_dir_override=G01_DIR / "repo",
            exec_mode=ExecutionMode.TRUSTED_ONLY,
            data_dir=tmp_path / "data",
            max_investigations=2,
            job_id="g01-investigation-regression",
        )

    # Final statuses match deterministic G01 baseline (investigation does not fabricate evidence)
    assert report.summary.total_requirements == 6
    assert report.summary.verified_count == 3
    assert report.summary.failed_count == 1
    assert report.summary.unverified_count == 2

    req_map = {r.req_id: r for r in report.requirements}
    assert req_map["REQ-001"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-002"].status == RequirementStatus.FAILED
    assert req_map["REQ-003"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-004"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-005"].status == RequirementStatus.UNVERIFIED
    assert req_map["REQ-006"].status == RequirementStatus.UNVERIFIED

    # Investigation node was reached (max_investigations=2 > 0, unresolved conditions exist)
    assert report.investigation_termination_reason is not None
    assert report.investigation_termination_reason != "baseline_no_investigations"

    # Valid nested args accepted — no schema_validation_failed events
    assert report.investigation_requests_invalid == 0
    assert report.investigation_requests_accepted >= 1


# ---------------------------------------------------------------------------
# 6. Injected claims preserved across loop (G07-style regression)
# ---------------------------------------------------------------------------

def test_investigate_does_not_wipe_injected_proposed_claims():
    state = _base_state(max_investigations=2, iteration=0)
    injected = [
        {
            "condition_id": "REQ-001.C1",
            "evidence_id": "T:tests/test_fake.py::test_magic",
            "relation": "asserts",
            "assertion_quote": "assert magic == True",
        }
    ]
    state["injected_proposed_claims"] = injected
    response = {"requests": []}
    with patch(
        "backend.app.graph.nodes.investigate.complete_json",
        return_value=response,
    ):
        result = node_investigate(state)
    # investigate returns a partial update without injected_proposed_claims,
    # so the injected claims are preserved by the state merge (not clobbered).
    assert "injected_proposed_claims" not in result


def test_pipeline_g07_agentic_all_unverified_with_rejections():
    """G07 adversarial claims: agentic loop keeps every requirement Unverified
    with deterministic rejections (regression test for the proposed_claims wipe bug)."""
    case_dir = REPO_ROOT / "eval" / "cases" / "G07"
    req_text = (case_dir / "requirements.md").read_text(encoding="utf-8")
    import json

    claims = json.loads((case_dir / "adversarial_claims.json").read_text(encoding="utf-8"))

    report = run_verification_pipeline(
        requirements_text=req_text,
        zip_bytes=None,
        repo_dir_override=case_dir / "repo",
        exec_mode=ExecutionMode.TRUSTED_ONLY,
        data_dir=Path("/tmp/g07_p9_regression"),
        proposed_claims=claims,
        max_investigations=2,
        job_id="g07-p9-regression",
    )

    for r in report.requirements:
        assert r.status == RequirementStatus.UNVERIFIED, f"{r.req_id} unexpectedly {r.status}"
        assert r.reason_code is not None
    assert len(report.validated_links) == 0
    assert len(report.rejected_claims) == len(claims)


# ---------------------------------------------------------------------------
# 7. G08 terminates within caps (no tests)
# ---------------------------------------------------------------------------

def test_g08_terminates_within_caps():
    case_dir = REPO_ROOT / "eval" / "cases" / "G08"
    req_text = (case_dir / "requirements.md").read_text(encoding="utf-8")
    report = run_verification_pipeline(
        requirements_text=req_text,
        zip_bytes=None,
        repo_dir_override=case_dir / "repo",
        exec_mode=ExecutionMode.TRUSTED_ONLY,
        data_dir=Path("/tmp/g08_p9"),
        max_investigations=2,
        job_id="g08-p9",
    )
    assert report.summary.total_requirements > 0
    # Every requirement Unverified (no covering tests), none Verified
    assert report.summary.verified_count == 0
    assert report.summary.unverified_count == report.summary.total_requirements


# ---------------------------------------------------------------------------
# 8. Baseline reproducibility
# ---------------------------------------------------------------------------

def test_baseline_max_investigations_zero_rejects_loop():
    case_dir = REPO_ROOT / "eval" / "cases" / "G01"
    req_text = (case_dir / "requirements.md").read_text(encoding="utf-8")
    report = run_verification_pipeline(
        requirements_text=req_text,
        zip_bytes=None,
        repo_dir_override=case_dir / "repo",
        exec_mode=ExecutionMode.TRUSTED_ONLY,
        data_dir=Path("/tmp/g01_baseline_p9"),
        max_investigations=0,
        job_id="g01-baseline-p9",
    )
    assert report.summary.total_requirements == 6
    assert report.summary.verified_count == 3
    assert report.summary.failed_count == 1
    assert report.summary.unverified_count == 2
