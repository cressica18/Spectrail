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
import os
from pathlib import Path
from typing import Any, Optional

from backend.app.schemas import (
    AIUsageSummary,
    ExecutionSummary,
    JobSource,
    Report,
    ReportSummary,
    RequirementStatus,
    TestResults,
    ValidatedLink,
    RejectedClaim,
    RequirementVerification,
)
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    atomic_write_json,
    check_disk_space,
    route_on_deadline_or_cancelled,
)

logger = logging.getLogger(__name__)


def build_ai_usage_summary(
    state: dict[str, Any],
    budget: Optional[Any],
    trace_events: list[dict],
) -> AIUsageSummary:
    """Extract truthful AI usage metrics from budget and trace events."""
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    gemini_model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    groq_model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b").strip()

    extraction_configured = bool(gemini_key and gemini_model)
    investigation_configured = bool(groq_key and groq_model)
    llm_configured = extraction_configured or investigation_configured

    # Determine actual providers/models used from trace events (truthful telemetry).
    # Fall back to env-based determination when no call traces carry provider info
    # (e.g. tests that mock complete_json and append their own events).
    _PROVIDER_DISPLAY = {
        "gemini": "Google Gemini",
        "groq": "Groq",
    }
    used_providers: set[str] = set()
    used_models: set[str] = set()
    for ev in trace_events:
        if ev.get("type") == "llm_call" and not ev.get("cache_hit"):
            p = ev.get("provider")
            m = ev.get("model")
            if p:
                used_providers.add(p)
            if m:
                used_models.add(m)

    if used_providers:
        provider = ", ".join(_PROVIDER_DISPLAY.get(p, p) for p in sorted(used_providers))
        model_id = next(iter(used_models)) if used_models else gemini_model
    else:
        model_id = gemini_model
        provider = "Google Gemini + Groq"
        if extraction_configured and not investigation_configured:
            provider = "Google Gemini"
        elif investigation_configured and not extraction_configured:
            provider = "Groq"

    live_calls = budget.calls if budget else 0
    cache_hits = budget.cache_hits if budget else 0
    tokens_in = budget.tokens_in if budget else 0
    tokens_out = budget.tokens_out if budget else 0

    # Fallback to scanning trace_events if budget was absent
    if not budget:
        for ev in trace_events:
            if ev.get("type") == "llm_call":
                if ev.get("cache_hit"):
                    cache_hits += 1
                else:
                    live_calls += 1
                    tokens_in += ev.get("tokens_in", 0)
                    tokens_out += ev.get("tokens_out", 0)

    # Determine extraction source and fallbacks
    extraction_source = "parser_fallback"
    fallback_used = False
    fallback_reasons: list[str] = []

    has_pre_extracted = bool(state.get("has_pre_extracted_requirements"))
    extract_events = [e for e in trace_events if e.get("stage") == "extract_requirements"]

    for e in extract_events:
        if e.get("type") == "stage_error" or e.get("outcome") in ("fallback", "skipped_pre_extracted", "failure"):
            fallback_used = True
            err = e.get("error") or e.get("stage_error")
            if err and str(err) not in fallback_reasons:
                sanitized = str(err)
                for k in (gemini_key, groq_key):
                    if k and len(k) > 5:
                        sanitized = sanitized.replace(k, "[REDACTED]")
                fallback_reasons.append(sanitized)

    extract_llm_calls = [e for e in extract_events if e.get("type") == "llm_call"]
    if extract_llm_calls and not fallback_used:
        if all(c.get("cache_hit") for c in extract_llm_calls):
            extraction_source = "llm_cache"
        else:
            extraction_source = "llm_live"
    else:
        fallback_used = True
        extraction_source = "parser_fallback"
        if not fallback_reasons:
            if has_pre_extracted:
                fallback_reasons.append("Pre-extracted requirements used (bundled example or caller-supplied)")
            elif not extraction_configured:
                fallback_reasons.append("GEMINI_API_KEY or GEMINI_MODEL not configured")
            else:
                fallback_reasons.append("LLM extraction was not invoked or did not produce results")

    max_inv = state.get("max_investigations", 0)
    inv_iter = state.get("investigation_iteration", 0)

    return AIUsageSummary(
        llm_configured=llm_configured,
        provider=provider,
        model_id=model_id,
        live_calls=live_calls,
        cache_hits=cache_hits,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        extraction_source=extraction_source,
        fallback_used=fallback_used,
        fallback_reasons=fallback_reasons,
        investigation_enabled=bool(max_inv > 0),
        investigation_iterations=inv_iter,
    )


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
        # Enforce deadline and cancellation before doing work
        check_deadline_or_cancelled(state, stage)

        job_id: str = state["job_id"]
        job_dir: Path = state["job_dir"]
        exec_mode = state.get("exec_mode")
        exec_mode_str = exec_mode.value if exec_mode else "disabled"
        job_source = state.get("job_source", JobSource.BUNDLED_EXAMPLE)
        job_source_str = job_source.value if hasattr(job_source, "value") else str(job_source)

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

        # Serialize AST structural relationships (actual link data, not reconstructions).
        # These are included as-is so the traceability graph can show symbol<->test
        # relationships without relying on name-based reconstruction.
        symbol_to_test_links: dict[str, list[str]] = {}
        test_to_symbol_links: dict[str, list[str]] = {}
        if index is not None:
            symbol_to_test_links = {k: list(v) for k, v in index.symbol_to_test_links.items()}
            test_to_symbol_links = {k: list(v) for k, v in index.test_to_symbol_links.items()}

        # Build execution summary
        uploaded_code_executed = bool(test_results.executed and job_source == JobSource.USER_UPLOAD)
        execution_summary = ExecutionSummary(
            mode=test_results.exec_mode or exec_mode_str,
            source=job_source_str,
            uploaded_code_executed=uploaded_code_executed,
            reason=test_results.raw_error if not test_results.executed else None,
        )

        # Build AI usage summary
        ai_usage = build_ai_usage_summary(state, state.get("budget"), trace_events_all)

        # Build limitations list truthfully
        limitations = []
        if test_results.executed:
            limitations.append("Verification statuses reflect static AST analysis and sandboxed test execution.")
            if test_results.collection_errors:
                limitations.append(
                    f"Test runner encountered {len(test_results.collection_errors)} collection error(s) (e.g. missing dependencies: {'; '.join(test_results.collection_errors[:2])})."
                )
        else:
            if test_results.raw_error:
                limitations.append(
                    f"Test execution unavailable: {test_results.raw_error}. Verdicts requiring runtime evidence are Unverified."
                )
            elif os.environ.get("SPECTRAIL_DEPLOYMENT_PROFILE", "").lower() == "hosted_demo":
                limitations.append(
                    "Uploaded code and tests were not executed in this hosted demo; verdicts requiring runtime evidence are Unverified."
                )
            else:
                limitations.append(
                    "Uploaded code and tests were not executed; verdicts requiring runtime evidence are Unverified."
                )
            limitations.append("Verification statuses reflect static AST analysis only.")

        if ai_usage.fallback_used:
            reasons_str = f" ({'; '.join(ai_usage.fallback_reasons)})" if ai_usage.fallback_reasons else ""
            limitations.append(
                f"AI extraction fell back to regex/heuristic parser{reasons_str}; LLM extraction was not completed."
            )
        elif ai_usage.extraction_source == "llm_live":
            limitations.append(
                f"Requirements extracted via {ai_usage.provider} ({ai_usage.model_id or 'default'}) ({ai_usage.live_calls} live API call(s))."
            )
        elif ai_usage.extraction_source == "llm_cache":
            limitations.append(
                f"Requirements extracted via cache for {ai_usage.provider} ({ai_usage.model_id or 'default'})."
            )

        limitations.extend([
            "Helper-function assertions outside test functions are not extracted.",
            "Untested quality/performance statements remain Unverified.",
            f"Execution mode: {test_results.exec_mode or exec_mode_str}.",
        ])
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
            execution=execution_summary,
            ai_usage=ai_usage,
            symbol_to_test_links=symbol_to_test_links,
            test_to_symbol_links=test_to_symbol_links,
        )

        # Persist to disk (atomic write to prevent corrupted partial JSON)
        report_path = job_dir / "report.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)

        # Check disk space before writing
        disk_error = check_disk_space(report_path)
        if disk_error:
            raise RuntimeError(disk_error)

        atomic_write_json(report_path, report.model_dump())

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
        return {
            "failed_stage": stage,
            "errors": [error_record],
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []),
        }
