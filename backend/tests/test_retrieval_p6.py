"""
backend/tests/test_retrieval_p6.py
==================================
Focused test suite for Phase 6 (P6): Retrieval Integration.
Covers:
1. Phase 5 extraction output flowing into retrieval without schema mismatches.
2. Per-condition candidate generation.
3. BM25 and structural retrieval working together.
4. RRF ranking, deterministic ordering, and candidate caps.
5. Evidence ID and quote validation against indexed AST.
6. Fabricated IDs, malformed quotes, invalid line ranges, and unsupported claims.
7. Documentation never accepted as covering proof.
8. Ambiguous and non-verifiable conditions remaining unresolved.
9. Empty retrieval results, empty repositories, and missing evidence.
10. Graph retrieval node (Node 4) and trace event auditability.
11. End-to-end pipeline integration with pre-extracted requirements.
12. Formatted candidate snippet bounding.
13. VectorIndex interface no-op contract.
"""

from __future__ import annotations

from pathlib import Path
import pytest

from backend.app.graph.nodes.retrieve import retrieve_candidates
from backend.app.inspector.ast_inspector import RepositoryIndex, inspect_repository
from backend.app.limits import JobLimits
from backend.app.pipeline import run_verification_pipeline
from backend.app.retrieval.bm25 import BM25Index, tokenize
from backend.app.retrieval.fusion import filter_and_cap_candidates, reciprocal_rank_fusion
from backend.app.retrieval.linker import (
    link_requirements_to_evidence,
    validate_proposed_claim,
)
from backend.app.retrieval.retriever import HybridRetriever
from backend.app.retrieval.structural import (
    score_structural_links,
    score_symbols_from_tests,
)
from backend.app.retrieval.vector import DeferredVectorIndex, VectorIndex
from backend.app.sandbox.modes import ExecutionMode
from backend.app.schemas import (
    CandidateSet,
    Condition,
    ConditionStatus,
    EvidenceItem,
    EvidenceKind,
    ReasonCode,
    Requirement,
    RequirementStatus,
    TestResults,
    ValidatedLink,
)
from backend.app.status.engine import (
    compute_condition_status,
    compute_requirement_status,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API_DIR = REPO_ROOT / "examples" / "orders_api"


@pytest.fixture
def repo_index() -> RepositoryIndex:
    return inspect_repository(ORDERS_API_DIR)


@pytest.fixture
def retriever(repo_index: RepositoryIndex) -> HybridRetriever:
    return HybridRetriever(repo_index)


# ---------------------------------------------------------------------------
# 1. Phase 5 extraction output flowing into retrieval without schema mismatches
# ---------------------------------------------------------------------------
def test_phase5_extraction_output_flow(retriever: HybridRetriever, repo_index: RepositoryIndex):
    """Verify that Phase 5 Requirement and Condition schemas feed directly into retrieval."""
    reqs = [
        Requirement(
            id="REQ-001",
            title="Create Order",
            text="The API shall create orders with valid items and return total price.",
            conditions=[
                Condition(
                    id="REQ-001.C1",
                    description="POST /orders creates a new order and returns 201 with order details",
                    source_phrase="create orders with valid items",
                ),
                Condition(
                    id="REQ-001.C2",
                    description="Total price calculation matches item quantity multiplied by price",
                    source_phrase="return total price",
                ),
            ],
            ambiguity_blocked=False,
            ambiguity_note=None,
        ),
        Requirement(
            id="REQ-002",
            title="Shipping Verification",
            text="Unpaid orders must not be shipped.",
            conditions=[
                Condition(
                    id="REQ-002.C1",
                    description="POST /orders/{id}/ship returns 400 if order is unpaid",
                    source_phrase="Unpaid orders must not be shipped",
                ),
            ],
        ),
    ]

    candidate_sets = retrieve_candidates(reqs, repo_index, retriever=retriever)
    assert len(candidate_sets) == 3
    assert "REQ-001.C1" in candidate_sets
    assert "REQ-001.C2" in candidate_sets
    assert "REQ-002.C1" in candidate_sets

    c1 = candidate_sets["REQ-001.C1"]
    assert isinstance(c1, CandidateSet)
    assert c1.condition_id == "REQ-001.C1"
    assert len(c1.test_ids) > 0
    assert len(c1.symbol_ids) > 0
    assert len(c1.all_candidate_ids) > 0
    assert any("test_create_order" in tid for tid in c1.test_ids)


# ---------------------------------------------------------------------------
# 2. Per-condition candidate generation
# ---------------------------------------------------------------------------
def test_per_condition_candidate_generation(retriever: HybridRetriever):
    """Every verifiable acceptance condition receives its own bounded candidate set."""
    cond_create = Condition(
        id="REQ-001.C1",
        description="POST /orders creates order and returns 201",
        source_phrase="create order",
    )
    cond_ship = Condition(
        id="REQ-002.C1",
        description="POST /orders/{id}/ship fails for unpaid order",
        source_phrase="unpaid order",
    )
    cond_get404 = Condition(
        id="REQ-004.C1",
        description="GET /orders/{id} returns 404 for missing order",
        source_phrase="returns 404 for missing order",
    )

    c_create = retriever.retrieve_candidates_for_condition(cond_create)
    c_ship = retriever.retrieve_candidates_for_condition(cond_ship)
    c_get404 = retriever.retrieve_candidates_for_condition(cond_get404)

    assert c_create.condition_id == "REQ-001.C1"
    assert c_ship.condition_id == "REQ-002.C1"
    assert c_get404.condition_id == "REQ-004.C1"

    # Distinct conditions retrieve their targeted tests
    assert any("test_create_order_success" in t for t in c_create.test_ids)
    assert any("test_ship_unpaid_order_fails" in t for t in c_ship.test_ids)
    assert any("test_get_missing_order_returns_404" in t for t in c_get404.test_ids)


# ---------------------------------------------------------------------------
# 3. BM25 and structural retrieval working together
# ---------------------------------------------------------------------------
def test_bm25_and_structural_synergy(repo_index: RepositoryIndex, retriever: HybridRetriever):
    """Verify lexical scoring and AST structural expansion cooperate via RRF."""
    # Find ship_order symbol
    ship_sym = next(s for s in repo_index.get_symbols() if "ship_order" in s.id)

    # Structural link expansion directly from symbol
    struct_tests = score_structural_links([ship_sym.id], repo_index)
    struct_test_ids = [t[0] for t in struct_tests]
    assert any("test_ship_unpaid_order_fails" in t for t in struct_test_ids)

    # Retrieval query combines lexical + structural
    cond = Condition(id="REQ-002.C1", description="disallow shipping unpaid orders")
    cands = retriever.retrieve_candidates_for_condition(cond)

    assert "T:tests/test_orders.py::test_ship_unpaid_order_fails" in cands.test_ids
    # Fused candidates should have recorded scores
    assert cands.scores["T:tests/test_orders.py::test_ship_unpaid_order_fails"] > 0.0


# ---------------------------------------------------------------------------
# 4. RRF ranking, deterministic ordering, and candidate caps
# ---------------------------------------------------------------------------
def test_rrf_ranking_determinism_and_caps(repo_index: RepositoryIndex):
    """Rankings are deterministic across runs, and strict caps are enforced."""
    limits = JobLimits(
        max_candidates_tests=3,
        max_candidates_symbols=2,
        max_candidates_docs=1,
    )
    retriever1 = HybridRetriever(repo_index, limits=limits)
    retriever2 = HybridRetriever(repo_index, limits=limits)

    cond = Condition(id="REQ-001.C1", description="create order total price calculation")
    res1 = retriever1.retrieve_candidates_for_condition(cond)
    res2 = retriever2.retrieve_candidates_for_condition(cond)

    # Strictly deterministic
    assert res1.all_candidate_ids == res2.all_candidate_ids
    assert res1.scores == res2.scores

    # Strictly capped according to limits
    assert len(res1.test_ids) <= 3
    assert len(res1.symbol_ids) <= 2
    assert len(res1.doc_ids) <= 1


# ---------------------------------------------------------------------------
# 5. Evidence ID and quote validation against indexed AST
# ---------------------------------------------------------------------------
def test_evidence_id_and_quote_validation(repo_index: RepositoryIndex):
    """Valid evidence IDs and quotes are accepted with accurate line ranges."""
    v_link, r_claim = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id="T:tests/test_orders.py::test_create_order_success",
        relation="asserts",
        assertion_quote="assert response.status_code == 201",
        index=repo_index,
    )
    assert r_claim is None
    assert v_link is not None
    assert v_link.condition_id == "REQ-001.C1"
    assert v_link.evidence_id == "T:tests/test_orders.py::test_create_order_success"
    assert v_link.relation == "asserts"
    assert "assert response.status_code == 201" in v_link.assertion_quote
    assert v_link.line_range is not None
    assert v_link.line_range[0] <= v_link.line_range[1]


# ---------------------------------------------------------------------------
# 6. Fabricated IDs, malformed quotes, invalid line ranges, and unsupported claims
# ---------------------------------------------------------------------------
def test_fabricated_and_malformed_claims_rejected(repo_index: RepositoryIndex):
    """Adversarial or malformed claims are caught with explicit reason codes."""
    # Fabricated test ID
    v1, r1 = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id="T:tests/test_fake.py::test_non_existent",
        relation="asserts",
        assertion_quote=None,
        index=repo_index,
    )
    assert v1 is None and r1.reason_code == "UNKNOWN_ID"

    # Unknown condition ID
    v2, r2 = validate_proposed_claim(
        condition_id="REQ-GHOST.C1",
        evidence_id="T:tests/test_orders.py::test_create_order_success",
        relation="asserts",
        assertion_quote=None,
        index=repo_index,
        known_condition_ids={"REQ-001.C1"},
    )
    assert v2 is None and r2.reason_code == "UNKNOWN_CONDITION_ID"

    # Malformed quote: whitespace-only
    v3, r3 = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id="T:tests/test_orders.py::test_create_order_success",
        relation="asserts",
        assertion_quote="    ",
        index=repo_index,
    )
    assert v3 is None and r3.reason_code == "MALFORMED_QUOTE"

    # Quote not in assertions
    v4, r4 = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id="T:tests/test_orders.py::test_create_order_success",
        relation="asserts",
        assertion_quote="assert hallucinated_value == 42",
        index=repo_index,
    )
    assert v4 is None and r4.reason_code == "QUOTE_NOT_IN_ASSERTION"

    # Invalid line ranges
    v5, r5 = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id="T:tests/test_orders.py::test_create_order_success",
        relation="asserts",
        assertion_quote="assert response.status_code == 201",
        index=repo_index,
        proposed_line_range=(100, 50),  # start > end
    )
    assert v5 is None and r5.reason_code == "INVALID_LINE_RANGE"

    v6, r6 = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id="T:tests/test_orders.py::test_create_order_success",
        relation="asserts",
        assertion_quote="assert response.status_code == 201",
        index=repo_index,
        proposed_line_range=(990, 995),  # completely outside assertion
    )
    assert v6 is None and r6.reason_code == "INVALID_LINE_RANGE"

    # Unsupported relation
    v7, r7 = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id="T:tests/test_orders.py::test_create_order_success",
        relation="implements",
        assertion_quote=None,
        index=repo_index,
    )
    assert v7 is None and r7.reason_code == "UNSUPPORTED_RELATION"


# ---------------------------------------------------------------------------
# 7. Documentation never accepted as covering proof
# ---------------------------------------------------------------------------
def test_documentation_never_covering_proof(repo_index: RepositoryIndex):
    """Doc items proposed as covering assertion links are strictly rejected."""
    doc_item = next(d for d in repo_index.get_docs())

    # Proposing doc as asserts link -> rejected
    v_link, r_claim = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id=doc_item.id,
        relation="asserts",
        assertion_quote=None,
        index=repo_index,
    )
    assert v_link is None
    assert r_claim is not None
    assert r_claim.reason_code == "KIND_MISMATCH"

    # Context link accepted, but status engine marks UNVERIFIED
    v_ctx, _ = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id=doc_item.id,
        relation="context",
        assertion_quote=None,
        index=repo_index,
    )
    assert v_ctx is not None
    status = compute_condition_status(
        Condition(id="REQ-001.C1", description="test"),
        [v_ctx],
        TestResults(executed=True),
    )
    assert status.status == ConditionStatus.UNRESOLVED
    assert status.reason_code == ReasonCode.UNV_NO_COVERING_TEST


# ---------------------------------------------------------------------------
# 8. Ambiguous and non-verifiable conditions remaining unresolved
# ---------------------------------------------------------------------------
def test_ambiguous_conditions_remain_unresolved(repo_index: RepositoryIndex, retriever: HybridRetriever):
    """Ambiguous/non-verifiable conditions do not receive covering links."""
    req_ambig = Requirement(
        id="REQ-006",
        title="Performance",
        text="The system shall be extremely responsive and performant.",
        conditions=[
            Condition(
                id="REQ-006.C1",
                description="Fast response times under heavy load",
                source_phrase="extremely responsive",
            )
        ],
        ambiguity_blocked=True,
        ambiguity_note="Subjective quality attribute without measurable SLA",
    )

    cands, v_links, r_claims = link_requirements_to_evidence(
        [req_ambig],
        repo_index,
        retriever,
    )

    covering_links = [l for l in v_links if l.relation == "asserts"]
    assert len(covering_links) == 0

    status = compute_condition_status(
        req_ambig.conditions[0],
        v_links,
        TestResults(executed=True),
        is_ambiguous=True,
    )
    assert status.status == ConditionStatus.UNRESOLVED
    assert status.reason_code == ReasonCode.UNV_NOT_TESTABLE

    req_status = compute_requirement_status(req_ambig, [status])
    assert req_status.status == RequirementStatus.UNVERIFIED


# ---------------------------------------------------------------------------
# 9. Empty retrieval results and missing evidence
# ---------------------------------------------------------------------------
def test_empty_retrieval_and_missing_evidence(repo_index: RepositoryIndex, retriever: HybridRetriever):
    """Safe handling of empty repositories and non-matching queries."""
    # 1. Non-existent query concepts
    cond_missing = Condition(
        id="REQ-999.C1",
        description="Verify interplanetary quantum entanglement telemetry stream",
    )
    cands_missing = retriever.retrieve_candidates_for_condition(cond_missing)
    # Returns CandidateSet with condition_id, empty or low-scoring candidates
    assert cands_missing.condition_id == "REQ-999.C1"

    # 2. Empty index
    empty_index = RepositoryIndex()
    empty_retriever = HybridRetriever(empty_index)
    cands_empty = empty_retriever.retrieve_candidates_for_condition(cond_missing)
    assert cands_empty.test_ids == []
    assert cands_empty.symbol_ids == []
    assert cands_empty.doc_ids == []
    assert cands_empty.all_candidate_ids == []

    # 3. Empty requirements list
    cands_no_reqs = retrieve_candidates([], empty_index)
    assert cands_no_reqs == {}


# ---------------------------------------------------------------------------
# 10. Graph retrieval node (Node 4) and trace auditability
# ---------------------------------------------------------------------------
def test_graph_retrieve_candidates_node(repo_index: RepositoryIndex):
    """The graph Node 4 retrieve_candidates correctly generates trace events."""
    req = Requirement(
        id="REQ-001",
        title="Create Order",
        text="The system shall create orders.",
        conditions=[
            Condition(id="REQ-001.C1", description="create order endpoint"),
        ],
    )
    trace_events: list[dict] = []
    cands = retrieve_candidates([req], repo_index, trace_events=trace_events)

    assert "REQ-001.C1" in cands
    assert len(trace_events) == 1
    event = trace_events[0]
    assert event["type"] == "candidates_retrieved"
    assert event["stage"] == "retrieve_candidates"
    assert event["condition_id"] == "REQ-001.C1"
    assert event["test_count"] >= 1


# ---------------------------------------------------------------------------
# 11. Pipeline integration with pre-extracted requirements
# ---------------------------------------------------------------------------
def test_pipeline_integration_with_pre_extracted_requirements():
    """Verify run_verification_pipeline accepts pre-extracted requirements."""
    extracted_reqs = [
        Requirement(
            id="REQ-001",
            title="Create Order",
            text="The API shall create orders with valid items.",
            conditions=[
                Condition(
                    id="REQ-001.C1",
                    description="create_order creates valid order",
                    source_phrase="create orders with valid items",
                )
            ],
        ),
        Requirement(
            id="REQ-002",
            title="Ship Unpaid",
            text="Unpaid orders must not ship.",
            conditions=[
                Condition(
                    id="REQ-002.C1",
                    description="POST /orders/{order_id}/ship returns 400 if order has not been paid",
                    source_phrase="Unpaid orders must not ship",
                )
            ],
        ),
    ]

    report = run_verification_pipeline(
        zip_bytes=None,
        repo_dir_override=ORDERS_API_DIR,
        exec_mode=ExecutionMode.TRUSTED_ONLY,
        requirements=extracted_reqs,
    )

    assert report.summary.total_requirements == 2
    assert report.summary.verified_count == 1
    assert report.summary.failed_count == 1
    assert "REQ-001.C1" in report.candidate_sets
    assert "REQ-002.C1" in report.candidate_sets
    assert len(report.validated_links) > 0


# ---------------------------------------------------------------------------
# 12. Formatted candidate snippet bounding
# ---------------------------------------------------------------------------
def test_format_candidate_snippets_bounding(retriever: HybridRetriever):
    """Candidate snippets are bounded and carry required metadata."""
    cond = Condition(id="REQ-001.C1", description="create_order")
    cands = retriever.retrieve_candidates_for_condition(cond)

    snippets = retriever.format_candidate_snippets(cands, max_lines=10)
    assert len(snippets) > 0

    for s in snippets:
        assert "evidence_id" in s
        assert "kind" in s
        assert "path" in s
        assert "content" in s
        assert "score" in s
        # Snippet length bounded
        lines = s["content"].splitlines()
        assert len(lines) <= 12  # 10 lines + optional continuation marker


# ---------------------------------------------------------------------------
# 13. VectorIndex interface no-op contract
# ---------------------------------------------------------------------------
def test_vector_index_interface_contract():
    """DeferredVectorIndex fulfills the VectorIndex protocol as a no-op."""
    vec_index: VectorIndex = DeferredVectorIndex()
    assert isinstance(vec_index, DeferredVectorIndex)
    assert vec_index.is_active is False
    assert "Deferred" in vec_index.reason

    # Query returns empty without error
    results = vec_index.query("test query", top_k=5)
    assert results == []

    # index_items completes as no-op
    vec_index.index_items([])
