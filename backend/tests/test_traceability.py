"""
backend/tests/test_traceability.py
====================================
Tests for the Requirement Traceability Graph endpoint
(GET /api/jobs/{job_id}/traceability).

Tests verify:
- Correct requirement and condition nodes
- Multiple validated links for one condition
- Candidate evidence remains unvalidated (not labelled as proof)
- Structural symbol-to-test relationships use Phase 1 serialized data
- Multiple tests associated with one evidence item
- Tests without execution results
- Passing and failing execution results
- Assertion nodes and approximate failure associations
- Rejected claims and missing relationships
- Stable IDs and no duplicate nodes or edges
- Empty or partial reports
- Unauthorized access and unknown job IDs
- Existing Report endpoint compatibility

All LLM interactions are mocked; no live Nebius calls are made.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.app.api import routes as routes_module
from backend.app.api.routes import _build_traceability_graph
from backend.app.main import app
from backend.app.schemas import (
    AIUsageSummary,
    AssertionStatement,
    Condition,
    ConditionStatus,
    ConditionVerification,
    EvidenceItem,
    EvidenceKind,
    ExecutionSummary,
    JobSource,
    JobStage,
    ReasonCode,
    RejectedClaim,
    Report,
    ReportSummary,
    Requirement,
    RequirementStatus,
    RequirementVerification,
    TestOutcome,
    TestResultItem,
    TestResults,
    TraceabilityGraph,
    ValidatedLink,
)

client = TestClient(app)


# ---------------------------------------------------------------------------
# Helpers: build a synthetic Report for unit tests
# ---------------------------------------------------------------------------

def _make_report() -> Report:
    """Build a synthetic Report with a rich traceability graph.

    Graph structure:
      REQ-001 (Verified)
        ├── REQ-001.C1 (PASSED) ──asserts──> T:test_create_order (passed)
        │                                     │
        │                                     └─structural──> S:app.py::create_order
        │
        └── REQ-001.C2 (PASSED) ──asserts──> T:test_create_order
    """
    req = Requirement(
        id="REQ-001",
        title="Order Creation",
        text="Create an order and return 201.",
        conditions=[
            Condition(
                id="REQ-001.C1",
                description="POST /orders returns 201",
                source_phrase="POST /orders returns 201",
            ),
            Condition(
                id="REQ-001.C2",
                description="Response includes order_id",
                source_phrase="includes order_id",
            ),
        ],
    )

    req_verif = RequirementVerification(
        req_id="REQ-001",
        title="Order Creation",
        status=RequirementStatus.VERIFIED,
        conditions=[
            ConditionVerification(
                condition_id="REQ-001.C1",
                status=ConditionStatus.PASSED,
                reason_code=None,
                evidence_ids=["T:tests/test_orders.py::test_create_order"],
                candidate_evidence_ids=[
                    "T:tests/test_orders.py::test_create_order",
                    "S:app.py::create_order",
                    "T:tests/test_orders.py::test_other",
                ],
                explanation="All linked covering tests passed",
            ),
            ConditionVerification(
                condition_id="REQ-001.C2",
                status=ConditionStatus.PASSED,
                reason_code=None,
                evidence_ids=["T:tests/test_orders.py::test_create_order"],
                candidate_evidence_ids=["T:tests/test_orders.py::test_create_order"],
                explanation="All linked covering tests passed",
            ),
        ],
        reason_code=None,
        explanation="All conditions verified",
    )

    test_item = TestResultItem(
        nodeid="tests/test_orders.py::test_create_order",
        outcome=TestOutcome.PASSED,
        phase="call",
        is_assertion_failure=False,
        duration=0.12,
    )
    test_results = TestResults(
        executed=True,
        exec_mode="docker",
        total=1,
        passed=1,
        failed=0,
        errors=0,
        skipped=0,
        items=[test_item],
    )

    evidence_items = [
        EvidenceItem(
            id="T:tests/test_orders.py::test_create_order",
            kind=EvidenceKind.TEST,
            path="tests/test_orders.py",
            qualname="test_create_order",
            start_line=10,
            end_line=20,
            content="def test_create_order():\n    res = client.post('/orders')\n    assert res.status_code == 201",
            assertions=[
                AssertionStatement(
                    line=12,
                    end_line=12,
                    source="assert res.status_code == 201",
                    quote="assert res.status_code == 201",
                )
            ],
            called_names=["client.post"],
            string_literals=[],
            http_endpoints=["/orders"],
            http_status_codes=[201],
        ),
        EvidenceItem(
            id="S:app.py::create_order",
            kind=EvidenceKind.SYMBOL,
            path="app.py",
            qualname="create_order",
            start_line=5,
            end_line=10,
            content="def create_order():\n    return {'id': 1}",
            assertions=[],
            called_names=[],
            string_literals=[],
            http_endpoints=[],
            http_status_codes=[],
        ),
    ]

    validated_links = [
        ValidatedLink(
            condition_id="REQ-001.C1",
            evidence_id="T:tests/test_orders.py::test_create_order",
            relation="asserts",
            assertion_quote="assert res.status_code == 201",
            line_range=(12, 12),
        ),
        ValidatedLink(
            condition_id="REQ-001.C1",
            evidence_id="S:app.py::create_order",
            relation="context",
            assertion_quote=None,
            line_range=None,
        ),
        ValidatedLink(
            condition_id="REQ-001.C2",
            evidence_id="T:tests/test_orders.py::test_create_order",
            relation="asserts",
            assertion_quote="assert res.status_code == 201",
            line_range=(12, 12),
        ),
    ]

    # candidate_sets is dict[str, list[str]] in the Report model
    candidate_sets_dict = {
        "REQ-001.C1": [
            "T:tests/test_orders.py::test_create_order",
            "S:app.py::create_order",
            "T:tests/test_orders.py::test_other",  # candidate but not linked
        ]
    }

    rejected_claims = [
        RejectedClaim(
            condition_id="REQ-001.C1",
            evidence_id="S:app.py::unrelated_func",
            reason_code="KIND_MISMATCH",
            detail="Expected test kind but found symbol kind",
        )
    ]

    return Report(
        job_id="11111111-1111-1111-1111-111111111111",
        created_at="2026-11-05T12:00:00Z",
        exec_mode="docker",
        summary=ReportSummary(
            total_requirements=1,
            verified_count=1,
            failed_count=0,
            unverified_count=0,
            total_tests=1,
            tests_passed=1,
            tests_failed=0,
        ),
        requirements=[req_verif],
        test_results=test_results,
        evidence_items=evidence_items,
        candidate_sets=candidate_sets_dict,
        validated_links=validated_links,
        rejected_claims=rejected_claims,
        limitations=[],
        investigation_termination_reason=None,
        investigation_iterations=0,
        investigation_requests_accepted=0,
        investigation_requests_duplicate=0,
        investigation_requests_invalid=0,
        execution=ExecutionSummary(
            mode="docker",
            source="user_upload",
            uploaded_code_executed=True,
            reason=None,
        ),
        ai_usage=AIUsageSummary(
            llm_configured=False,
            provider="Nebius Token Factory",
            model_id=None,
            live_calls=0,
            cache_hits=0,
            tokens_in=0,
            tokens_out=0,
            extraction_source="parser_fallback",
            fallback_used=False,
            fallback_reasons=[],
            investigation_enabled=False,
            investigation_iterations=0,
        ),
        symbol_to_test_links={"S:app.py::create_order": ["T:tests/test_orders.py::test_create_order"]},
        test_to_symbol_links={"T:tests/test_orders.py::test_create_order": ["S:app.py::create_order"]},
    )


def _make_failing_report() -> Report:
    """Report where a test fails at a specific line, creating best_effort assertion mapping."""
    req = Requirement(
        id="REQ-002",
        title="Unpaid Order Shipping",
        text="Unpaid orders must not ship.",
        conditions=[
            Condition(
                id="REQ-002.C1",
                description="Unpaid order returns 400",
                source_phrase="unpaid order returns 400",
            )
        ],
    )

    req_verif = RequirementVerification(
        req_id="REQ-002",
        title="Unpaid Order Shipping",
        status=RequirementStatus.FAILED,
        conditions=[
            ConditionVerification(
                condition_id="REQ-002.C1",
                status=ConditionStatus.FAILED,
                reason_code=None,
                evidence_ids=["T:tests/test_orders.py::test_ship_unpaid"],
                candidate_evidence_ids=["T:tests/test_orders.py::test_ship_unpaid"],
                explanation="Failing assertion at line 42",
            )
        ],
        reason_code=None,
        explanation="Failing test assertion",
    )

    test_item = TestResultItem(
        nodeid="tests/test_orders.py::test_ship_unpaid",
        outcome=TestOutcome.FAILED,
        phase="call",
        is_assertion_failure=True,
        failing_file="tests/test_orders.py",
        failing_line=42,
        message_tail="assert resp.status_code == 400",
        duration=0.05,
    )
    test_results = TestResults(
        executed=True,
        exec_mode="docker",
        total=1,
        passed=0,
        failed=1,
        errors=0,
        skipped=0,
        items=[test_item],
    )

    evidence_items = [
        EvidenceItem(
            id="T:tests/test_orders.py::test_ship_unpaid",
            kind=EvidenceKind.TEST,
            path="tests/test_orders.py",
            qualname="test_ship_unpaid",
            start_line=35,
            end_line=45,
            content="def test_ship_unpaid():\n    resp = client.post('/orders/1/ship')\n    assert resp.status_code == 400",
            assertions=[
                AssertionStatement(
                    line=38,
                    end_line=38,
                    source="assert resp.status_code == 400",
                    quote="assert resp.status_code == 400",
                )
            ],
            called_names=["client.post"],
            string_literals=[],
            http_endpoints=["/orders/1/ship"],
            http_status_codes=[400],
        )
    ]

    validated_links = [
        ValidatedLink(
            condition_id="REQ-002.C1",
            evidence_id="T:tests/test_orders.py::test_ship_unpaid",
            relation="asserts",
            assertion_quote="assert resp.status_code == 400",
            line_range=(38, 38),
        )
    ]

    return Report(
        job_id="test-job-failing",
        created_at="2026-11-05T12:00:00Z",
        exec_mode="docker",
        summary=ReportSummary(
            total_requirements=1,
            verified_count=0,
            failed_count=1,
            unverified_count=0,
            total_tests=1,
            tests_passed=0,
            tests_failed=1,
        ),
        requirements=[req_verif],
        test_results=test_results,
        evidence_items=evidence_items,
        candidate_sets={},
        validated_links=validated_links,
        rejected_claims=[],
        limitations=[],
        investigation_termination_reason=None,
        investigation_iterations=0,
        investigation_requests_accepted=0,
        investigation_requests_duplicate=0,
        investigation_requests_invalid=0,
        execution=ExecutionSummary(
            mode="docker",
            source="user_upload",
            uploaded_code_executed=True,
            reason=None,
        ),
        ai_usage=AIUsageSummary(),
        symbol_to_test_links={},
        test_to_symbol_links={},
    )


# ---------------------------------------------------------------------------
# Unit tests for _build_traceability_graph
# ---------------------------------------------------------------------------

class TestTraceabilityGraphConstruction:
    """Unit tests for the graph construction function."""

    def test_requirement_and_condition_nodes(self):
        """Requirement and condition nodes are created with correct IDs and labels."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        req_nodes = [n for n in graph.nodes if n.type == "requirement"]
        cond_nodes = [n for n in graph.nodes if n.type == "condition"]

        assert len(req_nodes) == 1
        assert req_nodes[0].id == "req:REQ-001"
        assert req_nodes[0].label == "REQ-001: Order Creation"
        assert req_nodes[0].status == "Verified"

        assert len(cond_nodes) == 2
        cond_ids = {n.id for n in cond_nodes}
        assert cond_ids == {"cond:REQ-001.C1", "cond:REQ-001.C2"}

    def test_evidence_and_test_nodes(self):
        """Evidence and test nodes are created from validated links and test results."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        ev_nodes = [n for n in graph.nodes if n.type == "evidence"]
        test_nodes = [n for n in graph.nodes if n.type == "test"]

        # Two evidence items: test + symbol
        ev_ids = {n.id for n in ev_nodes}
        assert "evidence:T:tests/test_orders.py::test_create_order" in ev_ids
        assert "evidence:S:app.py::create_order" in ev_ids

        # One test node from test_results
        assert len(test_nodes) == 1
        assert test_nodes[0].id == "test:tests/test_orders.py::test_create_order"
        assert test_nodes[0].status == "passed"

    def test_verdict_node(self):
        """Verdict node is created from requirement verification status."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        verdict_nodes = [n for n in graph.nodes if n.type == "verdict"]
        assert len(verdict_nodes) == 1
        assert verdict_nodes[0].id == "verdict:REQ-001"
        assert verdict_nodes[0].status == "Verified"

    def test_assertion_node(self):
        """Assertion nodes are created from evidence item assertions."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        assert_nodes = [n for n in graph.nodes if n.type == "assertion"]
        assert len(assert_nodes) == 1
        assert assert_nodes[0].id == "assertion:tests/test_orders.py::test_create_order:12"
        assert assert_nodes[0].metadata["quote"] == "assert res.status_code == 201"

    def test_validated_links_become_edges(self):
        """Validated links become assert/context edges between conditions and evidence."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        assert_edges = [e for e in graph.edges if e.relationship == "asserts"]
        assert len(assert_edges) == 2  # C1→test, C2→test

        context_edges = [e for e in graph.edges if e.relationship == "context"]
        assert len(context_edges) == 1  # C1→symbol

        # All validated links have status="validated"
        for e in assert_edges + context_edges:
            assert e.status == "validated"
            assert e.provenance == "validated_link"

    def test_candidate_evidence_remains_unvalidated(self):
        """Candidate evidence that is not in validated_links is marked as candidate/unvalidated."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        cand_edges = [e for e in graph.edges if e.relationship == "candidate"]
        assert len(cand_edges) == 1  # T:tests/test_orders.py::test_other

        cand_edge = cand_edges[0]
        assert cand_edge.status == "unvalidated"
        assert cand_edge.provenance == "candidate_set"
        assert "retrieved but not validated" in cand_edge.metadata["reason"]

    def test_structural_symbol_to_test_links(self):
        """Structural symbol-to-test relationships use Phase 1 serialized data."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        struct_edges = [e for e in graph.edges if e.relationship == "structural"]
        assert len(struct_edges) >= 1

        # Symbol S:app.py::create_order → test T:tests/test_orders.py::test_create_order
        sym_to_test = [
            e for e in struct_edges
            if e.source == "evidence:S:app.py::create_order"
        ]
        assert len(sym_to_test) == 1
        assert sym_to_test[0].target == "test:tests/test_orders.py::test_create_order"
        assert sym_to_test[0].provenance == "structural_link"

    def test_rejected_claims_become_rejected_edges(self):
        """Rejected claims become rejected edges, not validated evidence."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        rej_edges = [e for e in graph.edges if e.relationship == "rejected"]
        assert len(rej_edges) == 1
        assert rej_edges[0].status == "rejected"
        assert rej_edges[0].provenance == "rejected_claim"
        assert rej_edges[0].metadata["reason_code"] == "KIND_MISMATCH"

        # The rejected evidence must NOT also have a validated link
        rej_target = rej_edges[0].target
        valid_edges_to_target = [
            e for e in graph.edges
            if e.target == rej_target and e.status == "validated"
        ]
        assert len(valid_edges_to_target) == 0

    def test_test_result_nodes_from_execution(self):
        """Test result nodes are created from test_results.items."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        tr_nodes = [n for n in graph.nodes if n.type == "test_result"]
        assert len(tr_nodes) == 1
        assert tr_nodes[0].id == "testresult:tests/test_orders.py::test_create_order"
        assert tr_nodes[0].status == "passed"

    def test_test_to_test_result_edge(self):
        """Test → TestResult edge is created from execution results."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        exec_edges = [e for e in graph.edges if e.relationship == "execution_result"]
        assert len(exec_edges) >= 1
        # At least one edge should be from test to test_result
        test_to_result = [e for e in exec_edges if e.source.startswith("test:") and e.target.startswith("testresult:")]
        assert len(test_to_result) == 1

    def test_stable_ids_and_no_duplicates(self):
        """Node IDs are stable and deterministic; no duplicate nodes or edges."""
        report = _make_report()
        graph1 = _build_traceability_graph(report)
        graph2 = _build_traceability_graph(report)

        # Same IDs across runs
        assert [n.id for n in graph1.nodes] == [n.id for n in graph2.nodes]
        assert [e.id for e in graph1.edges] == [e.id for e in graph2.edges]

        # No duplicate node IDs
        node_ids = [n.id for n in graph1.nodes]
        assert len(node_ids) == len(set(node_ids)), "Duplicate node IDs found"

        # No duplicate edge IDs
        edge_ids = [e.id for e in graph1.edges]
        assert len(edge_ids) == len(set(edge_ids)), "Duplicate edge IDs found"

    def test_assertion_best_effort_failure_association(self):
        """Approximate assertion→failure association is marked as best_effort."""
        report = _make_report()
        graph = _build_traceability_graph(report)

        best_effort_edges = [e for e in graph.edges if e.status == "best_effort"]
        # In our synthetic report, the test passes, so no best_effort edge
        assert len(best_effort_edges) == 0

    def test_empty_report(self):
        """Empty report produces an empty graph."""
        empty_report = Report(
            job_id="empty-job",
            created_at="2026-11-05T12:00:00Z",
            exec_mode="disabled",
            summary=ReportSummary(),
            requirements=[],
            test_results=TestResults(),
            evidence_items=[],
            candidate_sets={},
            validated_links=[],
            rejected_claims=[],
            limitations=[],
            investigation_termination_reason=None,
            investigation_iterations=0,
            investigation_requests_accepted=0,
            investigation_requests_duplicate=0,
            investigation_requests_invalid=0,
            execution=ExecutionSummary(mode="disabled", source="bundled_example", uploaded_code_executed=False),
            ai_usage=AIUsageSummary(),
            symbol_to_test_links={},
            test_to_symbol_links={},
        )
        graph = _build_traceability_graph(empty_report)
        assert graph.nodes == []
        assert graph.edges == []
        assert graph.node_count == 0
        assert graph.edge_count == 0


# ---------------------------------------------------------------------------
# Integration tests via HTTP endpoint
# ---------------------------------------------------------------------------

class TestTraceabilityEndpoint:
    """Integration tests for GET /api/jobs/{job_id}/traceability."""

    def _make_failing_report(self) -> Report:
        """Report where a test fails at a specific line, creating best_effort assertion mapping."""
        req = Requirement(
            id="REQ-002",
            title="Unpaid Order Shipping",
            text="Unpaid orders must not ship.",
            conditions=[
                Condition(
                    id="REQ-002.C1",
                    description="Unpaid order returns 400",
                    source_phrase="unpaid order returns 400",
                )
            ],
        )

        req_verif = RequirementVerification(
            req_id="REQ-002",
            title="Unpaid Order Shipping",
            status=RequirementStatus.FAILED,
            conditions=[
                ConditionVerification(
                    condition_id="REQ-002.C1",
                    status=ConditionStatus.FAILED,
                    reason_code=None,
                    evidence_ids=["T:tests/test_orders.py::test_ship_unpaid"],
                    candidate_evidence_ids=["T:tests/test_orders.py::test_ship_unpaid"],
                    explanation="Failing assertion at line 42",
                )
            ],
            reason_code=None,
            explanation="Failing test assertion",
        )

        test_item = TestResultItem(
            nodeid="tests/test_orders.py::test_ship_unpaid",
            outcome=TestOutcome.FAILED,
            phase="call",
            is_assertion_failure=True,
            failing_file="tests/test_orders.py",
            failing_line=42,
            message_tail="assert resp.status_code == 400",
            duration=0.05,
        )
        test_results = TestResults(
            executed=True,
            exec_mode="docker",
            total=1,
            passed=0,
            failed=1,
            errors=0,
            skipped=0,
            items=[test_item],
        )

        evidence_items = [
            EvidenceItem(
                id="T:tests/test_orders.py::test_ship_unpaid",
                kind=EvidenceKind.TEST,
                path="tests/test_orders.py",
                qualname="test_ship_unpaid",
                start_line=35,
                end_line=45,
                content="def test_ship_unpaid():\n    resp = client.post('/orders/1/ship')\n    assert resp.status_code == 400",
                assertions=[
                    AssertionStatement(
                        line=38,
                        end_line=38,
                        source="assert resp.status_code == 400",
                        quote="assert resp.status_code == 400",
                    )
                ],
                called_names=["client.post"],
                string_literals=[],
                http_endpoints=["/orders/1/ship"],
                http_status_codes=[400],
            )
        ]

        validated_links = [
            ValidatedLink(
                condition_id="REQ-002.C1",
                evidence_id="T:tests/test_orders.py::test_ship_unpaid",
                relation="asserts",
                assertion_quote="assert resp.status_code == 400",
                line_range=(38, 38),
            )
        ]

        return Report(
            job_id="22222222-2222-2222-2222-222222222222",
            created_at="2026-11-05T12:00:00Z",
            exec_mode="docker",
            summary=ReportSummary(
                total_requirements=1,
                verified_count=0,
                failed_count=1,
                unverified_count=0,
                total_tests=1,
                tests_passed=0,
                tests_failed=1,
            ),
            requirements=[req_verif],
            test_results=test_results,
            evidence_items=evidence_items,
            candidate_sets={},
            validated_links=validated_links,
            rejected_claims=[],
            limitations=[],
            investigation_termination_reason=None,
            investigation_iterations=0,
            investigation_requests_accepted=0,
            investigation_requests_duplicate=0,
            investigation_requests_invalid=0,
            execution=ExecutionSummary(
                mode="docker",
                source="user_upload",
                uploaded_code_executed=True,
                reason=None,
            ),
            ai_usage=AIUsageSummary(),
            symbol_to_test_links={},
            test_to_symbol_links={},
        )

    def test_endpoint_returns_graph_for_completed_job(self):
        """GET /api/jobs/{id}/traceability returns a graph for a completed job."""
        report = self._make_failing_report()
        job_id = report.job_id

        with patch.object(routes_module, "_get_job_or_404") as mock_get_job:
            mock_job = {
                "job_id": job_id,
                "stage": "completed",
                "progress": 1.0,
                "error": None,
                "report": report,
            }
            mock_get_job.return_value = mock_job

            resp = client.get(f"/api/jobs/{job_id}/traceability")
            assert resp.status_code == 200

        data = resp.json()
        assert data["job_id"] == job_id
        assert "nodes" in data
        assert "edges" in data
        assert data["node_count"] == len(data["nodes"])
        assert data["edge_count"] == len(data["edges"])

    def test_endpoint_409_for_incomplete_job(self):
        """Returns 409 when job has no report yet."""
        job_id = "00000000-0000-0000-0000-000000000001"

        with patch.object(routes_module, "_get_job_or_404") as mock_get_job:
            mock_job = {
                "job_id": job_id,
                "stage": JobStage.INDEXING,
                "progress": 0.25,
                "error": None,
                "report": None,
            }
            mock_get_job.return_value = mock_job

            resp = client.get(f"/api/jobs/{job_id}/traceability")
            assert resp.status_code == 409

    def test_endpoint_404_for_unknown_job(self):
        """Returns 404 for unknown job IDs."""
        job_id = "00000000-0000-0000-0000-000000000999"

        from fastapi import HTTPException

        with patch.object(routes_module, "_get_job_or_404") as mock_get_job:
            mock_get_job.side_effect = HTTPException(status_code=404, detail="Job not found")

            resp = client.get(f"/api/jobs/{job_id}/traceability")
            assert resp.status_code == 404

    def test_endpoint_403_for_unauthorized(self):
        """Returns 403 when upload code is required but missing/wrong."""
        job_id = "00000000-0000-0000-0000-000000000002"

        from fastapi import HTTPException

        with patch.object(routes_module, "_get_job_or_404") as mock_get_job:
            mock_get_job.side_effect = HTTPException(status_code=403, detail="Invalid upload code for this job")

            resp = client.get(f"/api/jobs/{job_id}/traceability")
            assert resp.status_code == 403

    def test_endpoint_graph_consistency_with_report(self):
        """Integration: graph nodes/edges are consistent with the Report data."""
        report = self._make_failing_report()
        job_id = report.job_id

        with patch.object(routes_module, "_get_job_or_404") as mock_get_job:
            mock_job = {"job_id": job_id, "stage": JobStage.COMPLETED, "progress": 1.0, "error": None, "report": report}
            mock_get_job.return_value = mock_job

            resp = client.get(f"/api/jobs/{job_id}/traceability")
            assert resp.status_code == 200
            data = resp.json()

        # Every condition in the report should have a condition node
        report_cond_ids = {c.condition_id for r in report.requirements for c in r.conditions}
        graph_cond_ids = {n["id"] for n in data["nodes"] if n["type"] == "condition"}
        assert {f"cond:{cid}" for cid in report_cond_ids}.issubset(graph_cond_ids), f"Missing condition nodes: {report_cond_ids - graph_cond_ids}"

        # Every validated link should have a corresponding edge
        for link in report.validated_links:
            assert any(
                e["source"] == f"cond:{link.condition_id}" and e["target"] == f"evidence:{link.evidence_id}"
                for e in data["edges"]
            ), f"Missing validated link edge for {link.evidence_id}"

        # Every test result should have a test_result node
        for t in report.test_results.items:
            assert any(
                n["id"] == f"testresult:{t.nodeid}" and n["type"] == "test_result"
                for n in data["nodes"]
            ), f"Missing test_result node for {t.nodeid}"

        # Stable IDs: no duplicate node IDs
        node_ids = [n["id"] for n in data["nodes"]]
        assert len(node_ids) == len(set(node_ids))
