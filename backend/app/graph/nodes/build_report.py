"""
backend/app/graph/nodes/build_report.py
========================================
Graph node 10: Final report assembly and persistence.

Assembles all pipeline outputs into a structured Report and writes it
to disk. Also writes a per-node state snapshot.

On success writes:
  - report: Report

On failure: appends to errors, routes to finalize_partial.
"""

from __future__ import annotations

import datetime
import json
import logging
from pathlib import Path
from typing import Any

from backend.app.schemas import (
    Report,
    ReportSummary,
    RequirementStatus,
    TestResults,
    ValidatedLink,
    RejectedClaim,
    RequirementVerification,
)

logger = logging.getLogger(__name__)


def node_build_report(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 10: Build and persist the final verification report.

    Reads:  job_id, exec_mode, requirements, requirement_verifications,
            test_results, index, candidate_sets, validated_links,
            rejected_claims, trace_events
    Writes: report, trace_events (appended), errors (on failure)
    """
    stage = "build_report"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    try:
        job_id: str = state["job_id"]
        job_dir: Path = state["job_dir"]
        exec_mode = state.get("exec_mode")
        exec_mode_str = exec_mode.value if exec_mode else "disabled"

        requirement_verifications: list[RequirementVerification] = state.get("requirement_verifications") or []
        test_results: TestResults = state.get("test_results") or TestResults()
        index = state.get("index")
        candidate_sets = state.get("candidate_sets") or {}
        validated_links: list[ValidatedLink] = state.get("validated_links") or []
        rejected_claims: list[RejectedClaim] = state.get("rejected_claims") or []
        errors_so_far: list[dict] = state.get("errors") or []

        # Phase 9 investigation loop state (accumulated across iterations via reducers)
        investigation_termination_reason = state.get("investigation_termination_reason")
        investigation_iteration = state.get("investigation_iteration", 0)
        trace_events_all: list[dict] = state.get("trace_events") or []
        investigation_requests_accepted = sum(
            1 for e in trace_events_all if e.get("type") == "request_fulfilled"
        )
        investigation_requests_duplicate = sum(
            1
            for e in trace_events_all
            if e.get("type") == "request_rejected" and e.get("reason_code") == "DUPLICATE_REQUEST"
        )
        investigation_requests_invalid = sum(
            1 for e in trace_events_all if e.get("type") == "request_invalid"
        )

        # Build summary
        summary = ReportSummary(
            total_requirements=len(requirement_verifications),
            verified_count=sum(1 for r in requirement_verifications if r.status == RequirementStatus.VERIFIED),
            failed_count=sum(1 for r in requirement_verifications if r.status == RequirementStatus.FAILED),
            unverified_count=sum(1 for r in requirement_verifications if r.status == RequirementStatus.UNVERIFIED),
            total_tests=test_results.total,
            tests_passed=test_results.passed,
            tests_failed=test_results.failed,
        )

        # Build candidate_sets for report (condition_id -> list[str])
        report_candidates: dict[str, list[str]] = {
            cid: cs.all_candidate_ids for cid, cs in candidate_sets.items()
        }

        # Gather evidence items from index
        evidence_items = list(index.items.values()) if index else []

        # Build limitations list
        limitations = [
            "Verification statuses reflect static AST analysis and sandboxed test execution.",
            "Helper-function assertions outside test functions are not extracted.",
            "Untested quality/performance statements remain Unverified.",
            f"Execution mode: {exec_mode_str}.",
        ]
        if errors_so_far:
            limitations.append(
                f"Pipeline encountered {len(errors_so_far)} error(s) — see trace for details."
            )

        report = Report(
            job_id=job_id,
            created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            exec_mode=exec_mode_str,
            summary=summary,
            requirements=requirement_verifications,
            test_results=test_results,
            evidence_items=evidence_items,
            candidate_sets=report_candidates,
            validated_links=validated_links,
            rejected_claims=rejected_claims,
            limitations=limitations,
            investigation_termination_reason=investigation_termination_reason,
            investigation_iterations=investigation_iteration,
            investigation_requests_accepted=investigation_requests_accepted,
            investigation_requests_duplicate=investigation_requests_duplicate,
            investigation_requests_invalid=investigation_requests_invalid,
        )

        # Persist to disk
        report_path = job_dir / "report.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report.model_dump_json(indent=2))

        logger.info(
            "build_report: report saved to %s (V=%d, F=%d, U=%d)",
            report_path,
            summary.verified_count,
            summary.failed_count,
            summary.unverified_count,
        )

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "success",
            "report_path": str(report_path),
        })

        return {
            "report": report,
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []) + [stage],
            "errors": [],
        }

    except Exception as exc:
        logger.exception("Node '%s' failed: %s", stage, exc)
        error_record = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "stage": stage,
            "error": str(exc),
            "type": "stage_error",
        }
        trace_events.append(error_record)
        return {
            "failed_stage": stage,
            "errors": [error_record],
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []),
        }
