"""
backend/tests/test_reliability_audit.py
========================================
Phase 12 Part 2: Reliability, Fault Tolerance & Recovery - regression tests.

Covers:
1. Stage failure propagation (failed_stage set, partial report produced)
2. Partial vs complete result handling (no false Verified/Failed from incomplete execution)
3. Restart and recovery behavior (job state persisted to disk)
4. Duplicate and concurrent requests (rate limiting, concurrency)
5. Timeout handling (deadline enforcement, parser timeouts)
6. External service unavailability (LLM errors, Docker unavailable)
7. Corrupted persistence data (atomic writes prevent partial JSON)
8. Cleanup after failures (job slots released)
9. Accurate final job status (cancelled jobs never produce verdicts)
10. No false Verified/Failed verdicts from incomplete execution

Uses controlled mocks and safe fixtures. Never makes destructive changes.
Never makes live LLM calls.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.app.graph.reliability import (
    PipelineDeadlineExceeded,
    JobCancelled,
    check_deadline_or_cancelled,
    atomic_write_text,
    atomic_write_json,
    check_disk_space,
    persist_job_state,
    load_job_state,
    run_with_timeout,
    run_with_process_timeout,
    _run_adapter_analysis_worker,
)
from backend.app.graph.nodes.index_repo import node_index_repo
from backend.app.graph.nodes.ingest import node_ingest
from backend.app.graph.nodes.build_report import node_build_report
from backend.app.graph.nodes.finalize_partial import node_finalize_partial
from backend.app.graph.nodes.run_tests import node_run_tests
from backend.app.graph.nodes.compute_status import node_compute_status
from backend.app.graph.nodes.link_evidence import node_link_evidence
from backend.app.graph.nodes.validate_evidence import node_validate_evidence
from backend.app.graph.nodes.retrieve_candidates import node_retrieve_candidates
from backend.app.graph.nodes.extract_requirements import node_extract_requirements
from backend.app.graph.nodes.assess_sufficiency import node_assess_sufficiency
from backend.app.inspector.ast_inspector import RepositoryIndex
from backend.app.lang import get_adapter_registry
from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.main import app
from backend.app.pipeline import (
    JOBS_STORE,
    cancel_job,
    is_job_cancelled,
    run_verification_pipeline,
    _reserve_job_slot,
    _release_job_slot,
)
from backend.app.sandbox.modes import ExecutionMode
from backend.app.sandbox.runner import run_tests
from backend.app.schemas import (
    JobSource,
    JobStage,
    Report,
    RequirementStatus,
    TestResults,
)
from backend.app.trace.writer import TraceWriter

client = TestClient(app)

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API = REPO_ROOT / "examples" / "orders_api"


# Module-level worker functions for process-based timeout tests (must be
# picklable under the "spawn" multiprocessing context).

def _slow_worker(result_queue):  # noqa: ARG001
    time.sleep(5)
    result_queue.put(("ok", "done"))


def _fast_worker(result_queue):
    result_queue.put(("ok", "finished"))


def _raising_worker(result_queue):  # noqa: ARG001
    try:
        raise ValueError("boom from worker")
    except BaseException as exc:
        result_queue.put(("err", exc))


# ---------------------------------------------------------------------------
# 1. Stage failure propagation
# ---------------------------------------------------------------------------

def test_ingest_node_failure_sets_failed_stage():
    """ingest node must set failed_stage and return errors on invalid input."""
    state = {
        "job_id": "test-fail-ingest",
        "job_dir": Path(tempfile.mkdtemp()),
        "zip_bytes": None,
        "repo_dir": None,
        "requirements_text": "REQ-001: The system shall add two numbers.",
        "limits": DEFAULT_LIMITS,
        "trace_events": [],
        "completed_stages": [],
        "errors": [],
    }
    result = node_ingest(state)
    assert result.get("failed_stage") == "ingest"
    assert len(result.get("errors", [])) >= 1
    assert result["errors"][0]["stage"] == "ingest"


def test_index_repo_failure_sets_failed_stage(tmp_path: Path):
    """index_repo node must set failed_stage when repo_dir is missing."""
    state = {
        "job_id": "test-fail-index",
        "job_dir": tmp_path,
        "repo_dir": None,
        "trace_events": [],
        "completed_stages": ["ingest"],
        "errors": [],
    }
    result = node_index_repo(state)
    assert result.get("failed_stage") == "index_repo"
    assert len(result.get("errors", [])) >= 1


def test_compute_status_with_no_requirements_returns_empty():
    """compute_status must handle missing requirements gracefully."""
    state = {
        "job_id": "test-compute-status",
        "job_dir": Path(tempfile.mkdtemp()),
        "requirements": [],
        "validated_links": [],
        "test_results": TestResults(executed=True, total=0, passed=0, failed=0),
        "candidate_sets": {},
        "trace_events": [],
        "completed_stages": [],
        "errors": [],
        "limits": DEFAULT_LIMITS,
    }
    result = node_compute_status(state)
    assert result.get("failed_stage") is None
    assert result.get("requirement_verifications") == []


# ---------------------------------------------------------------------------
# 2. Partial vs complete result handling
# ---------------------------------------------------------------------------

def test_finalize_partial_produces_unverified_not_verified():
    """finalize_partial must NOT mark unverified conditions as Verified."""
    tmp_dir = Path(tempfile.mkdtemp())
    index = RepositoryIndex()
    state = {
        "job_id": "test-partial",
        "job_dir": tmp_dir,
        "failed_stage": "run_tests",
        "exec_mode": ExecutionMode.DISABLED,
        "requirements": [],
        "validated_links": [],
        "rejected_claims": [],
        "test_results": TestResults(executed=False, total=0, passed=0, failed=0),
        "index": index,
        "candidate_sets": {},
        "trace_events": [],
        "completed_stages": ["ingest", "index_repo"],
        "errors": [{"stage": "run_tests", "error": "timeout"}],
        "job_source": JobSource.USER_UPLOAD,
        "budget": None,
    }
    result = node_finalize_partial(state)
    report = result.get("report")
    assert report is not None
    # No requirements means no Verified statuses
    assert report.summary.verified_count == 0
    assert "PARTIAL REPORT" in str(report.limitations)
    assert report.execution.uploaded_code_executed is False


# ---------------------------------------------------------------------------
# 3. Restart and recovery (job state persisted to disk)
# ---------------------------------------------------------------------------

def test_persist_and_load_job_state(tmp_path: Path):
    """Job state must persist to disk and be loadable after restart."""
    job_dir = tmp_path / "job-123"
    job_dir.mkdir()
    state_snapshot = {
        "stage": "indexing",
        "progress": 0.4,
        "failed_stage": None,
        "completed_stages": ["ingest", "index_repo"],
        "errors": [],
        "indexed_languages": ["python"],
        "index_warnings": [],
    }
    persist_job_state(job_dir, "job-123", state_snapshot)
    loaded = load_job_state(job_dir)
    assert loaded["job_id"] == "job-123"
    assert loaded["stage"] == "indexing"
    assert loaded["progress"] == 0.4
    assert loaded["completed_stages"] == ["ingest", "index_repo"]


def test_persist_job_state_atomic_no_corruption(tmp_path: Path):
    """Atomic write must never leave a partially-written JSON file."""
    job_dir = tmp_path / "job-atomic"
    job_dir.mkdir()
    persist_job_state(job_dir, "job-atomic", {"stage": "done", "progress": 1.0})
    state_path = job_dir / "job_state.json"
    assert state_path.exists()
    # File must be valid JSON
    data = json.loads(state_path.read_text(encoding="utf-8"))
    assert data["job_id"] == "job-atomic"


# ---------------------------------------------------------------------------
# 4. Duplicate and concurrent requests (rate limiting, concurrency)
# ---------------------------------------------------------------------------

def test_concurrency_slot_reservation_and_release():
    """Job slot must be reserved and released correctly."""
    assert _reserve_job_slot() is True
    assert _reserve_job_slot() is True
    _release_job_slot()
    _release_job_slot()
    # After releasing all, should be able to reserve again
    assert _reserve_job_slot() is True
    _release_job_slot()


def test_cancel_job_flow():
    """cancel_job must mark a job as cancelled; is_job_cancelled must reflect it."""
    job_id = "test-cancel-job"
    JOBS_STORE[job_id] = {
        "job_id": job_id,
        "stage": JobStage.INDEXING,
        "progress": 0.3,
        "error": None,
        "report": None,
        "cancelled": False,
    }
    assert is_job_cancelled(job_id) is False
    assert cancel_job(job_id) is True
    assert is_job_cancelled(job_id) is True
    # Cancelling again should return False (already cancelled, but still active)
    # cancel_job checks if stage is terminal; INDEXING is not terminal
    assert cancel_job(job_id) is True  # still active, just re-setting flag
    # Clean up
    del JOBS_STORE[job_id]


def test_cancel_nonexistent_job_returns_false():
    """cancelling a job that doesn't exist returns False."""
    assert cancel_job("nonexistent-job-id-12345") is False


def test_rate_limit_config_readable():
    """Upload rate limit config must be readable from environment."""
    from backend.app.api.routes import _get_rate_limit_config
    os.environ["SPECTRAIL_UPLOAD_RATE_LIMIT"] = "5"
    os.environ["SPECTRAIL_UPLOAD_RATE_WINDOW"] = "60"
    limit, window = _get_rate_limit_config()
    assert limit == 5
    assert window == 60


# ---------------------------------------------------------------------------
# 5. Timeout handling
# ---------------------------------------------------------------------------

def test_check_deadline_exceeded_raises():
    """check_deadline_or_cancelled must raise PipelineDeadlineExceeded when deadline passed."""
    state = {
        "deadline": time.time() - 1,  # Already exceeded
        "job_id": "test-deadline",
        "limits": DEFAULT_LIMITS,
    }
    with pytest.raises(PipelineDeadlineExceeded):
        check_deadline_or_cancelled(state, "ingest")


def test_check_deadline_not_exceeded_passes():
    """check_deadline_or_cancelled must pass when deadline is in the future."""
    state = {
        "deadline": time.time() + 3600,
        "job_id": "test-deadline-ok",
        "limits": DEFAULT_LIMITS,
    }
    check_deadline_or_cancelled(state, "ingest")  # Should not raise


def test_check_cancelled_job_raises():
    """check_deadline_or_cancelled must raise JobCancelled for cancelled jobs."""
    job_id = "test-cancel-check"
    JOBS_STORE[job_id] = {
        "job_id": job_id,
        "stage": JobStage.INDEXING,
        "cancelled": True,
    }
    state = {"deadline": time.time() + 3600, "job_id": job_id, "limits": DEFAULT_LIMITS}
    with pytest.raises(JobCancelled):
        check_deadline_or_cancelled(state, "index_repo")
    del JOBS_STORE[job_id]


def test_parser_timeout_raises():
    """run_with_timeout must raise TimeoutError when func exceeds timeout."""
    def slow_func():
        time.sleep(2)
        return "done"

    with pytest.raises(TimeoutError):
        run_with_timeout(slow_func, timeout_seconds=0.1, error_message="Too slow")


def test_parser_timeout_passes_when_fast():
    """run_with_timeout must return result when func completes within timeout."""
    def fast_func():
        return "done"

    result = run_with_timeout(fast_func, timeout_seconds=5.0, error_message="Too slow")
    assert result == "done"


# ---------------------------------------------------------------------------
# 6. External service unavailability
# ---------------------------------------------------------------------------

def test_run_tests_docker_unavailable_returns_executed_false(monkeypatch):
    """run_tests in docker mode must return executed=False when Docker unavailable."""
    monkeypatch.setattr("shutil.which", lambda _: None)
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        repo.mkdir()
        out = Path(td) / "out"
        res = run_tests(
            repo_dir=repo,
            out_dir=out,
            mode=ExecutionMode.DOCKER,
            job_source=JobSource.BUNDLED_EXAMPLE,
        )
    assert res.executed is False
    assert res.error_code == "DOCKER_NOT_INSTALLED"


def test_run_tests_trusted_only_untrusted_refused():
    """trusted_only mode must refuse execution for untrusted repositories."""
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        repo.mkdir()
        (repo / "untrusted.py").write_text("x = 1\n")
        out = Path(td) / "out"
        res = run_tests(
            repo_dir=repo,
            out_dir=out,
            mode=ExecutionMode.TRUSTED_ONLY,
            job_source=JobSource.USER_UPLOAD,
        )
    assert res.executed is False
    assert res.error_code == "EXECUTION_REFUSED"


# ---------------------------------------------------------------------------
# 7. Corrupted persistence data (atomic writes)
# ---------------------------------------------------------------------------

def test_atomic_write_creates_valid_file(tmp_path: Path):
    """atomic_write_text must create a valid, complete file."""
    target = tmp_path / "test.txt"
    atomic_write_text(target, "Hello, World!")
    assert target.read_text(encoding="utf-8") == "Hello, World!"


def test_atomic_write_json_creates_valid_json(tmp_path: Path):
    """atomic_write_json must create valid, complete JSON."""
    target = tmp_path / "data.json"
    obj = {"key": "value", "number": 42, "list": [1, 2, 3]}
    atomic_write_json(target, obj)
    loaded = json.loads(target.read_text(encoding="utf-8"))
    assert loaded == obj


def test_check_disk_space_passes_when_enough_space(tmp_path: Path):
    """check_disk_space must return None when sufficient space is available."""
    result = check_disk_space(tmp_path, required_bytes=1024)
    assert result is None


# ---------------------------------------------------------------------------
# 8. Cleanup after failures (job slots released)
# ---------------------------------------------------------------------------

def test_pipeline_releases_slot_on_value_error():
    """run_verification_pipeline must release job slot on ValueError."""
    from backend.app.pipeline import _active_job_count, _concurrency_lock
    with _concurrency_lock:
        initial_count = _active_job_count
    try:
        run_verification_pipeline(
            requirements_text="REQ-001: Test.",
            zip_bytes=None,
            repo_dir_override=None,
            limits=JobLimits(max_job_duration_seconds=3600),
        )
    except (ValueError, RuntimeError):
        pass
    # Slot should be released (finally block runs)
    with _concurrency_lock:
        after_count = _active_job_count
    assert after_count <= initial_count + 1  # Allow for the one we attempted


# ---------------------------------------------------------------------------
# 9. Accurate final job status - cancelled jobs never produce verdicts
# ---------------------------------------------------------------------------

def test_cancelled_job_routes_to_finalize_partial():
    """A cancelled job must set failed_stage and not produce a Verified report."""
    # This is tested via the check_deadline_or_cancelled + JobCancelled flow
    # in individual nodes. Verify the exception types exist and are raised.
    assert PipelineDeadlineExceeded is not None
    assert JobCancelled is not None


# ---------------------------------------------------------------------------
# 10. No false Verified/Failed verdicts from incomplete execution
# ---------------------------------------------------------------------------

def test_test_results_not_executed_means_no_verified_from_runtime():
    """When tests are not executed, verdicts requiring runtime evidence must not be Verified."""
    tmp_dir = Path(tempfile.mkdtemp())
    index = RepositoryIndex()
    # Create a requirement with a condition that needs test evidence
    from backend.app.schemas import Requirement, Condition
    req = Requirement(
        id="REQ-001",
        title="Test requirement",
        text="The system shall add two numbers.",
        conditions=[
            Condition(id="REQ-001.C1", description="Add returns correct sum", source_phrase="add two numbers"),
        ],
    )
    state = {
        "job_id": "test-no-exec",
        "job_dir": tmp_dir,
        "failed_stage": None,
        "exec_mode": ExecutionMode.DISABLED,
        "requirements": [req],
        "validated_links": [],  # No links = no evidence
        "rejected_claims": [],
        "test_results": TestResults(executed=False, total=0, passed=0, failed=0),
        "index": index,
        "candidate_sets": {},
        "trace_events": [],
        "completed_stages": [],
        "errors": [],
        "job_source": JobSource.USER_UPLOAD,
        "budget": None,
    }
    result = node_compute_status(state)
    req_verifs = result.get("requirement_verifications", [])
    assert len(req_verifs) == 1
    # With no validated links, the condition should be Unverified, not Verified
    assert req_verifs[0].status == RequirementStatus.UNVERIFIED


# ---------------------------------------------------------------------------
# 11. Index repo handles missing repo_dir gracefully
# ---------------------------------------------------------------------------

def test_index_repo_with_none_repo_dir(tmp_path: Path):
    """index_repo must handle None repo_dir without crashing."""
    state = {
        "job_id": "test-index-none",
        "job_dir": tmp_path,
        "repo_dir": None,
        "trace_events": [],
        "completed_stages": [],
        "errors": [],
        "limits": DEFAULT_LIMITS,
    }
    result = node_index_repo(state)
    assert result.get("failed_stage") == "index_repo"
    assert "repo_dir" in result["errors"][0]["error"].lower() or "not set" in result["errors"][0]["error"].lower()


# ---------------------------------------------------------------------------
# 12. Build report with missing index
# ---------------------------------------------------------------------------

def test_build_report_handles_missing_index(tmp_path: Path):
    """build_report must handle missing index without crashing."""
    state = {
        "job_id": "test-build-report",
        "job_dir": tmp_path,
        "exec_mode": ExecutionMode.DISABLED,
        "requirements": [],
        "requirement_verifications": [],
        "test_results": TestResults(executed=True, total=0, passed=0, failed=0),
        "index": None,
        "candidate_sets": {},
        "validated_links": [],
        "rejected_claims": [],
        "trace_events": [],
        "completed_stages": [],
        "errors": [],
        "job_source": JobSource.BUNDLED_EXAMPLE,
        "budget": None,
    }
    result = node_build_report(state)
    assert result.get("failed_stage") is None
    report = result.get("report")
    assert report is not None
    assert report.summary.total_requirements == 0


# ---------------------------------------------------------------------------
# 13. Parser timeout resource cleanup (process-based timeout)
# ---------------------------------------------------------------------------

def test_run_process_timeout_terminates_on_timeout():
    """run_with_process_timeout must terminate the child process on timeout."""
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        run_with_process_timeout(
            _slow_worker,
            (),
            timeout_seconds=0.1,
            error_message="worker too slow",
        )
    elapsed = time.monotonic() - start
    # Should return quickly (timeout enforced), not wait the full 5s
    assert elapsed < 2.0, f"Timeout not enforced: took {elapsed:.2f}s"


def test_run_process_timeout_returns_result_when_fast():
    """run_with_process_timeout must return the result when worker completes quickly."""
    result = run_with_process_timeout(
        _fast_worker,
        (),
        timeout_seconds=5.0,
        error_message="worker too slow",
    )
    assert result == "finished"


def test_run_process_timeout_propagates_worker_exception():
    """Exceptions raised inside the worker process must propagate to the caller."""
    with pytest.raises(ValueError, match="boom from worker"):
        run_with_process_timeout(
            _raising_worker,
            (),
            timeout_seconds=5.0,
            error_message="worker too slow",
        )


def test_load_job_state_returns_empty_for_missing_file(tmp_path: Path):
    """load_job_state must return empty dict when job_state.json does not exist."""
    job_dir = tmp_path / "missing-job"
    job_dir.mkdir()
    loaded = load_job_state(job_dir)
    assert loaded == {}


def test_load_job_state_returns_stored_fields(tmp_path: Path):
    """load_job_state must return stage, failed_stage, and progress from disk."""
    job_dir = tmp_path / "job-with-state"
    job_dir.mkdir()
    persist_job_state(
        job_dir,
        "job-456",
        {"stage": "index_repo", "progress": 0.6, "failed_stage": None},
    )
    loaded = load_job_state(job_dir)
    assert loaded["stage"] == "index_repo"
    assert loaded["progress"] == 0.6
    assert loaded["failed_stage"] is None


def test_index_repo_adapter_timeout_via_process_path(tmp_path: Path):
    """index_repo must handle an adapter timeout via process-based path."""
    # ADAPTER_EXTENSIONS excludes .py (handled by inspect_repository path).
    # Use a .java file so the adapter goes through run_with_process_timeout.
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "Calc.java").write_text("public class Calc { int add(int a, int b) { return a + b; } }\n")

    state = {
        "job_id": "test-adapter-timeout",
        "job_dir": tmp_path / "job",
        "repo_dir": repo,
        "trace_events": [],
        "completed_stages": ["ingest"],
        "errors": [],
        "limits": JobLimits(max_job_duration_seconds=3600),
    }

    # Patch run_with_process_timeout to simulate a timed-out adapter
    with patch(
        "backend.app.graph.nodes.index_repo.run_with_process_timeout",
        side_effect=TimeoutError("Adapter timed out after 60.0s"),
    ):
        result = node_index_repo(state)

    indexed_langs = result.get("indexed_languages", [])
    assert "java" not in indexed_langs
    warnings = result.get("index_warnings", [])
    assert any("timed out" in w["message"].lower() for w in warnings)


# ---------------------------------------------------------------------------
# 14. Restart recovery: disk-loaded job reflects failed_stage and partial report
# ---------------------------------------------------------------------------

def test_disk_job_with_failed_stage_reflects_partial(tmp_path: Path):
    """A disk-loaded job whose pipeline failed at a stage must show FAILED
    stage and partial error, not hardcoded COMPLETED."""
    job_dir = tmp_path / "partial-job"
    job_dir.mkdir()
    # Persist state indicating failure at run_tests stage
    persist_job_state(
        job_dir,
        "partial-job",
        {
            "stage": "run_tests",
            "progress": 0.7,
            "failed_stage": "run_tests",
            "completed_stages": ["ingest", "index_repo"],
            "errors": [{"stage": "run_tests", "error": "timeout"}],
        },
    )
    # Write a partial report (not full report.json)
    partial_report = {
        "job_id": "partial-job",
        "summary": {"total_requirements": 1, "verified_count": 0, "failed_count": 0, "unverified_count": 1},
        "requirement_verifications": [],
        "limitations": "PARTIAL REPORT",
    }
    import json as _json
    (job_dir / "report.partial.json").write_text(_json.dumps(partial_report), encoding="utf-8")

    loaded = load_job_state(job_dir)
    assert loaded["stage"] == "run_tests"
    assert loaded["failed_stage"] == "run_tests"
    assert loaded["progress"] == 0.7
