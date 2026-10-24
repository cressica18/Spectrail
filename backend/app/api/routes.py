"""
backend/app/api/routes.py
=========================
FastAPI HTTP endpoints for SpecTrail job lifecycle, health checks, config, and reports.

Phase 7 changes:
  - GET /api/jobs/{id}/trace now reads from disk (trace.jsonl) instead of
    the in-memory trace list (which is now always empty in the graph-backed pipeline).
  - Added job ID format validation to all job endpoints.
  - Execution mode is accurately reported from env, not assumed.
  - Stack traces, file paths, and secrets are never exposed in responses.
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

from backend.app.limits import DEFAULT_LIMITS
from backend.app.pipeline import (
    JOBS_STORE,
    run_verification_pipeline,
    cleanup_expired_jobs,
    can_accept_new_job,
    _MAX_CONCURRENT_JOBS,
    _JOB_TTL_SECONDS,
)
from backend.app.sandbox.modes import get_configured_exec_mode
from backend.app.schemas import (
    ConfigResponse,
    CreateJobResponse,
    JobStage,
    JobStatusResponse,
    Report,
)
from backend.app.trace.writer import TraceWriter

api_router = APIRouter(prefix="/api")

_DATA_DIR = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))

# UUID format characters for fast validation (no full regex needed)
_UUID_LEN = 36

# Upload access code (optional, for public demo protection)
# If empty (default), upload endpoints are open - suitable for local development only.
# In production/public demos, SET THIS to a strong random value.
_UPLOAD_CODE = os.environ.get("SPECTRAIL_UPLOAD_CODE", "").strip()

# Admin secret (optional, separate from upload code for operational endpoints)
# If empty (default), admin endpoints are open - suitable for local development only.
# In production, SET THIS to a strong random value.
_ADMIN_SECRET = os.environ.get("SPECTRAIL_ADMIN_SECRET", "").strip()


def _require_upload_code(request: Request) -> None:
    """Enforce upload access code if configured. Applies to POST /jobs and /jobs/example."""
    if _UPLOAD_CODE:
        # Check header first (for API clients), then query param (for browser forms)
        provided = request.headers.get("X-Upload-Code") or request.query_params.get("upload_code")
        if provided != _UPLOAD_CODE:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing upload code",
            )
    else:
        # No upload code configured - open access (development only)
        import logging
        logging.getLogger(__name__).debug("Upload code not configured - allowing open access")


def _require_admin_secret(request: Request) -> None:
    """Enforce admin secret if configured. Applies to admin endpoints."""
    if _ADMIN_SECRET:
        provided = request.headers.get("X-Admin-Secret") or request.query_params.get("admin_secret")
        if provided != _ADMIN_SECRET:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing admin secret",
            )
    else:
        # No admin secret configured - open access (development only)
        import logging
        logging.getLogger(__name__).debug("Admin secret not configured - allowing open access")


def _validate_job_id(job_id: str) -> None:
    """Raise 404 if job_id is not a valid UUID string (prevents path traversal)."""
    if len(job_id) != _UUID_LEN:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    try:
        uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )


def _verify_job_ownership(request: Request, job: dict[str, Any]) -> None:
    """
    Verify that the request has the correct upload code for this job.
    
    If the job was created with an upload code, the same code must be provided
    to access the job. If no upload code was configured when the job was created,
    access is allowed (backward compatibility for jobs created before this feature).
    """
    job_upload_code = job.get("upload_code")
    if job_upload_code:
        provided = request.headers.get("X-Upload-Code") or request.query_params.get("upload_code")
        if provided != job_upload_code:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid upload code for this job",
            )


def _get_job_or_404(job_id: str, request: Request | None = None) -> dict[str, Any]:
    """Retrieve job from store or disk, or raise 404."""
    job = JOBS_STORE.get(job_id)
    if job:
        if request is not None:
            _verify_job_ownership(request, job)
        return job

    # After a process restart, JOBS_STORE is empty but reports may persist on disk.
    # Fall back to disk so previously completed jobs remain accessible.
    data_dir = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    report_path = data_dir / job_id / "report.json"
    if report_path.exists():
        # For disk-loaded jobs, we can't verify ownership (no upload_code stored on disk).
        # This is a known limitation for jobs created before this feature.
        return {
            "job_id": job_id,
            "stage": JobStage.COMPLETED,
            "progress": 1.0,
            "error": None,
            "report": None,  # Will be loaded from disk by the caller
            "trace": [],
            "upload_code": "",  # Empty means no ownership check possible
        }

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Job not found",  # Do not echo the job_id back (path injection risk)
    )


# ---------------------------------------------------------------------------
# Health & Config
# ---------------------------------------------------------------------------

@api_router.get("/health")
def get_health() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "healthy"}


@api_router.get("/config", response_model=ConfigResponse)
def get_config() -> ConfigResponse:
    """Return public configuration, active execution mode, limits, and version."""
    exec_mode = get_configured_exec_mode()
    model_id = os.environ.get("NEBIUS_MODEL_ID", "nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B")
    base_url = os.environ.get("NEBIUS_BASE_URL", "https://api.tokenfactory.nebius.com/v1/")
    return ConfigResponse(
        exec_mode=exec_mode.value,
        limits=DEFAULT_LIMITS,
        model_id=model_id,
        base_url=base_url,
        version="0.2.0",
    )


# ---------------------------------------------------------------------------
# Job creation
# ---------------------------------------------------------------------------

@api_router.post("/jobs/example", response_model=CreateJobResponse, status_code=status.HTTP_201_CREATED)
def create_example_job(
    request: Request,
    max_investigations: int = 0,
    _: None = Depends(_require_upload_code),
) -> CreateJobResponse:
    """Run verification on the bundled orders_api fixture without requiring an upload."""
    # Get the upload code used for this request (for job ownership)
    upload_code = request.headers.get("X-Upload-Code") or request.query_params.get("upload_code") or ""
    repo_root = Path(__file__).resolve().parents[3]
    fixture_dir = repo_root / "examples" / "orders_api"
    req_file = fixture_dir / "requirements.md"

    if not fixture_dir.exists() or not req_file.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bundled example orders_api not found on server",
        )

    requirements_text = req_file.read_text(encoding="utf-8")
    job_id = str(uuid.uuid4())

    try:
        run_verification_pipeline(
            requirements_text=requirements_text,
            zip_bytes=None,
            job_id=job_id,
            repo_dir_override=fixture_dir,
            max_investigations=max_investigations,
            upload_code=upload_code,
        )
    except RuntimeError as exc:
        # Concurrency limit or other runtime error
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to execute example verification pipeline",
        )

    return CreateJobResponse(
        job_id=job_id,
        stage=JobStage.COMPLETED,
        message="Example orders_api verification completed successfully",
    )


@api_router.post("/jobs", response_model=CreateJobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    request: Request,
    requirements: UploadFile = File(..., description="Requirements markdown or text file"),
    repo_zip: UploadFile = File(..., description="ZIP archive containing Python project"),
    max_investigations: int = 0,
    _: None = Depends(_require_upload_code),
) -> CreateJobResponse:
    """Submit a requirements file and project ZIP archive for verification."""
    # Get the upload code used for this request (for job ownership)
    upload_code = request.headers.get("X-Upload-Code") or request.query_params.get("upload_code") or ""

    # Validate requirements upload size
    req_bytes = await requirements.read()
    if len(req_bytes) > DEFAULT_LIMITS.max_requirements_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Requirements file exceeds size limit of {DEFAULT_LIMITS.max_requirements_size_bytes} bytes",
        )

    # Validate archive upload size
    zip_bytes = await repo_zip.read()
    if len(zip_bytes) > DEFAULT_LIMITS.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Archive file exceeds size limit of {DEFAULT_LIMITS.max_upload_size_bytes} bytes",
        )

    # Validate requirements encoding
    try:
        req_text = req_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Requirements file must be valid UTF-8 text",
        )

    if not req_text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Requirements file is empty",
        )

    # Validate ZIP magic bytes (PK header)
    if len(zip_bytes) < 4 or zip_bytes[:2] != b"PK":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file does not appear to be a valid ZIP archive",
        )

    job_id = str(uuid.uuid4())

    try:
        run_verification_pipeline(
            requirements_text=req_text,
            zip_bytes=zip_bytes,
            job_id=job_id,
            max_investigations=max_investigations,
            upload_code=upload_code,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid input: {exc}",
        )
    except RuntimeError as exc:
        # Concurrency limit or other runtime error
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Pipeline execution error — check server logs for details",
        )

    job = JOBS_STORE.get(job_id)
    stage = job["stage"] if job else JobStage.COMPLETED

    return CreateJobResponse(
        job_id=job_id,
        stage=stage,
        message="Verification completed",
    )


# ---------------------------------------------------------------------------
# Job status, report, and trace
# ---------------------------------------------------------------------------

@api_router.get("/jobs/{job_id}", response_model=JobStatusResponse)
def get_job_status(job_id: str) -> JobStatusResponse:
    """Get the current stage and progress of a verification job."""
    _validate_job_id(job_id)
    job = _get_job_or_404(job_id)

    return JobStatusResponse(
        job_id=job_id,
        stage=job["stage"],
        progress=job["progress"],
        error=job.get("error"),
        has_report=job.get("report") is not None,
    )


@api_router.get("/jobs/{job_id}/report", response_model=Report)
def get_job_report(job_id: str) -> Report:
    """Retrieve the completed JSON verification report."""
    _validate_job_id(job_id)
    job = _get_job_or_404(job_id)

    report = job.get("report")
    if not report:
        # Try loading from disk (in case process restarted)
        data_dir = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
        report_path = data_dir / job_id / "report.json"
        partial_path = data_dir / job_id / "report.partial.json"
        for p in (report_path, partial_path):
            if p.exists():
                try:
                    report = Report.model_validate_json(p.read_text(encoding="utf-8"))
                    job["report"] = report
                    break
                except Exception:
                    pass

    if not report:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Report not yet available (stage: {job['stage'].value})",
        )

    return report


@api_router.get("/jobs/{job_id}/trace")
def get_job_trace(job_id: str) -> dict[str, Any]:
    """Retrieve execution trace events for a job (reads from trace.jsonl on disk)."""
    _validate_job_id(job_id)
    _get_job_or_404(job_id)  # Ensure job exists

    # Read trace from disk (Phase 7: trace is written to trace.jsonl by TraceWriter)
    data_dir = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    job_dir = data_dir / job_id
    trace_path = job_dir / "trace.jsonl"

    events: list[dict[str, Any]] = []
    if trace_path.exists():
        writer = TraceWriter(job_dir)
        events = writer.read_events()

    return {
        "job_id": job_id,
        "events": events,
    }


# ---------------------------------------------------------------------------
# Evaluation results
# ---------------------------------------------------------------------------

@api_router.get("/evaluation/latest")
def get_latest_evaluation() -> dict[str, Any]:
    """Retrieve the latest evaluation benchmark summary."""
    repo_root = Path(__file__).resolve().parents[3]
    latest_file = repo_root / "eval" / "results" / "latest.json"
    if not latest_file.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No evaluation results available yet. Run 'python -m eval.run' to generate benchmark results.",
        )
    try:
        with open(latest_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to read evaluation results",
        )


# ---------------------------------------------------------------------------
# Admin / Operational endpoints
# ---------------------------------------------------------------------------

@api_router.get("/admin/status")
def get_admin_status(
    request: Request,
    _: None = Depends(_require_admin_secret),
) -> dict[str, Any]:
    """Return operational status (active jobs, disk usage, etc.). Requires admin secret if configured."""
    from backend.app.pipeline import get_active_job_count
    data_dir = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    total_jobs = 0
    disk_usage_bytes = 0
    if data_dir.exists():
        for job_dir in data_dir.iterdir():
            if job_dir.is_dir() and not job_dir.name.startswith("."):
                total_jobs += 1
                for f in job_dir.rglob("*"):
                    if f.is_file():
                        disk_usage_bytes += f.stat().st_size
    return {
        "active_jobs": get_active_job_count(),
        "total_job_dirs": total_jobs,
        "disk_usage_bytes": disk_usage_bytes,
        "disk_usage_mb": round(disk_usage_bytes / (1024 * 1024), 2),
        "max_concurrent_jobs": _MAX_CONCURRENT_JOBS,
        "job_ttl_seconds": _JOB_TTL_SECONDS,
    }


@api_router.post("/admin/cleanup")
def trigger_cleanup(
    request: Request,
    _: None = Depends(_require_admin_secret),
) -> dict[str, Any]:
    """Manually trigger cleanup of expired job directories. Requires admin secret if configured."""
    cleaned = cleanup_expired_jobs()
    return {"cleaned": cleaned, "message": f"Cleaned up {cleaned} expired job directories"}
