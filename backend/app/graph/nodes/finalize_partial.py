"""
backend/app/graph/nodes/finalize_partial.py
============================================
Graph node X: Partial result finalization on pipeline error.

Called when any upstream node sets state["failed_stage"]. Preserves all
evidence already collected up to the failure point and marks unresolved
conditions with UNV_PIPELINE_ERROR (naming the failing stage).

This node never raises: it is the error handler of last resort.

On completion writes:
  - report: Report (partial)
"""

from __future__ import annotations

import datetime
import json
import logging
from pathlib import Path
from typing import Any

from backend.app.graph.nodes.build_report import build_ai_usage_summary
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    atomic_write_json,
    check_disk_space,
    route_on_deadline_or_cancelled,
)
from backend.app.schemas import (
    AIUsageSummary,
    Condition,
    ConditionStatus,
    ConditionVerification,
    ExecutionSummary,
    JobSource,
    Requirement,
    ReasonCode,
    Report,
    ReportSummary,
    RequirementStatus,
    RequirementVerification,
    TestResults,
    ValidatedLink,
    RejectedClaim,
)

logger = logging.getLogger(__name__)


def node_finalize_partial(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node X: Build a partial report from whatever state exists.

    Marks conditions not yet established as UNV_PIPELINE_ERROR, preserving
    any already-validated links and test results.
    """
    stage = "finalize_partial"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    try:
        # Enforce deadline and cancellation before doing work
        check_deadline_or_cancelled(state, stage)

        job_id: str = state.get("job_id", "unknown")
        job_dir: Path | None = state.get("job_dir")
        failed_stage: str = state.get("failed_stage", "unknown")
        exec_mode = state.get("exec_mode")
        exec_mode_str = exec_mode.value if exec_mode else "disabled"

        requirements: list[Requirement] = state.get("requirements") or []
        validated_links: list[ValidatedLink] = state.get("validated_links") or []
        rejected_claims: list[RejectedClaim] = state.get("rejected_claims") or []
        test_results: TestResults = state.get("test_results") or TestResults()
        index = state.get("index")
        candidate_sets = state.get("candidate_sets") or {}
        errors_so_far: list[dict] = state.get("errors") or []

        # Build partial requirement verifications
        links_by_cond: dict[str, list[ValidatedLink]] = {}
        for link in validated_links:
            links_by_cond.setdefault(link.condition_id, []).append(link)

        requirement_verifications: list[RequirementVerification] = []

        for req in requirements:
            cond_verifs = []
            for cond in req.conditions:
                cond_links = links_by_cond.get(cond.id, [])
                cand_ids: list[str] = []
                c_cand = candidate_sets.get(cond.id)
                if c_cand:
                    cand_ids = c_cand.all_candidate_ids

                # Use whatever evidence is available; mark the rest as pipeline error
                if cond_links:
                    # Use deterministic engine for already-linked conditions
                    from backend.app.status.engine import compute_condition_status
                    c_verif = compute_condition_status(
                        condition=cond,
                        links=cond_links,
                        test_results=test_results,
                        is_ambiguous=req.ambiguity_blocked,
                    )
                    c_verif.candidate_evidence_ids = cand_ids
                else:
                    # No evidence — pipeline error
                    c_verif = ConditionVerification(
                        condition_id=cond.id,
                        status=ConditionStatus.UNRESOLVED,
                        reason_code=ReasonCode.UNV_PIPELINE_ERROR,
                        candidate_evidence_ids=cand_ids,
                        explanation=(
                            f"Pipeline error in stage '{failed_stage}' — "
                            "no evidence could be collected for this condition."
                        ),
                    )
                cond_verifs.append(c_verif)

            # Aggregate requirement status conservatively
            has_failed = any(c.status == ConditionStatus.FAILED for c in cond_verifs)
            has_unresolved = any(c.status == ConditionStatus.UNRESOLVED for c in cond_verifs)

            if req.ambiguity_blocked:
                req_status = RequirementStatus.UNVERIFIED
                reason = ReasonCode.UNV_NOT_TESTABLE
                explanation = "Requirement is marked ambiguous or non-testable."
            elif has_failed:
                req_status = RequirementStatus.FAILED
                reason = None
                explanation = "At least one condition has a failing test."
            elif has_unresolved:
                req_status = RequirementStatus.UNVERIFIED
                reason = ReasonCode.UNV_PIPELINE_ERROR
                explanation = f"Pipeline error in stage '{failed_stage}' prevented full verification."
            else:
                req_status = RequirementStatus.VERIFIED
                reason = None
                explanation = "All conditions verified before pipeline error."

            requirement_verifications.append(
                RequirementVerification(
                    req_id=req.id,
                    title=req.title,
                    status=req_status,
                    conditions=cond_verifs,
                    reason_code=reason,
                    explanation=explanation,
                )
            )

        summary = ReportSummary(
            total_requirements=len(requirement_verifications),
            verified_count=sum(1 for r in requirement_verifications if r.status == RequirementStatus.VERIFIED),
            failed_count=sum(1 for r in requirement_verifications if r.status == RequirementStatus.FAILED),
            unverified_count=sum(1 for r in requirement_verifications if r.status == RequirementStatus.UNVERIFIED),
            total_tests=test_results.total,
            tests_passed=test_results.passed,
            tests_failed=test_results.failed,
        )

        evidence_items = list(index.items.values()) if index else []
        report_candidates: dict[str, list[str]] = {
            cid: cs.all_candidate_ids for cid, cs in candidate_sets.items()
        }

        job_source = state.get("job_source", JobSource.BUNDLED_EXAMPLE)
        job_source_str = job_source.value if hasattr(job_source, "value") else str(job_source)
        uploaded_code_executed = bool(test_results.executed and job_source == JobSource.USER_UPLOAD)
        execution_summary = ExecutionSummary(
            mode=test_results.exec_mode or exec_mode_str,
            source=job_source_str,
            uploaded_code_executed=uploaded_code_executed,
            reason=test_results.raw_error if not test_results.executed else None,
        )

        ai_usage = build_ai_usage_summary(state, state.get("budget"), trace_events)

        limitations = [
            f"PARTIAL REPORT: Pipeline error occurred in stage '{failed_stage}'.",
            "Results reflect only evidence collected before the failure.",
            f"Execution mode: {test_results.exec_mode or exec_mode_str}.",
        ]
        if not test_results.executed:
            limitations.append("Uploaded code and tests were not executed.")
        if ai_usage.fallback_used:
            reasons_str = f" ({'; '.join(ai_usage.fallback_reasons)})" if ai_usage.fallback_reasons else ""
            limitations.append(f"AI extraction fell back to parser{reasons_str}.")
        for err in errors_so_far[:3]:
            limitations.append(f"Error: {err.get('error', 'unknown')[:120]}")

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
            execution=execution_summary,
            ai_usage=ai_usage,
        )

        # Persist partial report (atomic write to prevent corrupted JSON)
        if job_dir:
            partial_path = job_dir / "report.partial.json"
            partial_path.parent.mkdir(parents=True, exist_ok=True)

            # Check disk space before writing
            disk_error = check_disk_space(partial_path)
            if disk_error:
                raise RuntimeError(disk_error)

            atomic_write_json(partial_path, report.model_dump())

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "partial",
            "failed_stage": failed_stage,
        })

        logger.warning(
            "finalize_partial: partial report built after failure in '%s'",
            failed_stage,
        )

        return {
            "report": report,
            "requirement_verifications": requirement_verifications,
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []) + [stage],
        }

    except (PipelineDeadlineExceeded, JobCancelled) as exc:
        logger.warning("Node '%s' %s: %s", stage, type(exc).__name__, exc)
        return route_on_deadline_or_cancelled(state, stage, exc)
    except Exception as exc:
        # Last-resort: don't let finalize_partial itself crash silently
        logger.exception("finalize_partial itself failed: %s", exc)
        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "finalize_partial_error",
            "stage": stage,
            "error": str(exc),
        })
        return {
            "trace_events": trace_events,
        }
