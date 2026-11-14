"""
backend/app/graph/nodes/run_tests.py
=====================================
Graph node 3b: Isolated sandbox test execution (parallel branch with extract).

Executes the repository's pytest suite in the configured sandbox mode.
Test execution ALWAYS runs once and never more than once per job.
A failure inside the runner never fails the pipeline: it yields
``executed=False`` and an appropriate Unverified reason code.

On success writes:
  - test_results: TestResults

On failure writes:
  - test_results: TestResults with executed=False
  - errors: appended with stage error record
"""

from __future__ import annotations

import datetime
import logging
from pathlib import Path
from typing import Any

from backend.app.sandbox.runner import run_tests
from backend.app.sandbox.modes import ExecutionMode, get_configured_exec_mode
from backend.app.schemas import JobSource, TestResults
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    route_on_deadline_or_cancelled,
)

logger = logging.getLogger(__name__)


def node_run_tests(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 3b: Run test suite in sandbox (parallel with extract_requirements).

    Reads:  repo_dir, job_dir, exec_mode, limits, job_source
    Writes: test_results, trace_events (appended), errors (on failure)
    """
    stage = "run_tests"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    try:
        # Enforce deadline and cancellation before doing work
        check_deadline_or_cancelled(state, stage)

        repo_dir: Path | None = state.get("repo_dir")
        job_dir: Path = state["job_dir"]
        out_dir = job_dir / "out"
        exec_mode: ExecutionMode = state.get("exec_mode") or get_configured_exec_mode()
        limits = state.get("limits")
        job_source: JobSource = state.get("job_source", JobSource.BUNDLED_EXAMPLE)

        if not repo_dir:
            raise ValueError("repo_dir is not set — ingest must complete first")

        test_results = run_tests(
            repo_dir=repo_dir,
            out_dir=out_dir,
            mode=exec_mode,
            trusted_hashes=state.get("trusted_hashes"),
            limits=limits,
            job_source=job_source,
        )

        logger.info(
            "Test execution: executed=%s, passed=%d, failed=%d, total=%d",
            test_results.executed,
            test_results.passed,
            test_results.failed,
            test_results.total,
        )

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "success",
            "executed": test_results.executed,
            "passed": test_results.passed,
            "failed": test_results.failed,
            "total": test_results.total,
            "exec_mode": exec_mode.value,
        })

        return {
            "test_results": test_results,
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []) + [stage],
            "errors": [],
        }

    except (PipelineDeadlineExceeded, JobCancelled) as exc:
        logger.warning("Node '%s' %s: %s", stage, type(exc).__name__, exc)
        return route_on_deadline_or_cancelled(state, stage, exc)
    except Exception as exc:
        logger.exception("Node '%s' failed: %s", stage, exc)
        error_record = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "stage": stage,
            "error": str(exc),
            "type": "stage_error",
        }
        trace_events.append(error_record)

        # Return a safe fallback — test execution failures never fail the whole pipeline
        fallback_results = TestResults(
            executed=False,
            exec_mode=state.get("exec_mode", ExecutionMode.DISABLED).value
            if state.get("exec_mode")
            else "disabled",
            total=0,
        )
        return {
            "test_results": fallback_results,
            "errors": [error_record],
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []),
        }
