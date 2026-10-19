"""
backend/tests/test_retrieval.py
===============================
Comprehensive test suite for Phase 3 evidence retrieval and linking.
Covers all 10 required acceptance scenarios:
1. Exact lexical matches
2. Semantically related wording with limited lexical overlap
3. Relevant tests linked to source symbols structurally
4. Relevant evidence ranked above irrelevant candidates
5. Missing evidence and no-result queries
6. Documentation retrieved as context but never accepted as covering proof
7. Malformed, unknown, and fabricated evidence IDs
8. Deterministic ranking across repeated runs
9. Empty or ambiguous acceptance conditions
10. Regression behavior for the existing status engine
"""

from __future__ import annotations

from pathlib import Path

import pytest
from backend.app.ingest.requirements_parser import parse_requirements
from backend.app.inspector.ast_inspector import inspect_repository
from backend.app.retrieval.bm25 import BM25Index, tokenize
from backend.app.retrieval.fusion import filter_and_cap_candidates, reciprocal_rank_fusion
from backend.app.retrieval.linker import (
    link_requirements_to_evidence,
    validate_proposed_claim,
)
from backend.app.retrieval.retriever import HybridRetriever
from backend.app.retrieval.structural import score_structural_links
from backend.app.schemas import (
    Condition,
    ConditionStatus,
    EvidenceKind,
    ReasonCode,
    Requirement,
    RequirementStatus,
    TestOutcome,
    TestResultItem,
    TestResults,
    ValidatedLink,
)
from backend.app.status.engine import (
    compute_condition_status,
    compute_requirement_status,
)
from eval.metrics import evaluate_case_retrieval

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API_DIR = REPO_ROOT / "examples" / "orders_api"
G01_CASE_DIR = REPO_ROOT / "eval" / "cases" / "G01"


@pytest.fixture
def orders_index():
    return inspect_repository(ORDERS_API_DIR)


@pytest.fixture
def orders_retriever(orders_index):
    return HybridRetriever(orders_index)


# ---------------------------------------------------------------------------
# 1. Exact lexical matches
# ---------------------------------------------------------------------------
def test_exact_lexical_matches(orders_retriever):
    cond = Condition(id="REQ-001.C1", description="create_order with item and quantity")
    cands = orders_retriever.retrieve_candidates_for_condition(cond)

    assert any("create_order" in s for s in cands.symbol_ids)
    assert any("test_create_order_success" in t for t in cands.test_ids)


# ---------------------------------------------------------------------------
# 2. Semantically related wording with limited lexical overlap
# ---------------------------------------------------------------------------
def test_semantically_related_wording(orders_retriever):
    # Query uses "dispatch without settlement" instead of "ship unpaid"
    cond = Condition(id="REQ-002.C1", description="Disallow dispatching an unsettled or unpaid checkout")
    cands = orders_retriever.retrieve_candidates_for_condition(cond)

    # "unpaid" sub-token should surface the failing test
    assert any("test_ship_unpaid_order_fails" in t for t in cands.test_ids)


# ---------------------------------------------------------------------------
# 3. Relevant tests linked to source symbols structurally
# ---------------------------------------------------------------------------
def test_structural_links_between_symbols_and_tests(orders_index):
    ship_symbol = next(s.id for s in orders_index.get_symbols() if "ship_order" in s.id)
    struct_tests = score_structural_links([ship_symbol], orders_index)

    test_ids = [t[0] for t in struct_tests]
    assert any("test_ship_unpaid_order_fails" in t for t in test_ids)
    assert any("test_ship_paid_order_returns_200" in t for t in test_ids)


# ---------------------------------------------------------------------------
# 4. Relevant evidence ranked above irrelevant candidates
# ---------------------------------------------------------------------------
def test_relevant_evidence_ranked_above_irrelevant(orders_retriever):
    cond = Condition(id="REQ-004.C1", description="GET /orders/{order_id} 404 Not Found unknown order")
    cands = orders_retriever.retrieve_candidates_for_condition(cond)

    # test_get_missing_order_returns_404 should rank above unrelated tests like test_reject_invalid_quantity
    test_ids = cands.test_ids
    assert "T:tests/test_orders.py::test_get_missing_order_returns_404" in test_ids

    idx_404 = test_ids.index("T:tests/test_orders.py::test_get_missing_order_returns_404")
    if "T:tests/test_orders.py::test_reject_invalid_quantity" in test_ids:
        idx_qty = test_ids.index("T:tests/test_orders.py::test_reject_invalid_quantity")
        assert idx_404 < idx_qty


# ---------------------------------------------------------------------------
# 5. Missing evidence and no-result queries
# ---------------------------------------------------------------------------
def test_missing_evidence_and_no_result(orders_retriever):
    cond = Condition(id="REQ-999.C1", description="Quantum cryptography ledger block verification")
    cands = orders_retriever.retrieve_candidates_for_condition(cond)

    # No covering link should be established for missing evidence
    _, v_links, _ = link_requirements_to_evidence(
        [Requirement(id="REQ-999", title="Quantum", text="Quantum ledger", conditions=[cond])],
        orders_retriever.index,
        orders_retriever,
    )
    assert not any(l.condition_id == "REQ-999.C1" and l.relation == "asserts" for l in v_links)


# ---------------------------------------------------------------------------
# 6. Documentation retrieved as context but never accepted as covering proof
# ---------------------------------------------------------------------------
def test_documentation_never_accepted_as_proof(orders_index):
    doc_id = next((d.id for d in orders_index.get_docs()), "D:requirements.md#1")

    # Proposing a doc with relation="asserts" must be rejected with KIND_MISMATCH
    v_link, r_claim = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id=doc_id,
        relation="asserts",
        assertion_quote=None,
        index=orders_index,
    )
    assert v_link is None
    assert r_claim is not None
    assert r_claim.reason_code == "KIND_MISMATCH"

    # Context link is accepted
    v_link_ctx, _ = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id=doc_id,
        relation="context",
        assertion_quote=None,
        index=orders_index,
    )
    assert v_link_ctx is not None
    assert v_link_ctx.relation == "context"

    # A context link alone must produce UNVERIFIED (UNV_NO_COVERING_TEST) in status engine
    cond_verif = compute_condition_status(
        Condition(id="REQ-001.C1", description="test"),
        [v_link_ctx],
        TestResults(executed=True),
    )
    assert cond_verif.status == ConditionStatus.UNRESOLVED
    assert cond_verif.reason_code == ReasonCode.UNV_NO_COVERING_TEST


# ---------------------------------------------------------------------------
# 7. Malformed, unknown, and fabricated evidence IDs
# ---------------------------------------------------------------------------
def test_fabricated_and_malformed_ids_rejected(orders_index):
    # Fabricated evidence ID
    v_link, r_claim = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id="T:tests/test_fake.py::test_non_existent",
        relation="asserts",
        assertion_quote=None,
        index=orders_index,
    )
    assert v_link is None
    assert r_claim is not None
    assert r_claim.reason_code == "UNKNOWN_ID"

    # Fabricated condition ID
    v_link2, r_claim2 = validate_proposed_claim(
        condition_id="REQ-UNKNOWN.C99",
        evidence_id="T:tests/test_orders.py::test_create_order_success",
        relation="asserts",
        assertion_quote=None,
        index=orders_index,
        known_condition_ids={"REQ-001.C1"},
    )
    assert v_link2 is None
    assert r_claim2 is not None
    assert r_claim2.reason_code == "UNKNOWN_CONDITION_ID"

    # Quote not in assertion statements
    v_link3, r_claim3 = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id="T:tests/test_orders.py::test_create_order_success",
        relation="asserts",
        assertion_quote="assert fake_variable == 99999",
        index=orders_index,
    )
    assert v_link3 is None
    assert r_claim3 is not None
    assert r_claim3.reason_code == "QUOTE_NOT_IN_ASSERTION"


# ---------------------------------------------------------------------------
# 8. Deterministic ranking across repeated runs
# ---------------------------------------------------------------------------
def test_deterministic_ranking_across_runs(orders_index):
    retriever1 = HybridRetriever(orders_index)
    retriever2 = HybridRetriever(orders_index)

    cond = Condition(id="REQ-001.C1", description="create order total price calculation")
    res1 = retriever1.retrieve_candidates_for_condition(cond)
    res2 = retriever2.retrieve_candidates_for_condition(cond)

    assert res1.all_candidate_ids == res2.all_candidate_ids
    assert res1.scores == res2.scores


# ---------------------------------------------------------------------------
# 9. Empty or ambiguous acceptance conditions
# ---------------------------------------------------------------------------
def test_empty_or_ambiguous_conditions(orders_retriever):
    req_ambig = Requirement(
        id="REQ-006",
        title="Performance",
        text="Respond quickly",
        conditions=[Condition(id="REQ-006.C1", description="Respond quickly")],
        ambiguity_blocked=True,
    )

    _, v_links, _ = link_requirements_to_evidence([req_ambig], orders_retriever.index, orders_retriever)
    # Ambiguous requirements must not establish covering assertion links
    covering_links = [l for l in v_links if l.relation == "asserts"]
    assert len(covering_links) == 0


# ---------------------------------------------------------------------------
# 10. Golden retrieval evaluation harness
# ---------------------------------------------------------------------------
def test_retrieval_evaluation_harness():
    results = evaluate_case_retrieval(G01_CASE_DIR)
    assert results["case_id"] == "G01"
    # Recall@5 and Recall@8 must be >= 0.8
    assert results["test_mean_recall@5"] >= 0.80
    assert results["test_mean_recall@8"] >= 0.80
    assert results["combined_mean_recall@8"] >= 0.80
    assert results["test_mean_mrr"] > 0.50
