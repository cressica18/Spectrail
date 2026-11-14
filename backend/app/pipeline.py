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
import hashlib
import hmac
import json
import logging
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import logging

logger = logging.getLogger(__name__)

from backend.app.graph.build import build_graph
from backend.app.ingest.requirements_parser import parse_requirements
from backend.app.llm.budget import make_budget_from_limits
from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.retrieval.linker import link_requirements_to_evidence, validate_proposed_claim
from backend.app.retrieval.retriever import HybridRetriever
from backend.app.sandbox.modes import ExecutionMode, get_configured_exec_mode
from backend.app.sandbox.policy import resolve_execution
from backend.app.schemas import (
    JobSource,
    JobStage,
    Report,
    Requirement,
)
from backend.app.trace.writer import TraceWriter


def _persist_job_ownership(
    job_dir: Path,
    job_id: str,
    upload_code: str | None,
    job_source: JobSource | None = None,
) -> None:
    """
    Persist job ownership metadata and job source to disk.
    
    Writes a small JSON file containing the ownership HMAC and source.
    This allows ownership verification after process restart.
    Raw upload codes are never persisted.
    """
    try:
        from backend.app.api.routes import _compute_ownership_hmac
        ownership_hmac = _compute_ownership_hmac(upload_code or "", job_id) if upload_code else ""
        
        meta = {
            "job_id": job_id,
            "ownership_hmac": ownership_hmac,
            "job_source": job_source.value if hasattr(job_source, "value") else (job_source or None),
            "version": 1,
        }
        meta_path = job_dir / "job_meta.json"
        meta_path.write_text(json.dumps(meta), encoding="utf-8")
    except Exception:
        # Non-fatal: ownership metadata write failure doesn't block the pipeline
        pass


def _load_job_ownership(job_dir: Path) -> str:
    """
    Load job ownership HMAC from disk.
    
    Returns the stored HMAC string, or empty string if not found/invalid.
    """
    try:
        meta_path = job_dir / "job_meta.json"
        if not meta_path.exists():
            return ""
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data.get("ownership_hmac", "")
    except Exception:
        return ""


def _load_job_meta(job_dir: Path) -> dict[str, Any]:
    """
    Load job metadata dict from disk.
    
    Returns the metadata dict, or empty dict if not found/invalid.
    """
    try:
        meta_path = job_dir / "job_meta.json"
        if not meta_path.exists():
            return {}
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


# In-memory registry for jobs and partial reports
JOBS_STORE: dict[str, dict[str, Any]] = {}

# Compiled graph singleton (built once per process)
_GRAPH = None


def _get_default_job_ttl() -> int:
    """Default TTL: 1 hour (3600s) for hosted_demo profile, 24 hours (86400s) for local/dev."""
    profile = os.environ.get("SPECTRAIL_DEPLOYMENT_PROFILE", "").lower().strip()
    if profile == "hosted_demo":
        return 3600
    return 86400


# Job TTL configuration (seconds) - default 1 hour in hosted_demo, 24 hours otherwise
_raw_ttl = os.environ.get("SPECTRAIL_JOB_TTL_SECONDS")
_JOB_TTL_SECONDS = int(_raw_ttl) if _raw_ttl else _get_default_job_ttl()

# Max concurrent jobs - default 10
_MAX_CONCURRENT_JOBS = int(os.environ.get("SPECTRAIL_MAX_CONCURRENT_JOBS", "10"))
# Cleanup interval (seconds) - default 1 hour
_CLEANUP_INTERVAL_SECONDS = int(os.environ.get("SPECTRAIL_CLEANUP_INTERVAL_SECONDS", "3600"))

# Validate TTL values at startup
if _JOB_TTL_SECONDS <= 0:
    _JOB_TTL_SECONDS = 86400  # Fallback to 24 hours
if _CLEANUP_INTERVAL_SECONDS <= 0:
    _CLEANUP_INTERVAL_SECONDS = 3600  # Fallback to 1 hour

# Concurrency control lock
_concurrency_lock = threading.Lock()
# Active job count including reserved slots (for atomic check-and-reserve)
_active_job_count = 0

# Background cleanup thread
_cleanup_thread: threading.Thread | None = None
_cleanup_stop_event = threading.Event()

# Track active job cancellation for graceful shutdown
_shutdown_requested = False


def _get_graph():
    """Lazily build and cache the compiled LangGraph pipeline."""
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def _start_cleanup_task() -> None:
    """Start the background job cleanup thread."""
    global _cleanup_thread
    if _cleanup_thread is not None and _cleanup_thread.is_alive():
        return
    _cleanup_stop_event.clear()
    _cleanup_thread = threading.Thread(target=_cleanup_loop, daemon=True)
    _cleanup_thread.start()


def _cleanup_loop() -> None:
    """Background loop to clean up expired job directories."""
    logger = logging.getLogger(__name__)
    while not _cleanup_stop_event.is_set():
        try:
            cleanup_expired_jobs()
        except Exception as exc:
            logger.error("Cleanup loop error: %s", exc)
        _cleanup_stop_event.wait(_CLEANUP_INTERVAL_SECONDS)


def stop_cleanup_task() -> None:
    """Stop the background cleanup thread and cancel active jobs."""
    global _shutdown_requested
    _shutdown_requested = True
    
    # Signal cleanup thread to stop
    _cleanup_stop_event.set()
    
    # Wait for cleanup thread to finish
    global _cleanup_thread
    if _cleanup_thread is not None:
        _cleanup_thread.join(timeout=10.0)
        _cleanup_thread = None
    
    # Cancel any active jobs by marking them as failed
    _cancel_active_jobs()


def _cancel_active_jobs() -> None:
    """Mark all active jobs as cancelled due to shutdown."""
    logger = logging.getLogger(__name__)
    cancelled_count = 0
    for job_id, job_info in JOBS_STORE.items():
        stage = job_info.get("stage")
        if stage not in (JobStage.COMPLETED, JobStage.FAILED):
            job_info["stage"] = JobStage.FAILED
            job_info["error"] = "Job cancelled due to application shutdown"
            cancelled_count += 1
            logger.warning("Cancelled active job %s due to shutdown", job_id)
    if cancelled_count:
        logger.info("Cancelled %d active job(s) during shutdown", cancelled_count)


def is_shutdown_requested() -> bool:
    """Check if application shutdown has been requested."""
    return _shutdown_requested


def cleanup_expired_jobs(data_dir: Path | None = None) -> int:
    """
    Remove job directories older than JOB_TTL_SECONDS.
    
    Only removes jobs that are in COMPLETED or FAILED state (not active).
    Uses job start_time from JOBS_STORE or directory mtime as fallback.
    
    Returns the number of jobs cleaned up.
    """
    data_dir = data_dir or Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    if not data_dir.exists():
        return 0

    cutoff = time.time() - _JOB_TTL_SECONDS
    cleaned = 0

    for job_dir in data_dir.iterdir():
        if not job_dir.is_dir():
            continue
        # Skip hidden files like .daily_token_cap.json
        if job_dir.name.startswith("."):
            continue
        
        job_id = job_dir.name
        
        # Check if job is active in memory
        job_info = JOBS_STORE.get(job_id)
        if job_info is not None:
            stage = job_info.get("stage")
            # Never delete active jobs
            if stage not in (JobStage.COMPLETED, JobStage.FAILED):
                continue
            # Use start_time if available, else mtime
            job_time = job_info.get("start_time", job_dir.stat().st_mtime)
        else:
            # Not in memory - use directory mtime
            try:
                job_time = job_dir.stat().st_mtime
            except OSError:
                continue
        
        if job_time < cutoff:
            try:
                shutil.rmtree(job_dir, ignore_errors=False)
                cleaned += 1
                # Also remove from in-memory store if present
                JOBS_STORE.pop(job_id, None)
            except Exception as exc:
                # Log but don't fail the entire cleanup
                import logging
                logging.getLogger(__name__).warning(
                    "Failed to clean up job directory %s: %s", job_id, exc
                )

    return cleaned


def cancel_job(job_id: str) -> bool:
    """
    Request cancellation of a running job.
    
    Sets the ``cancelled`` flag on the in-memory job info. Graph nodes
    check this flag via ``check_deadline_or_cancelled`` and route to
    finalize_partial if set.
    
    Returns True if the job was found and marked for cancellation,
    False if the job does not exist or is already terminal.
    """
    with _concurrency_lock:
        job_info = JOBS_STORE.get(job_id)
        if job_info is None:
            return False
        stage = job_info.get("stage")
        if stage in (JobStage.COMPLETED, JobStage.FAILED):
            return False
        job_info["cancelled"] = True
        job_info["cancel_requested_at"] = time.time()
        logger.info("Cancellation requested for job %s", job_id)
        return True


def is_job_cancelled(job_id: str) -> bool:
    """Check whether a job has been requested for cancellation."""
    with _concurrency_lock:
        job_info = JOBS_STORE.get(job_id)
        if job_info is None:
            return False
        return bool(job_info.get("cancelled"))


def get_active_job_count() -> int:
    """Return the number of currently active (non-completed/failed) jobs."""
    with _concurrency_lock:
        return _active_job_count


def _cleanup_repo_dir(job_dir: Path) -> None:
    """Delete the extracted repo/ subdirectory after a USER_UPLOAD job completes.

    Removes only the 'repo/' subdirectory inside job_dir, preserving
    report.json, report.partial.json, trace.jsonl, and job_meta.json
    so the report remains accessible until TTL expiry.

    This is a best-effort operation; failures are logged but not raised.
    """
    repo_dir = job_dir / "repo"
    if repo_dir.exists() and repo_dir.is_dir():
        try:
            shutil.rmtree(repo_dir)
            logging.getLogger(__name__).info(
                "Deleted uploaded repo dir: %s", repo_dir
            )
        except Exception as exc:
            logging.getLogger(__name__).warning(
                "Failed to delete repo dir %s: %s", repo_dir, exc
            )


def can_accept_new_job() -> tuple[bool, str | None]:
    """Check if a new job can be accepted based on concurrency limits."""
    with _concurrency_lock:
        if _active_job_count >= _MAX_CONCURRENT_JOBS:
            return False, f"Maximum concurrent jobs ({_MAX_CONCURRENT_JOBS}) reached"
        return True, None


def _reserve_job_slot() -> bool:
    """
    Atomically check and reserve a job slot.
    
    Returns True if slot was reserved, False if at capacity.
    """
    with _concurrency_lock:
        global _active_job_count
        if _active_job_count >= _MAX_CONCURRENT_JOBS:
            return False
        _active_job_count += 1
        return True


def _release_job_slot() -> None:
    """Release a reserved job slot."""
    with _concurrency_lock:
        global _active_job_count
        _active_job_count = max(0, _active_job_count - 1)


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
    upload_code: str | None = None,
    job_source: JobSource | None = None,
) -> Report:
    """
    Execute the end-to-end verification pipeline via LangGraph and return the Report.

    Backward-compatible with Phase 2–6 callers. All existing keyword arguments
    are preserved. New arguments:
        max_investigations: 0 = baseline (Phase 7), >0 = investigation loop (Phase 9).
        job_source: JobSource.BUNDLED_EXAMPLE or JobSource.USER_UPLOAD.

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
        job_source: Source of the verification job (server-determined).

    Returns:
        Report: Completed (or partial on error) verification report.

    Raises:
        ValueError: If neither zip_bytes nor repo_dir_override is provided,
                    or if requirements_text is missing when requirements is None.
        RuntimeError: If maximum concurrent jobs limit is reached.
    """
    # Atomically check and reserve a job slot
    if not _reserve_job_slot():
        raise RuntimeError(f"Maximum concurrent jobs ({_MAX_CONCURRENT_JOBS}) reached")

    try:
        # Start background cleanup task on first job
        _start_cleanup_task()

        job_id = job_id or str(uuid.uuid4())
        configured_mode = exec_mode or get_configured_exec_mode()
        resolved_job_source = job_source or (JobSource.USER_UPLOAD if zip_bytes is not None else JobSource.BUNDLED_EXAMPLE)
        exec_mode = configured_mode
        data_dir = data_dir or Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
        job_dir = (data_dir / job_id).resolve()
        job_dir.mkdir(parents=True, exist_ok=True)

        # Register job in memory store with initial state
        job_start_time = time.time()
        job_deadline = job_start_time + limits.max_job_duration_seconds
        from backend.app.api.routes import _compute_ownership_hmac
        ownership_hmac = _compute_ownership_hmac(upload_code or "", job_id) if upload_code else ""
        JOBS_STORE[job_id] = {
            "job_id": job_id,
            "stage": JobStage.INDEXING,
            "progress": 0.05,
            "error": None,
            "report": None,
            "trace": [],
            "start_time": job_start_time,
            "ownership_hmac": ownership_hmac,
            "job_source": resolved_job_source,
            "cancelled": False,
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
            "job_source": resolved_job_source,
            "exec_mode": exec_mode,
            "limits": limits,
            "deadline": job_deadline,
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

        # Check for shutdown request before starting pipeline
        if is_shutdown_requested():
            raise RuntimeError("Job cancelled: application shutdown requested")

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

        # If the job was cancelled during execution, mark as failed
        if is_job_cancelled(job_id):
            JOBS_STORE[job_id]["stage"] = JobStage.FAILED
            JOBS_STORE[job_id]["error"] = "Job was cancelled"
            trace_writer.emit("job_cancelled", stage="pipeline", job_id=job_id)
            raise RuntimeError("Job was cancelled during execution")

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

        # Persist job state to disk for recovery after process restart
        try:
            from backend.app.graph.reliability import persist_job_state
            job_info = JOBS_STORE.get(job_id, {})
            persist_job_state(job_dir, job_id, {
                "stage": job_info.get("stage"),
                "progress": job_info.get("progress", 0.0),
                "failed_stage": failed_stage,
                "completed_stages": completed,
                "errors": errors,
                "indexed_languages": final_state.get("indexed_languages", []),
                "index_warnings": final_state.get("index_warnings", []),
            })
        except Exception:
            pass  # Non-fatal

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
            # Persist ownership metadata for post-restart verification
            _persist_job_ownership(job_dir, job_id, upload_code, resolved_job_source)
            # Hygiene: delete extracted repo/ directory for USER_UPLOAD jobs
            # once the pipeline is complete (report + trace are kept until TTL).
            # BUNDLED_EXAMPLE jobs share a read-only fixture dir; never delete those.
            if resolved_job_source == JobSource.USER_UPLOAD:
                _cleanup_repo_dir(job_dir)
            return report

        # Edge case: graph completed but no report (finalize_partial itself failed)
        JOBS_STORE[job_id]["stage"] = JobStage.FAILED
        JOBS_STORE[job_id]["error"] = "Pipeline produced no report (check trace for details)"
        trace_writer.emit("job_end", stage="pipeline", outcome="no_report")
        _persist_job_ownership(job_dir, job_id, upload_code, resolved_job_source)
        if resolved_job_source == JobSource.USER_UPLOAD:
            _cleanup_repo_dir(job_dir)
        raise RuntimeError("Pipeline completed but produced no report — check trace")
    finally:
        _release_job_slot()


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
