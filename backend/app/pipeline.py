"""
backend/app/pipeline.py
=======================
SpecTrail verification pipeline entry point (Phase 7: LangGraph backend).

Provides a backward-compatible ``run_verification_pipeline`` function that:
1. Assembles graph state from caller-provided arguments.
2. Invokes the LangGraph StateGraph (built by ``build_graph``).
3. Persists trace events to disk.
4. Updates the in-memory JOBS_STORE.
5. Returns the completed (or partial) ``Report``.

The LangGraph graph handles the actual pipeline execution, including:
- Ingestion and repository extraction
- AST index building
- Requirements extraction (with fallback to parsed reqs)
- Parallel test execution
- Candidate retrieval
- Evidence linking and validation
- Deterministic status computation
- Report assembly

All internal module interfaces (extractor, inspector, linker, status engine)
are unchanged. This module is the integration layer only.
"""

from __future__ import annotations

import datetime
import json
import os
import uuid
from pathlib import Path
from typing import Any

from backend.app.graph.build import build_graph
from backend.app.ingest.requirements_parser import parse_requirements
from backend.app.llm.budget import make_budget_from_limits
from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.retrieval.linker import link_requirements_to_evidence, validate_proposed_claim
from backend.app.retrieval.retriever import HybridRetriever
from backend.app.sandbox.modes import ExecutionMode, get_configured_exec_mode
from backend.app.schemas import (
    JobStage,
    Report,
    Requirement,
)
from backend.app.trace.writer import TraceWriter


# In-memory registry for jobs and partial reports
JOBS_STORE: dict[str, dict[str, Any]] = {}

# Compiled graph singleton (built once per process)
_GRAPH = None


def _get_graph():
    """Lazily build and cache the compiled LangGraph pipeline."""
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def run_verification_pipeline(
    requirements_text: str | None = None,
    zip_bytes: bytes | None = None,
    job_id: str | None = None,
    exec_mode: ExecutionMode | None = None,
    data_dir: Path | None = None,
    repo_dir_override: Path | None = None,
    limits: JobLimits = DEFAULT_LIMITS,
    proposed_claims: list[dict[str, Any]] | None = None,
    trusted_hashes: set[str] | None = None,
    requirements: list[Requirement] | None = None,
    max_investigations: int = 0,
) -> Report:
    """
    Execute the end-to-end verification pipeline via LangGraph and return the Report.

    Backward-compatible with Phase 2–6 callers. All existing keyword arguments
    are preserved. New arguments:
        max_investigations: 0 = baseline (Phase 7), >0 = investigation loop (Phase 9).

    Args:
        requirements_text: Raw requirements document text.
        zip_bytes: ZIP archive bytes of the project repository.
        job_id: Optional job ID (auto-generated if not provided).
        exec_mode: Sandbox execution mode (auto-detected from env if not set).
        data_dir: Directory for job artefacts (auto-detected if not set).
        repo_dir_override: Use a pre-existing directory instead of ZIP extraction.
        limits: Resource and security limits for this job.
        proposed_claims: Optional pre-computed claim dicts (bypasses linker).
        trusted_hashes: Allowed repo tree hashes for trusted_only mode.
        requirements: Pre-parsed requirements (skips parsing from text).
        max_investigations: 0 = baseline (no investigation loop).

    Returns:
        Report: Completed (or partial on error) verification report.

    Raises:
        ValueError: If neither zip_bytes nor repo_dir_override is provided,
                    or if requirements_text is missing when requirements is None.
    """
    job_id = job_id or str(uuid.uuid4())
    exec_mode = exec_mode or get_configured_exec_mode()
    data_dir = data_dir or Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    job_dir = (data_dir / job_id).resolve()
    job_dir.mkdir(parents=True, exist_ok=True)

    # Register job in memory store with initial state
    JOBS_STORE[job_id] = {
        "stage": JobStage.INDEXING,
        "progress": 0.05,
        "error": None,
        "report": None,
        "trace": [],
    }

    trace_writer = TraceWriter(job_dir)
    trace_writer.emit("job_start", stage="pipeline", job_id=job_id, exec_mode=exec_mode.value)

    # If requirements provided pre-parsed, also need text for LLM extraction
    if requirements is not None and requirements_text is None:
        # Build synthetic text from requirements for extraction fallback
        requirements_text = "\n\n".join(
            f"## {r.title}\n{r.text}" for r in requirements
        )

    # Validate inputs before graph invocation
    if repo_dir_override is None and not zip_bytes:
        raise ValueError("Either zip_bytes or repo_dir_override must be provided")
    if requirements is None and (requirements_text is None or not requirements_text.strip()):
        raise ValueError("Either requirements or requirements_text must be provided")

    # Parse requirements eagerly (ingest node will use these as fallback)
    parsed_requirements = requirements
    if parsed_requirements is None and requirements_text:
        parsed_requirements = parse_requirements(requirements_text)

    # Build initial state for the graph
    initial_state: dict[str, Any] = {
        "job_id": job_id,
        "job_dir": job_dir,
        "exec_mode": exec_mode,
        "limits": limits,
        "budget": make_budget_from_limits(limits),
        "max_investigations": max_investigations,
        "requirements_text": requirements_text or "",
        "requirements": parsed_requirements or [],
        "has_pre_extracted_requirements": requirements is not None,
        "trusted_hashes": trusted_hashes,
        "zip_bytes": zip_bytes,
        "repo_dir": repo_dir_override,
        "index": None,
        "test_results": None,
        "candidate_sets": {},
        # Derived proposed claims (linker output). Re-derived from expanded
        # candidates on every investigation iteration; starts empty so the
        # deterministic linker runs on the first link_evidence pass.
        "proposed_claims": None,
        # Immutable injected pre-computed claims (adversarial evaluation /
        # pre-computed). Preserved across investigation iterations and never
        # wiped by the investigate node.
        "injected_proposed_claims": proposed_claims,
        "validated_links": [],
        "rejected_claims": [],
        "requirement_verifications": [],
        "report": None,
        "failed_stage": None,
        "errors": [],
        "trace_events": [],
        "completed_stages": [],
        # --- Investigation loop state (Phase 9) ---
        "investigation_iteration": 0,
        "investigation_termination_reason": None,
        "seen_request_hashes": [],
        "seen_evidence_ids": [],
        "investigation_requests": [],
        "investigation_fulfilled": [],
    }

    # --- Invoke the LangGraph pipeline ---
    JOBS_STORE[job_id]["stage"] = JobStage.INDEXING
    JOBS_STORE[job_id]["progress"] = 0.1

    try:
        graph = _get_graph()
        final_state = graph.invoke(initial_state)
    except Exception as exc:
        # Graph-level crash (should not happen — nodes handle their own errors)
        error_msg = f"Graph invocation error: {exc}"
        JOBS_STORE[job_id]["stage"] = JobStage.FAILED
        JOBS_STORE[job_id]["error"] = error_msg
        trace_writer.emit("graph_error", stage="pipeline", error=error_msg)
        raise

    # --- Extract and persist trace events ---
    trace_events: list[dict] = final_state.get("trace_events") or []
    for event in trace_events:
        # Write each graph trace event to the trace.jsonl file
        event_type = event.get("type", "event")
        stage = event.get("stage", "")
        extras = {k: v for k, v in event.items() if k not in ("type", "stage", "ts")}
        try:
            trace_writer.emit(event_type, stage=stage, **extras)
        except Exception:
            pass  # Trace writes are non-fatal

    # --- Update JOBS_STORE with final state ---
    report: Report | None = final_state.get("report")
    failed_stage: str | None = final_state.get("failed_stage")
    errors: list[dict] = final_state.get("errors") or []

    # Update progress based on completed stages
    completed = final_state.get("completed_stages") or []
    _update_progress(job_id, completed, failed_stage)

    if report is not None:
        JOBS_STORE[job_id]["report"] = report
        if failed_stage:
            JOBS_STORE[job_id]["stage"] = JobStage.FAILED
            JOBS_STORE[job_id]["error"] = f"Partial report — pipeline failed at '{failed_stage}'"
        else:
            JOBS_STORE[job_id]["stage"] = JobStage.COMPLETED
            JOBS_STORE[job_id]["progress"] = 1.0

        trace_writer.emit(
            "job_end",
            stage="pipeline",
            outcome="partial" if failed_stage else "success",
            failed_stage=failed_stage,
            error_count=len(errors),
        )
        return report

    # Edge case: graph completed but no report (finalize_partial itself failed)
    JOBS_STORE[job_id]["stage"] = JobStage.FAILED
    JOBS_STORE[job_id]["error"] = "Pipeline produced no report (check trace for details)"
    trace_writer.emit("job_end", stage="pipeline", outcome="no_report")
    raise RuntimeError("Pipeline completed but produced no report — check trace")


def _update_progress(job_id: str, completed_stages: list[str], failed_stage: str | None) -> None:
    """Update JOBS_STORE progress based on completed stages."""
    stage_weights = {
        "ingest": 0.1,
        "index_repo": 0.25,
        "extract_requirements": 0.4,
        "run_tests": 0.5,
        "retrieve_candidates": 0.6,
        "link_evidence": 0.7,
        "validate_evidence": 0.75,
        "assess_sufficiency": 0.8,
        "compute_status": 0.9,
        "build_report": 1.0,
        "finalize_partial": 0.95,
    }

    # Map stage names to JobStage enum values
    stage_to_job_stage = {
        "ingest": JobStage.INDEXING,
        "index_repo": JobStage.INDEXING,
        "extract_requirements": JobStage.LINKING_EVIDENCE,
        "run_tests": JobStage.RUNNING_TESTS,
        "retrieve_candidates": JobStage.LINKING_EVIDENCE,
        "link_evidence": JobStage.LINKING_EVIDENCE,
        "validate_evidence": JobStage.LINKING_EVIDENCE,
        "assess_sufficiency": JobStage.COMPUTING_STATUS,
        "compute_status": JobStage.COMPUTING_STATUS,
        "build_report": JobStage.COMPLETED,
        "finalize_partial": JobStage.FAILED,
    }

    max_progress = 0.0
    last_stage = None
    for stage in completed_stages:
        weight = stage_weights.get(stage, 0.0)
        if weight > max_progress:
            max_progress = weight
            last_stage = stage

    if last_stage:
        JOBS_STORE[job_id]["progress"] = max_progress
        job_stage = stage_to_job_stage.get(last_stage)
        if job_stage and not failed_stage:
            JOBS_STORE[job_id]["stage"] = job_stage


# ---------------------------------------------------------------------------
# Convenience wrapper (kept for backward compatibility with Phase 2–6 tests)
# ---------------------------------------------------------------------------

def link_evidence_deterministically(
    requirements,
    index,
) -> tuple:
    """Backward-compatible convenience wrapper."""
    retriever = HybridRetriever(index)
    _, v_links, r_claims = link_requirements_to_evidence(requirements, index, retriever)
    return v_links, r_claims
