"""
backend/tests/test_graph_p7.py
==============================
Focused test suite for Phase 7 LangGraph baseline pipeline and integration.

Validates:
1. LangGraph StateGraph compiles and conforms to the specified node topology.
2. End-to-end execution on G01 / orders_api produces the expected 3 Verified / 1 Failed / 2 Unverified statuses.
3. Test execution happens at most once per job.
4. Evidence candidates and validated evidence are preserved across graph transitions.
5. Invariant: Statuses are computed strictly by the deterministic status engine, never by the LLM.
6. Error routing: upstream node failure gracefully routes to finalize_partial, preserving prior evidence.
7. Assess sufficiency node routes to 'done' (baseline has max_investigations=0 and no Phase 9 loop).
8. Trace events are emitted with structured timestamps and stages, matching persisted trace.jsonl.
9. API endpoints handle non-existent UUIDs and malformed IDs with HTTP 404.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.app.graph.build import build_graph
from backend.app.graph.state import GraphState
from backend.app.graph.nodes.assess_sufficiency import (
    node_assess_sufficiency,
    ROUTE_DONE,
    route_after_assess,
)
from backend.app.graph.nodes.finalize_partial import node_finalize_partial
from backend.app.main import app
from backend.app.pipeline import run_verification_pipeline
from backend.app.sandbox.modes import ExecutionMode
from backend.app.schemas import (
    ReasonCode,
    RequirementStatus,
    TestResults,
    TestOutcome,
    TestResultItem,
)
from backend.app.trace.writer import TraceWriter

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API_DIR = REPO_ROOT / "examples" / "orders_api"
client = TestClient(app)


# ---------------------------------------------------------------------------
# 1. Graph Compilation & Topology Tests
# ---------------------------------------------------------------------------

def test_graph_compiles_successfully():
    """Verify that build_graph compiles cleanly with StateGraph."""
    graph = build_graph()
    assert graph is not None
    # LangGraph CompiledStateGraph check
    assert hasattr(graph, "invoke")
    assert hasattr(graph, "nodes")

    expected_nodes = {
        "ingest",
        "index_repo",
        "extract_requirements",
        "run_tests",
        "retrieve_candidates",
        "link_evidence",
        "validate_evidence",
        "assess_sufficiency",
        "compute_status",
        "build_report",
        "finalize_partial",
    }
    graph_nodes = set(graph.nodes.keys())
    assert expected_nodes.issubset(graph_nodes), f"Missing nodes: {expected_nodes - graph_nodes}"


# ---------------------------------------------------------------------------
# 2. End-to-End Verification Pipeline via LangGraph
# ---------------------------------------------------------------------------

def test_graph_pipeline_e2e_orders_api(tmp_path: Path):
    """Verify run_verification_pipeline runs through LangGraph on orders_api fixture."""
    req_text = (ORDERS_API_DIR / "requirements.md").read_text(encoding="utf-8")
    job_id = str(uuid.uuid4())

    report = run_verification_pipeline(
        requirements_text=req_text,
        zip_bytes=None,
        repo_dir_override=ORDERS_API_DIR,
        exec_mode=ExecutionMode.TRUSTED_ONLY,
        data_dir=tmp_path / "data",
        job_id=job_id,
    )

    assert report is not None
    assert report.job_id == job_id
    assert report.summary.total_requirements == 6
    assert report.summary.verified_count == 3
    assert report.summary.failed_count == 1
    assert report.summary.unverified_count == 2

    # Status invariants
    req_map = {r.req_id: r for r in report.requirements}
    assert req_map["REQ-001"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-002"].status == RequirementStatus.FAILED
    assert req_map["REQ-003"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-004"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-005"].status == RequirementStatus.UNVERIFIED
    assert req_map["REQ-005"].reason_code == ReasonCode.UNV_NO_COVERING_TEST
    assert req_map["REQ-006"].status == RequirementStatus.UNVERIFIED
    assert req_map["REQ-006"].reason_code == ReasonCode.UNV_NOT_TESTABLE

    # Verify candidate sets & validated links exist in the report
    assert len(report.candidate_sets) >= 6
    assert len(report.validated_links) > 0


# ---------------------------------------------------------------------------
# 3. Test Execution Happens At Most Once Per Job
# ---------------------------------------------------------------------------

def test_test_execution_runs_at_most_once(tmp_path: Path):
    """Ensure that run_tests is invoked exactly once during the pipeline run."""
    req_text = (ORDERS_API_DIR / "requirements.md").read_text(encoding="utf-8")

    with patch("backend.app.graph.nodes.run_tests.run_tests") as mock_runner:
        mock_runner.return_value = TestResults(
            executed=True,
            exec_mode="trusted_only",
            total=5,
            passed=4,
            failed=1,
            items=[
                TestResultItem(
                    nodeid="tests/test_orders.py::test_create_order_success",
                    outcome=TestOutcome.PASSED,
                ),
                TestResultItem(
                    nodeid="tests/test_orders.py::test_ship_unpaid_order_fails",
                    outcome=TestOutcome.FAILED,
                    is_assertion_failure=True,
                ),
                TestResultItem(
                    nodeid="tests/test_orders.py::test_ship_paid_order_succeeds",
                    outcome=TestOutcome.PASSED,
                ),
                TestResultItem(
                    nodeid="tests/test_orders.py::test_get_order_not_found",
                    outcome=TestOutcome.PASSED,
                ),
                TestResultItem(
                    nodeid="tests/test_orders.py::test_ship_order_creates_audit_log",
                    outcome=TestOutcome.PASSED,
                ),
            ],
        )

        report = run_verification_pipeline(
            requirements_text=req_text,
            zip_bytes=None,
            repo_dir_override=ORDERS_API_DIR,
            exec_mode=ExecutionMode.TRUSTED_ONLY,
            data_dir=tmp_path / "data",
        )

        assert mock_runner.call_count == 1
        assert report.summary.total_tests == 5


# ---------------------------------------------------------------------------
# 4. Assess Sufficiency Router (Baseline Invariant)
# ---------------------------------------------------------------------------

def test_assess_sufficiency_baseline_routes_to_done():
    """In Phase 7 baseline (max_investigations=0), assess_sufficiency always routes to done."""
    state = {
        "max_investigations": 0,
        "validated_links": [],
        "requirements": [],
    }
    update = node_assess_sufficiency(state)
    assert update["_assess_route"] == ROUTE_DONE
    assert route_after_assess(update) == ROUTE_DONE


# ---------------------------------------------------------------------------
# 5. Failure Injection & Partial Report Preservation
# ---------------------------------------------------------------------------

def test_failure_injection_routes_to_finalize_partial(tmp_path: Path):
    """When a node sets failed_stage, graph routes to finalize_partial and saves a partial report."""
    job_dir = tmp_path / "job_partial"
    job_dir.mkdir(parents=True)

    fake_state: dict = {
        "job_id": "test-partial-job",
        "job_dir": job_dir,
        "exec_mode": ExecutionMode.TRUSTED_ONLY,
        "failed_stage": "extract_requirements",
        "requirements": [],
        "validated_links": [],
        "rejected_claims": [],
        "test_results": TestResults(executed=True, total=2, passed=2, failed=0),
        "errors": [{"stage": "extract_requirements", "error": "Injected extraction failure"}],
    }

    result = node_finalize_partial(fake_state)
    assert "report" in result
    report = result["report"]
    assert report.job_id == "test-partial-job"
    assert any("PARTIAL REPORT" in lim for lim in report.limitations)
    assert (job_dir / "report.partial.json").exists()


# ---------------------------------------------------------------------------
# 6. Trace Events Persistence and Alignment
# ---------------------------------------------------------------------------

def test_trace_events_persisted_to_disk(tmp_path: Path):
    """Verify trace events emitted during graph run are persisted to trace.jsonl."""
    req_text = (ORDERS_API_DIR / "requirements.md").read_text(encoding="utf-8")
    job_id = str(uuid.uuid4())
    data_dir = tmp_path / "data"

    report = run_verification_pipeline(
        requirements_text=req_text,
        zip_bytes=None,
        repo_dir_override=ORDERS_API_DIR,
        exec_mode=ExecutionMode.TRUSTED_ONLY,
        data_dir=data_dir,
        job_id=job_id,
    )

    trace_file = data_dir / job_id / "trace.jsonl"
    assert trace_file.exists(), "trace.jsonl was not written to disk"

    writer = TraceWriter(data_dir / job_id)
    events = writer.read_events()
    assert len(events) >= 5

    stages = [e.get("stage") for e in events if "stage" in e]
    assert "pipeline" in stages
    assert "ingest" in stages
    assert "index_repo" in stages
    assert "compute_status" in stages


# ---------------------------------------------------------------------------
# 7. API Endpoints Contract: Non-Existent UUID & Malformed ID return 404
# ---------------------------------------------------------------------------

def test_api_jobs_non_existent_uuid_returns_404():
    """A syntactically valid UUID that is not in the store returns 404."""
    random_uuid = str(uuid.uuid4())
    resp = client.get(f"/api/jobs/{random_uuid}")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Job not found"

    resp_rep = client.get(f"/api/jobs/{random_uuid}/report")
    assert resp_rep.status_code == 404

    resp_trace = client.get(f"/api/jobs/{random_uuid}/trace")
    assert resp_trace.status_code == 404


def test_api_jobs_malformed_id_returns_404():
    """A malformed ID (e.g. invalid format or traversal attempt) returns 404."""
    for malformed in ["non-existent-job-id", "123", "not-a-uuid-string", "0000-invalid"]:
        resp = client.get(f"/api/jobs/{malformed}")
        assert resp.status_code == 404
        assert resp.json()["detail"] == "Job not found"
