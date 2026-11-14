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

import hashlib
import hmac
import json
import os
import time
import uuid
from collections import defaultdict
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import JSONResponse

from backend.app.limits import DEFAULT_LIMITS
from backend.app.pipeline import (
    JOBS_STORE,
    run_verification_pipeline,
    cleanup_expired_jobs,
    can_accept_new_job,
    _MAX_CONCURRENT_JOBS,
    _JOB_TTL_SECONDS,
    _load_job_ownership,
)
from backend.app.sandbox.modes import ExecutionMode, get_configured_exec_mode
from backend.app.sandbox.policy import get_deployment_profile
from backend.app.schemas import (
    ConfigResponse,
    CreateJobResponse,
    JobHistoryItem,
    JobSource,
    JobStage,
    JobStatusResponse,
    NodeType,
    ProvenanceType,
    RelationshipType,
    Report,
    ReportSummary,
    TraceabilityGraph,
    TraceEdge,
    TraceNode,
)
from backend.app.trace.writer import TraceWriter
from backend.app.mutation import run_mutation_testing, MutationRunnerError

api_router = APIRouter(prefix="/api")

_DATA_DIR = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))

# UUID format characters for fast validation (no full regex needed)
_UUID_LEN = 36

# Simple in-memory rate limiter for upload endpoints (process-local)
# Configurable via environment variables (read on each call for testability)
_upload_request_times: dict[str, list[float]] = defaultdict(list)
_upload_rate_lock = Lock()


def _get_rate_limit_config() -> tuple[int, int]:
    """Get rate limit config from environment (allows dynamic updates for tests)."""
    limit = int(os.environ.get("SPECTRAIL_UPLOAD_RATE_LIMIT", "10"))
    window = int(os.environ.get("SPECTRAIL_UPLOAD_RATE_WINDOW", "60"))
    return limit, window


def _check_upload_rate_limit(client_ip: str) -> None:
    """Check if client has exceeded upload rate limit.

    Uses a sliding window algorithm. If limit exceeded, raises HTTPException.
    Idle IP entries are evicted when their time window is fully expired to prevent
    unbounded memory growth (important for long-running public demo instances).
    """
    rate_limit, rate_window = _get_rate_limit_config()
    if rate_limit <= 0:
        return  # Rate limiting disabled

    now = time.time()
    cutoff = now - rate_window

    with _upload_rate_lock:
        # Evict IPs whose entire request list is outside the window (memory hygiene)
        # We do this on each check so the dict doesn't grow unboundedly.
        expired_ips = [
            ip for ip, ts_list in _upload_request_times.items()
            if ts_list and ts_list[-1] < cutoff
        ]
        for ip in expired_ips:
            del _upload_request_times[ip]

        # Trim current IP's stale entries
        times = _upload_request_times[client_ip]
        while times and times[0] < cutoff:
            times.pop(0)

        if len(times) >= rate_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Upload rate limit exceeded: max {rate_limit} requests per {rate_window}s",
            )

        times.append(now)


def _get_client_ip(request: Request) -> str:
    """Extract client IP from request.
    
    In production behind a trusted reverse proxy, X-Forwarded-For should be used.
    The proxy must be configured to strip/replace the header from untrusted clients.
    This function does NOT trust X-Forwarded-For by default to prevent spoofing.
    Configure SPECTRAIL_TRUSTED_PROXY_COUNT to enable proxy-aware IP extraction.
    """
    # Check if we should trust proxy headers (configured via env)
    trusted_proxy_count = int(os.environ.get("SPECTRAIL_TRUSTED_PROXY_COUNT", "0"))
    
    if trusted_proxy_count > 0:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            # Split and take the leftmost IP that's not from a trusted proxy
            ips = [ip.strip() for ip in forwarded.split(",")]
            # If we trust N proxies, the client IP is at index -(N+1) from the right
            # e.g., "client, proxy1, proxy2" with 2 trusted proxies -> client is ips[-3]
            if len(ips) > trusted_proxy_count:
                return ips[-(trusted_proxy_count + 1)]
            return ips[0]
    
    # Direct connection or untrusted proxy - use the actual client IP
    return request.client.host if request.client else "unknown"


# Upload access code (optional, for public demo protection)
# If empty (default), upload endpoints are open - suitable for local development only.
# In production/public demos, SET THIS to a strong random value.
def _get_env_or_secret(env_var: str, secret_name: str) -> str:
    """Get value from environment variable, falling back to Docker secret file."""
    value = os.environ.get(env_var, "").strip()
    if value:
        return value
    secret_path = Path("/run/secrets") / secret_name
    if secret_path.exists():
        try:
            return secret_path.read_text(encoding="utf-8").strip()
        except Exception:
            pass
    return ""

_UPLOAD_CODE = _get_env_or_secret("SPECTRAIL_UPLOAD_CODE", "upload_code")

# Admin secret (optional, separate from upload code for operational endpoints)
# If empty (default), admin endpoints are open - suitable for local development only.
# In production, SET THIS to a strong random value.
_ADMIN_SECRET = _get_env_or_secret("SPECTRAIL_ADMIN_SECRET", "admin_secret")

# HMAC secret for job ownership tokens (MUST be set separately from upload code in production)
# Used to sign/verify job ownership without storing raw upload codes on disk.
# If empty and upload code is set, a WARNING is logged at startup.
# Rotating this secret invalidates access to ALL existing jobs.
_OWNERSHIP_HMAC_SECRET = _get_env_or_secret("SPECTRAIL_OWNERSHIP_HMAC_SECRET", "ownership_hmac_secret")


def _compute_ownership_hmac(upload_code: str, job_id: str) -> str:
    """
    Compute HMAC (or salted hash) for job ownership verification.
    
    Uses HMAC-SHA256 with the ownership secret if set, else salted SHA-256.
    The job_id is included to bind the token to a specific job.
    Raw upload codes are never stored in memory or on disk.
    """
    if not upload_code:
        return ""
    msg = f"{job_id}:{upload_code}".encode("utf-8")
    if _OWNERSHIP_HMAC_SECRET:
        key = _OWNERSHIP_HMAC_SECRET.encode("utf-8")
        return hmac.new(key, msg, hashlib.sha256).hexdigest()
    # Salted hash fallback when secret unset (development)
    return hashlib.sha256(b"spectrail-ownership:" + msg).hexdigest()


def _verify_ownership_hmac(upload_code: str, job_id: str, expected_hmac: str) -> bool:
    """
    Verify job ownership HMAC using constant-time comparison.
    
    Returns True if the HMAC matches, False otherwise.
    """
    if not expected_hmac:
        return False
    computed = _compute_ownership_hmac(upload_code, job_id)
    return hmac.compare_digest(computed.encode("utf-8"), expected_hmac.encode("utf-8"))


def _require_upload_code(request: Request) -> None:
    """Enforce upload access code if configured. Applies to POST /jobs and optionally /jobs/example.

    Only the X-Upload-Code header is accepted. Query parameters are not supported
    to prevent secrets from appearing in access logs.
    Uses hmac.compare_digest for constant-time comparison.
    """
    if _UPLOAD_CODE:
        provided = request.headers.get("X-Upload-Code") or ""
        if not hmac.compare_digest(
            provided.encode("utf-8"),
            _UPLOAD_CODE.encode("utf-8"),
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing upload code",
            )
    else:
        # No upload code configured - open access (development only)
        import logging
        logging.getLogger(__name__).debug("Upload code not configured - allowing open access")


def _require_upload_code_for_example(request: Request) -> None:
    """Enforce upload code for example jobs unless SPECTRAIL_EXAMPLE_PUBLIC=true."""
    if os.environ.get("SPECTRAIL_EXAMPLE_PUBLIC", "").lower() in ("1", "true", "yes"):
        return
    _require_upload_code(request)


def _require_admin_secret(request: Request) -> None:
    """Enforce admin secret if configured. Applies to admin endpoints.

    Only the X-Admin-Secret header is accepted. Query parameters are not supported
    to prevent secrets from appearing in access logs.
    Uses hmac.compare_digest for constant-time comparison.
    In production (SPECTRAIL_PRODUCTION=1), missing admin secret is a hard error.
    If SPECTRAIL_DISABLE_ADMIN=true, admin endpoints are disabled entirely.
    """
    if os.environ.get("SPECTRAIL_DISABLE_ADMIN", "").lower() in ("1", "true", "yes"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin endpoints are disabled (SPECTRAIL_DISABLE_ADMIN is set)",
        )
    is_production = os.environ.get("SPECTRAIL_PRODUCTION", "").lower() in ("1", "true", "yes")
    if _ADMIN_SECRET:
        provided = request.headers.get("X-Admin-Secret") or ""
        if not hmac.compare_digest(
            provided.encode("utf-8"),
            _ADMIN_SECRET.encode("utf-8"),
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing admin secret",
            )
    elif is_production:
        # Production mode with no admin secret — disable admin endpoints entirely
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin endpoints are disabled (SPECTRAIL_ADMIN_SECRET not configured in production)",
        )
    else:
        # Development only: admin secret not configured - open access
        import logging
        logging.getLogger(__name__).debug("Admin secret not configured - allowing open access (development)")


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


def _verify_job_ownership(request: Request, job: dict[str, Any], job_id: str = "") -> None:
    """
    Verify that the request has the correct upload code for this job.
    
    If the job was created with an upload code, the same code must be provided
    to access the job.
    Uses hmac.compare_digest for constant-time comparison.
    Never stores or compares raw upload codes in memory.
    """
    actual_job_id = job.get("job_id") or job_id

    # Public example bypass: if SPECTRAIL_EXAMPLE_PUBLIC=true, bundled example jobs need no code
    if os.environ.get("SPECTRAIL_EXAMPLE_PUBLIC", "").lower() in ("1", "true", "yes"):
        job_source = job.get("job_source")
        if (
            job_source in (JobSource.BUNDLED_EXAMPLE, JobSource.BUNDLED_EXAMPLE.value, "bundled_example")
            or job.get("is_example")
        ):
            return

    # If no global upload code is configured, allow open access (development mode)
    if not _UPLOAD_CODE:
        return
    
    # Retrieve stored ownership HMAC
    stored_hmac = job.get("ownership_hmac")
    
    if not stored_hmac:
        # Check disk-loaded meta
        meta_hmac = job.get("meta", {}).get("ownership_hmac") if isinstance(job.get("meta"), dict) else None
        if meta_hmac:
            stored_hmac = meta_hmac

    if not stored_hmac:
        # No ownership information available - fail closed
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Job ownership cannot be verified",
        )

    provided = request.headers.get("X-Upload-Code") or ""
    computed_hmac = _compute_ownership_hmac(provided, actual_job_id)
    if not hmac.compare_digest(computed_hmac.encode("utf-8"), stored_hmac.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid upload code for this job",
        )


def _load_job_ownership_from_disk(job_dir: Path) -> str:
    """Load ownership HMAC string from disk using pipeline's loader."""
    return _load_job_ownership(job_dir)


def _get_job_or_404(job_id: str, request: Request | None = None) -> dict[str, Any]:
    """Retrieve job from store or disk, or raise 404."""
    job = JOBS_STORE.get(job_id)
    if job:
        job["job_id"] = job_id
        if request is not None:
            _verify_job_ownership(request, job, job_id=job_id)
        return job

    # After a process restart, JOBS_STORE is empty but reports may persist on disk.
    # Fall back to disk so previously completed jobs remain accessible.
    data_dir = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    job_dir = data_dir / job_id
    report_path = job_dir / "report.json"
    partial_path = job_dir / "report.partial.json"

    # Load persisted job state (stage, failed_stage, progress) from disk
    from backend.app.graph.reliability import load_job_state
    persisted_state = load_job_state(job_dir)

    # Determine which report to load: full report preferred, partial as fallback
    active_report_path = None
    if report_path.exists():
        active_report_path = report_path
    elif partial_path.exists():
        active_report_path = partial_path

    if not active_report_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )

    from backend.app.pipeline import _load_job_meta
    meta = _load_job_meta(job_dir)
    ownership_hmac = meta.get("ownership_hmac", "")
    job_source = meta.get("job_source")

    # If upload code is configured and this job has no ownership metadata,
    # fail closed with legacy error unless it's a public example
    if _UPLOAD_CODE and not ownership_hmac:
        if not (
            os.environ.get("SPECTRAIL_EXAMPLE_PUBLIC", "").lower() in ("1", "true", "yes")
            and job_source in (JobSource.BUNDLED_EXAMPLE.value, "bundled_example")
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Job ownership cannot be verified (legacy job)",
            )

    # Reflect actual persisted stage instead of hardcoding COMPLETED.
    # A job interrupted before report generation will have failed_stage set
    # and must not appear as successfully completed after restart.
    persisted_stage = persisted_state.get("stage")
    failed_stage = persisted_state.get("failed_stage")
    if failed_stage:
        disk_stage = JobStage.FAILED
        disk_progress = persisted_state.get("progress", 0.0)
        disk_error = f"Partial report — pipeline failed at '{failed_stage}'"
    elif persisted_stage:
        disk_stage = JobStage(persisted_stage) if isinstance(persisted_stage, str) else JobStage.COMPLETED
        disk_progress = persisted_state.get("progress", 1.0)
        disk_error = None
    else:
        # No persisted state; infer from report presence
        disk_stage = JobStage.COMPLETED
        disk_progress = 1.0
        disk_error = None

    disk_job = {
        "job_id": job_id,
        "stage": disk_stage,
        "progress": disk_progress,
        "error": disk_error,
        "report": None,  # Will be loaded from disk by the caller
        "trace": [],
        "ownership_hmac": ownership_hmac,
        "job_source": job_source,
    }
    if request is not None:
        _verify_job_ownership(request, disk_job, job_id=job_id)
    return disk_job


# ---------------------------------------------------------------------------
# Health & Config
# ---------------------------------------------------------------------------

@api_router.get("/health")
def get_health() -> dict[str, str]:
    """Liveness probe - returns 200 if process is alive."""
    return {"status": "healthy"}


@api_router.get("/ready")
def get_readiness() -> dict[str, Any]:
    """Readiness probe - returns 200 if service can handle requests, 503 otherwise."""
    from backend.app.sandbox.modes import is_docker_available, get_configured_exec_mode
    
    exec_mode = get_configured_exec_mode()
    checks = {
        "process": "ok",
        "exec_mode": exec_mode.value,
    }
    
    # Check Docker availability if in docker mode
    if exec_mode.value == "docker":
        if is_docker_available():
            checks["docker"] = "ok"
        else:
            checks["docker"] = "unavailable"
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "not_ready", "checks": checks}
            )
    
    # Check data directory writable
    data_dir = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        test_file = data_dir / ".write_test"
        test_file.write_text("ok")
        test_file.unlink()
        checks["storage"] = "ok"
    except Exception:
        checks["storage"] = "unavailable"
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "checks": checks}
        )
    
    return {"status": "ready", "checks": checks}


@api_router.get("/config", response_model=ConfigResponse)
def get_config() -> ConfigResponse:
    """Return public configuration, active execution mode, limits, and version.

    Never returns secrets or key-derived values. The upload_code_required boolean
    tells the frontend whether to show an upload code input field.
    """
    exec_mode = get_configured_exec_mode()
    profile = get_deployment_profile()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    model_id = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")
    base_url = os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    llm_configured = bool(gemini_key or groq_key)
    analysis_only = (profile == "hosted_demo" or exec_mode == ExecutionMode.DISABLED)
    example_executes_tests = (exec_mode != ExecutionMode.DISABLED)
    # Tell the UI whether a code is required — but never return the code itself.
    upload_code_required = bool(_UPLOAD_CODE)

    return ConfigResponse(
        exec_mode=exec_mode.value,
        limits=DEFAULT_LIMITS,
        model_id=model_id,
        base_url=base_url,
        version="0.2.0",
        llm_configured=llm_configured,
        analysis_only=analysis_only,
        example_executes_tests=example_executes_tests,
        deployment_profile=profile,
        upload_code_required=upload_code_required,
    )


def _cap_investigations(requested: int) -> int:
    """Cap max_investigations against the server ceiling (SPECTRAIL_MAX_INVESTIGATIONS).

    - A positive request is honoured (capped at the ceiling).
    - ``0`` / not provided means "use the server bounded default"
      (``SPECTRAIL_DEFAULT_INVESTIGATIONS``, capped at the ceiling) so that
      investigation runs automatically on upload jobs when evidence is insufficient.
    - An explicitly negative value is invalid and resolves to baseline (0).
    """
    try:
        ceiling = max(0, int(os.environ.get("SPECTRAIL_MAX_INVESTIGATIONS", "2")))
    except ValueError:
        ceiling = 2
    try:
        default_inv = max(0, int(os.environ.get("SPECTRAIL_DEFAULT_INVESTIGATIONS", "2")))
    except ValueError:
        default_inv = 2
    if requested < 0:
        val = 0
    elif requested == 0:
        val = default_inv
    else:
        val = requested
    return min(val, ceiling)


# ---------------------------------------------------------------------------
# Job creation
# ---------------------------------------------------------------------------

@api_router.post("/jobs/example", response_model=CreateJobResponse, status_code=status.HTTP_201_CREATED)
async def create_example_job(
    request: Request,
    max_investigations: int = 0,
    _: None = Depends(_require_upload_code_for_example),
) -> CreateJobResponse:
    """Run verification on the bundled orders_api fixture without requiring an upload.

    Runs the synchronous pipeline in a thread-pool executor so the async event
    loop (and /api/health) remains responsive during the job.
    """
    import asyncio
    # Rate limit per client IP
    _check_upload_rate_limit(_get_client_ip(request))

    # Get the upload code used for this request (for job ownership)
    upload_code = request.headers.get("X-Upload-Code") or ""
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
    effective_max_investigations = _cap_investigations(max_investigations)

    loop = asyncio.get_event_loop()
    try:
        await loop.run_in_executor(
            None,
            lambda: run_verification_pipeline(
                requirements_text=requirements_text,
                zip_bytes=None,
                job_id=job_id,
                repo_dir_override=fixture_dir,
                max_investigations=effective_max_investigations,
                upload_code=upload_code,
                job_source=JobSource.BUNDLED_EXAMPLE,
            ),
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    except Exception as exc:
        logger.exception("Failed to execute example verification pipeline for job %s: %s", job_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to execute example verification pipeline",
        )

    job = JOBS_STORE.get(job_id)
    stage = job["stage"] if job else JobStage.COMPLETED
    message = (
        "Example orders_api verification completed successfully"
        if stage == JobStage.COMPLETED
        else f"Example verification finished with status: {stage.value}"
    )

    return CreateJobResponse(
        job_id=job_id,
        stage=stage,
        message=message,
    )


@api_router.post("/jobs", response_model=CreateJobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    request: Request,
    requirements: UploadFile = File(..., description="Requirements markdown or text file"),
    repo_zip: UploadFile = File(..., description="ZIP archive containing Python project"),
    max_investigations: int = 0,
    _: None = Depends(_require_upload_code),
) -> CreateJobResponse:
    """Submit a requirements file and project ZIP archive for verification.

    Reads uploads eagerly (async), then runs the synchronous pipeline in a
    thread-pool executor so the event loop and /api/health stay responsive.
    """
    import asyncio
    # Rate limit per client IP
    _check_upload_rate_limit(_get_client_ip(request))

    # Get the upload code used for this request (for job ownership)
    upload_code = request.headers.get("X-Upload-Code") or ""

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

    # Validate requirements content and extract text (UTF-8 markdown/text or PDF)
    filename = (requirements.filename or "").lower()
    if req_bytes.startswith(b"%PDF") or filename.endswith(".pdf"):
        from backend.app.ingest.requirements_parser import extract_text_from_pdf, RequirementsParseError
        try:
            req_text = extract_text_from_pdf(req_bytes, max_size_bytes=DEFAULT_LIMITS.max_requirements_size_bytes)
        except RequirementsParseError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to extract text from PDF document: {exc}",
            )
    else:
        try:
            req_text = req_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Requirements file must be valid UTF-8 text or PDF document",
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
    effective_max_investigations = _cap_investigations(max_investigations)

    loop = asyncio.get_event_loop()
    try:
        await loop.run_in_executor(
            None,
            lambda: run_verification_pipeline(
                requirements_text=req_text,
                zip_bytes=zip_bytes,
                job_id=job_id,
                max_investigations=effective_max_investigations,
                upload_code=upload_code,
                job_source=JobSource.USER_UPLOAD,
            ),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid input — request could not be processed",
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    except Exception as exc:
        logger.exception("Pipeline execution error for job %s: %s", job_id, exc)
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

@api_router.get("/jobs", response_model=list[JobHistoryItem])
def list_jobs(request: Request, limit: int = 50) -> list[JobHistoryItem]:
    """List historical and active verification jobs with summaries.
    
    Respects job ownership when upload authentication is enabled.
    Returns real persisted job records sorted chronologically descending.
    """
    results: list[JobHistoryItem] = []
    seen_ids: set[str] = set()

    # 1. In-memory jobs from JOBS_STORE (most current / in-progress)
    for job_id, job in list(JOBS_STORE.items()):
        try:
            _verify_job_ownership(request, job, job_id=job_id)
        except HTTPException:
            continue

        seen_ids.add(job_id)
        report = job.get("report")
        summary = report.summary if report else None
        exec_mode = report.exec_mode if report else get_configured_exec_mode().value
        duration = None
        if report and getattr(report, "test_results", None):
            duration = getattr(report.test_results, "duration", None)

        created_at = ""
        if report and getattr(report, "created_at", None):
            created_at = report.created_at
        else:
            created_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(job.get("created_at", time.time())))

        stage_val = job.get("stage")
        status_str = stage_val.value if hasattr(stage_val, "value") else str(stage_val or "completed")

        job_src = job.get("job_source")
        job_src_str = job_src.value if hasattr(job_src, "value") else str(job_src or "user_upload")

        results.append(
            JobHistoryItem(
                job_id=job_id,
                created_at=created_at,
                job_source=job_src_str,
                exec_mode=exec_mode,
                summary=summary,
                duration=duration,
                status=status_str,
            )
        )

    # 2. Persisted jobs on disk in data/jobs
    data_dir = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    if data_dir.exists():
        from backend.app.pipeline import _load_job_meta

        job_dirs = sorted(
            [d for d in data_dir.iterdir() if d.is_dir() and len(d.name) == _UUID_LEN],
            key=lambda d: d.stat().st_mtime,
            reverse=True,
        )

        for jdir in job_dirs:
            job_id = jdir.name
            if job_id in seen_ids:
                continue

            meta = _load_job_meta(jdir)
            disk_job = {
                "job_id": job_id,
                "stage": JobStage.COMPLETED,
                "progress": 1.0,
                "ownership_hmac": meta.get("ownership_hmac", ""),
                "job_source": meta.get("job_source"),
            }
            try:
                _verify_job_ownership(request, disk_job, job_id=job_id)
            except HTTPException:
                continue

            report_file = jdir / "report.json"
            if not report_file.exists():
                continue

            try:
                report_data = json.loads(report_file.read_text(encoding="utf-8"))
                rep_summary = None
                if "summary" in report_data and isinstance(report_data["summary"], dict):
                    rep_summary = ReportSummary(**report_data["summary"])

                created_at = report_data.get("created_at") or time.strftime(
                    "%Y-%m-%dT%H:%M:%SZ", time.gmtime(jdir.stat().st_mtime)
                )
                duration = None
                test_results = report_data.get("test_results")
                if isinstance(test_results, dict):
                    duration = test_results.get("duration")

                exec_mode = report_data.get("exec_mode") or meta.get("exec_mode") or "docker"
                job_source = meta.get("job_source") or "user_upload"
                if hasattr(job_source, "value"):
                    job_source = job_source.value

                results.append(
                    JobHistoryItem(
                        job_id=job_id,
                        created_at=str(created_at),
                        job_source=str(job_source),
                        exec_mode=str(exec_mode),
                        summary=rep_summary,
                        duration=duration,
                        status="completed",
                    )
                )
                seen_ids.add(job_id)
            except Exception:
                continue

            if len(results) >= limit:
                break

    results.sort(key=lambda item: item.created_at, reverse=True)
    return results[:limit]


@api_router.get("/jobs/{job_id}", response_model=JobStatusResponse)
def get_job_status(request: Request, job_id: str) -> JobStatusResponse:
    """Get the current stage and progress of a verification job."""
    _validate_job_id(job_id)
    job = _get_job_or_404(job_id, request)

    return JobStatusResponse(
        job_id=job_id,
        stage=job["stage"],
        progress=job["progress"],
        error=job.get("error"),
        has_report=job.get("report") is not None,
    )


@api_router.post("/jobs/{job_id}/cancel")
def cancel_job_endpoint(request: Request, job_id: str) -> dict[str, Any]:
    """Request cancellation of a running verification job.

    Sets a cancellation flag that graph nodes check between stages.
    A cancelled job transitions to FAILED with error "Job was cancelled"
    and never produces a Verified/Failed verdict.
    """
    _validate_job_id(job_id)
    _get_job_or_404(job_id, request)  # Verify ownership / existence

    from backend.app.pipeline import cancel_job, is_job_cancelled

    if cancel_job(job_id):
        return {
            "job_id": job_id,
            "status": "cancellation_requested",
            "already_cancelled": is_job_cancelled(job_id),
        }

    # Job is terminal or not found — return current state
    return {
        "job_id": job_id,
        "status": "not_cancellable",
        "reason": "Job is already completed, failed, or does not exist",
    }


@api_router.get("/jobs/{job_id}/report", response_model=Report)
def get_job_report(request: Request, job_id: str) -> Report:
    """Retrieve the completed JSON verification report."""
    _validate_job_id(job_id)
    job = _get_job_or_404(job_id, request)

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
def get_job_trace(request: Request, job_id: str) -> dict[str, Any]:
    """Retrieve execution trace events for a job (reads from trace.jsonl on disk)."""
    _validate_job_id(job_id)
    _get_job_or_404(job_id, request)  # Ensure job exists and verify ownership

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


def _evidence_id_to_test_nodeid(evidence_id: str) -> str | None:
    """Convert a test evidence ID (T:tests/...::test_...) to a pytest nodeid.

    Evidence IDs carry a kind prefix (T:, S:, F:, D:). Test nodeids from
    pytest do not. Returns None if the evidence ID is not a test reference.
    """
    if evidence_id.startswith("T:"):
        return evidence_id[2:]
    return None


def _build_traceability_graph(report: Report) -> TraceabilityGraph:
    """Build a Requirement Traceability Graph from a completed Report.

    Constructs nodes and edges from actual Report data only:
    - Requirement → Condition → Evidence → Test → Assertion → TestResult → Verdict
    - Structural symbol↔test links from Phase 1 serialized data
    - Candidate evidence (retrieved but unvalidated) marked explicitly
    - Rejected claims marked explicitly

    Never fabricates relationships; assertion-to-execution mapping is
    best-effort (failing-line matching only).
    """
    nodes: dict[str, TraceNode] = {}
    edges: list[TraceEdge] = []
    edge_counter = 0

    def add_node(
        node_id: str,
        node_type: NodeType,
        label: str,
        status: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        if node_id not in nodes:
            nodes[node_id] = TraceNode(
                id=node_id,
                type=node_type,
                label=label,
                status=status,
                metadata=metadata or {},
            )
        return node_id

    def add_edge(
        source: str,
        target: str,
        relationship: RelationshipType,
        provenance: ProvenanceType,
        status: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        nonlocal edge_counter
        edge_counter += 1
        edges.append(
            TraceEdge(
                id=f"edge:{edge_counter}",
                source=source,
                target=target,
                relationship=relationship,
                provenance=provenance,
                status=status,
                metadata=metadata or {},
            )
        )

    # Index evidence items by ID for quick lookup
    evidence_by_id: dict[str, EvidenceItem] = {
        e.id: e for e in report.evidence_items
    }

    # Index test results by nodeid
    test_result_by_nodeid: dict[str, TestResultItem] = {
        t.nodeid: t for t in report.test_results.items
    }

    # Index validated links by condition_id
    links_by_cond: dict[str, list[ValidatedLink]] = {}
    for link in report.validated_links:
        links_by_cond.setdefault(link.condition_id, []).append(link)

    # Index rejected claims by condition_id
    rejected_by_cond: dict[str, list[RejectedClaim]] = {}
    for rc in report.rejected_claims:
        rejected_by_cond.setdefault(rc.condition_id, []).append(rc)

    # Build requirement, condition, verdict nodes and edges
    for req in report.requirements:
        req_node_id = f"req:{req.req_id}"
        add_node(
            req_node_id,
            NodeType.REQUIREMENT,
            f"{req.req_id}: {req.title}",
            status=req.status,
            metadata={
                "source": "report.requirements",
                "req_id": req.req_id,
                "reason_code": req.reason_code,
                "explanation": req.explanation,
                "suspected_issue": req.suspected_issue,
            },
        )

        # Verdict node for this requirement
        verdict_node_id = f"verdict:{req.req_id}"
        add_node(
            verdict_node_id,
            NodeType.VERDICT,
            f"Verdict: {req.req_id}",
            status=req.status,
            metadata={
                "source": "deterministic_verdict_engine",
                "req_id": req.req_id,
                "status": req.status,
                "reason_code": req.reason_code,
                "explanation": req.explanation,
            },
        )
        add_edge(
            req_node_id,
            verdict_node_id,
            RelationshipType.CONTRIBUTES_TO_VERDICT,
            ProvenanceType.DETERMINISTIC_VERDICT,
            status="deterministic",
        )

        for cond in req.conditions:
            cond_node_id = f"cond:{cond.condition_id}"
            add_node(
                cond_node_id,
                NodeType.CONDITION,
                cond.condition_id,
                status=cond.status,
                metadata={
                    "source": "report.requirements[].conditions",
                    "req_id": req.req_id,
                    "condition_id": cond.condition_id,
                    "reason_code": cond.reason_code,
                    "explanation": cond.explanation,
                    "candidate_evidence_ids": cond.candidate_evidence_ids,
                },
            )
            add_edge(
                req_node_id,
                cond_node_id,
                RelationshipType.CONTAINS,
                ProvenanceType.DETERMINISTIC_VERDICT,
                status="contains",
            )
            add_edge(
                cond_node_id,
                verdict_node_id,
                RelationshipType.CONTRIBUTES_TO_VERDICT,
                ProvenanceType.DETERMINISTIC_VERDICT,
                status="deterministic",
            )

            # Validated evidence links (asserts / context)
            cond_links = links_by_cond.get(cond.condition_id, [])
            linked_ids = {l.evidence_id for l in cond_links}
            for link in cond_links:
                ev_node_id = f"evidence:{link.evidence_id}"
                evidence_item = evidence_by_id.get(link.evidence_id)

                ev_label = link.evidence_id
                ev_metadata: dict[str, Any] = {
                    "source": "report.validated_links",
                    "condition_id": cond.condition_id,
                    "relation": link.relation,
                    "link_source": "validated_link",
                }
                if evidence_item is not None:
                    ev_label = evidence_item.qualname or evidence_item.path
                    ev_metadata.update(
                        {
                            "path": evidence_item.path,
                            "qualname": evidence_item.qualname,
                            "start_line": evidence_item.start_line,
                            "end_line": evidence_item.end_line,
                            "kind": evidence_item.kind.value,
                            "assertion_count": len(evidence_item.assertions),
                        }
                    )

                add_node(ev_node_id, NodeType.EVIDENCE, ev_label, metadata=ev_metadata)
                add_edge(
                    cond_node_id,
                    ev_node_id,
                    RelationshipType(link.relation)
                    if link.relation in ("asserts", "context")
                    else RelationshipType.CONTEXT,
                    ProvenanceType.VALIDATED_LINK,
                    status="validated",
                    metadata={
                        "assertion_quote": link.assertion_quote,
                        "line_range": list(link.line_range) if link.line_range else None,
                    },
                )

                # Evidence → Assertion nodes (from AST extraction)
                if evidence_item is not None and link.relation == "asserts":
                    for assertion in evidence_item.assertions:
                        assertion_node_id = f"assertion:{_evidence_id_to_test_nodeid(link.evidence_id) or link.evidence_id}:{assertion.line}"
                        add_node(
                            assertion_node_id,
                            NodeType.ASSERTION,
                            f"Assertion at L{assertion.line}",
                            metadata={
                                "source": "report.evidence_items[].assertions",
                                "evidence_id": link.evidence_id,
                                "line": assertion.line,
                                "end_line": assertion.end_line,
                                "quote": assertion.quote,
                                "source": assertion.source,
                            },
                        )
                        add_edge(
                            test_node_id if (test_node_id := f"test:{_evidence_id_to_test_nodeid(link.evidence_id) or link.evidence_id}") in nodes else f"test:{_evidence_id_to_test_nodeid(link.evidence_id) or link.evidence_id}",
                            assertion_node_id,
                            RelationshipType.CONTAINS_ASSERTION,
                            ProvenanceType.ASSERTION_EXTRACTION,
                            status="extracted",
                            metadata={"line": assertion.line},
                        )

            # Candidate evidence (retrieved but unvalidated)
            cand_ids = cond.candidate_evidence_ids
            linked_ids = {l.evidence_id for l in cond_links}
            for cand_id in cand_ids:
                if cand_id not in linked_ids:
                    cand_node_id = f"evidence:{cand_id}"
                    cand_item = evidence_by_id.get(cand_id)
                    cand_label = cand_item.qualname or cand_item.path if cand_item else cand_id
                    add_node(
                        cand_node_id,
                        NodeType.EVIDENCE,
                        cand_label,
                        metadata={
                            "source": "report.candidate_sets",
                            "condition_id": cond.condition_id,
                            "link_source": "candidate_set",
                        },
                    )
                    add_edge(
                        cond_node_id,
                        cand_node_id,
                        RelationshipType.CANDIDATE,
                        ProvenanceType.CANDIDATE_SET,
                        status="unvalidated",
                        metadata={"reason": "retrieved but not validated"},
                    )

            # Rejected claims
            for rc in rejected_by_cond.get(cond.condition_id, []):
                rej_node_id = f"evidence:{rc.evidence_id}"
                rej_item = evidence_by_id.get(rc.evidence_id)
                rej_label = rej_item.qualname or rej_item.path if rej_item else rc.evidence_id
                add_node(
                    rej_node_id,
                    NodeType.EVIDENCE,
                    rej_label,
                    metadata={
                        "source": "report.rejected_claims",
                        "condition_id": cond.condition_id,
                        "link_source": "rejected_claim",
                    },
                )
                add_edge(
                    cond_node_id,
                    rej_node_id,
                    RelationshipType.REJECTED,
                    ProvenanceType.REJECTED_CLAIM,
                    status="rejected",
                    metadata={
                        "reason_code": rc.reason_code,
                        "detail": rc.detail,
                    },
                )

    # Build test nodes and test_result edges from test_results
    if report.test_results and report.test_results.items:
        for test_item in report.test_results.items:
            test_node_id = f"test:{test_item.nodeid}"
            add_node(
                test_node_id,
                NodeType.TEST,
                test_item.nodeid.split("::")[-1] if "::" in test_item.nodeid else test_item.nodeid,
                status=test_item.outcome,
                metadata={
                    "source": "report.test_results.items",
                    "nodeid": test_item.nodeid,
                    "phase": test_item.phase,
                    "is_assertion_failure": test_item.is_assertion_failure,
                    "failing_file": test_item.failing_file,
                    "failing_line": test_item.failing_line,
                    "message_tail": test_item.message_tail,
                    "duration": test_item.duration,
                    "executed": report.test_results.executed,
                    "exec_mode": report.test_results.exec_mode,
                },
            )

            # Test → TestResult edge
            test_result_node_id = f"testresult:{test_item.nodeid}"
            add_node(
                test_result_node_id,
                NodeType.TEST_RESULT,
                f"Result: {test_item.nodeid}",
                status=test_item.outcome,
                metadata={
                    "source": "report.test_results.items",
                    "nodeid": test_item.nodeid,
                    "outcome": test_item.outcome,
                    "executed": report.test_results.executed,
                    "exec_mode": report.test_results.exec_mode,
                },
            )
            add_edge(
                test_node_id,
                test_result_node_id,
                RelationshipType.EXECUTION_RESULT,
                ProvenanceType.TEST_EXECUTION,
                status="executed" if report.test_results.executed else "not_executed",
                metadata={"executed": report.test_results.executed},
            )

            # Assertion nodes from evidence items (test evidence only)
            test_evidence_id = f"T:{test_item.nodeid}"
            test_evidence = evidence_by_id.get(test_evidence_id)
            if test_evidence is not None:
                for assertion in test_evidence.assertions:
                    assertion_node_id = f"assertion:{test_item.nodeid}:{assertion.line}"
                    add_node(
                        assertion_node_id,
                        NodeType.ASSERTION,
                        f"Assertion at L{assertion.line}",
                        metadata={
                            "source": "report.evidence_items[].assertions",
                            "test_nodeid": test_item.nodeid,
                            "evidence_id": test_evidence_id,
                            "line": assertion.line,
                            "end_line": assertion.end_line,
                            "quote": assertion.quote,
                            "source": assertion.source,
                        },
                    )
                    add_edge(
                        test_node_id,
                        assertion_node_id,
                        RelationshipType.CONTAINS_ASSERTION,
                        ProvenanceType.ASSERTION_EXTRACTION,
                        status="extracted",
                        metadata={"line": assertion.line},
                    )

                    # Best-effort assertion → test_result association
                    if (
                        test_item.is_assertion_failure
                        and test_item.failing_line is not None
                        and assertion.line <= test_item.failing_line <= assertion.end_line
                    ):
                        add_edge(
                            assertion_node_id,
                            test_result_node_id,
                            RelationshipType.EXECUTION_RESULT,
                            ProvenanceType.BEST_EFFORT,
                            status="best_effort",
                            metadata={
                                "failing_line": test_item.failing_line,
                                "assertion_line": assertion.line,
                                "assertion_end_line": assertion.end_line,
                                "match_method": "failing_line_in_assertion_range",
                            },
                        )

            # Test → Verdict edges (for each requirement this test validates)
            for req in report.requirements:
                for cond in req.conditions:
                    for link in links_by_cond.get(cond.condition_id, []):
                        if link.evidence_id == f"T:{test_item.nodeid}":
                            add_edge(
                                test_result_node_id,
                                f"verdict:{req.req_id}",
                                RelationshipType.CONTRIBUTES_TO_VERDICT,
                                ProvenanceType.TEST_EXECUTION,
                                status=test_item.outcome,
                                metadata={"req_id": req.req_id, "cond_id": cond.condition_id},
                            )

    # Build evidence → test structural edges for symbol evidence items
    # (symbol evidence → linked tests via symbol_to_test_links)
    for evidence_id, test_ids in report.symbol_to_test_links.items():
        if not evidence_id.startswith("S:"):
            continue
        ev_node_id = f"evidence:{evidence_id}"
        if ev_node_id not in nodes:
            ev_item = evidence_by_id.get(evidence_id)
            ev_label = ev_item.qualname or ev_item.path if ev_item else evidence_id
            add_node(
                ev_node_id,
                NodeType.EVIDENCE,
                ev_label,
                metadata={
                    "source": "report.symbol_to_test_links",
                    "evidence_id": evidence_id,
                },
            )
        for test_id in test_ids:
            test_node_id = f"test:{_evidence_id_to_test_nodeid(test_id) or test_id}"
            add_node(
                test_node_id,
                NodeType.TEST,
                test_id.split("::")[-1] if "::" in test_id else test_id,
                metadata={"source": "report.symbol_to_test_links", "linked_from": evidence_id},
            )
            add_edge(
                ev_node_id,
                test_node_id,
                RelationshipType.STRUCTURAL,
                ProvenanceType.STRUCTURAL_LINK,
                status="structural",
                metadata={"symbol_id": evidence_id, "test_id": test_id},
            )

    return TraceabilityGraph(
        job_id=report.job_id,
        nodes=list(nodes.values()),
        edges=edges,
        node_count=len(nodes),
        edge_count=len(edges),
        generated_at=report.created_at,
    )


@api_router.get("/jobs/{job_id}/traceability", response_model=TraceabilityGraph)
def get_job_traceability(request: Request, job_id: str) -> TraceabilityGraph:
    """Retrieve the requirement traceability graph for a completed job.

    Returns a structured graph of nodes and edges representing the complete
    chain of traceability: requirements → conditions → evidence → tests →
    assertions → test results → verdicts.

    Uses the same ownership and authorization protections as the report endpoint.
    Returns 409 if the job has no completed report yet.
    """
    _validate_job_id(job_id)
    job = _get_job_or_404(job_id, request)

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

    return _build_traceability_graph(report)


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


# ---------------------------------------------------------------------------
# Phase 7: Mutation Testing
# ---------------------------------------------------------------------------


@api_router.post("/jobs/{job_id}/mutations/run")
def run_mutations_for_job(
    request: Request,
    job_id: str,
    _: None = Depends(_require_admin_secret),
) -> dict[str, Any]:
    """Run mutation testing on a completed job's repository. Requires admin secret.
    
    Mutation testing is completely separate from requirement verdicts and never
    modifies Verified/Failed/Unverified statuses. Runs in Docker-isolated sandbox
    only — never executes on the host.
    """
    _validate_job_id(job_id)
    job = _get_job_or_404(job_id, request)
    
    # Try to get report from store or disk
    report = job.get("report")
    if not report:
        data_dir = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
        report_path = data_dir / job_id / "report.json"
        partial_path = data_dir / job_id / "report.partial.json"
        for p in (report_path, partial_path):
            if p.exists():
                try:
                    report = Report.model_validate_json(p.read_text(encoding="utf-8"))
                    break
                except Exception:
                    pass
    
    if not report:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Report not yet available (stage: {job['stage'].value})",
        )
    
    # Find the repo directory
    data_dir = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    repo_dir = data_dir / job_id / "repo"
    
    # For bundled examples, the repo might be elsewhere; try to use from report context
    # or check common locations
    if not repo_dir.exists():
        # Try to find bundled example
        repo_root = Path(__file__).resolve().parents[3]
        fixture_dir = repo_root / "examples" / "orders_api"
        if fixture_dir.exists():
            repo_dir = fixture_dir
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Repository not found for mutation testing",
            )
    
    out_dir = data_dir / job_id / "mutations"
    out_dir.mkdir(parents=True, exist_ok=True)
    
    try:
        summary = run_mutation_testing(
            repo_dir=repo_dir,
            out_dir=out_dir,
            limits=DEFAULT_LIMITS,
        )
        
        # Save mutation results to disk
        mutation_path = data_dir / job_id / "mutation_results.json"
        mutation_path.write_text(
            summary.model_dump_json(indent=2),
            encoding="utf-8",
        )
        
        # Update report if it exists in store
        if job.get("report") is not None:
            report_dict = job["report"].model_dump()
            report_dict["mutation_testing"] = summary.model_dump()
            job["report"] = Report.model_validate(report_dict)
        
        return summary.model_dump()
        
    except MutationRunnerError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Mutation testing failed: {exc}",
        )
    except Exception as exc:
        logger.exception("Mutation testing error for job %s: %s", job_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Mutation testing failed — check server logs for details",
        )


@api_router.get("/jobs/{job_id}/mutations")
def get_mutation_results(request: Request, job_id: str) -> dict[str, Any]:
    """Retrieve mutation testing results for a job."""
    _validate_job_id(job_id)
    _get_job_or_404(job_id, request)
    
    data_dir = Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    mutation_path = data_dir / job_id / "mutation_results.json"
    
    if mutation_path.exists():
        try:
            return json.loads(mutation_path.read_text(encoding="utf-8"))
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to read mutation results",
            )
    
    # Try from report
    job = JOBS_STORE.get(job_id)
    if job and job.get("report") and job["report"].mutation_testing:
        return job["report"].mutation_testing
    
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Mutation testing results not found",
    )
