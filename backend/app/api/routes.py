"""
backend/app/api/routes.py
=========================
FastAPI HTTP endpoints for job lifecycle, health checks, config, and reports.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from backend.app.limits import DEFAULT_LIMITS
from backend.app.pipeline import (
    JOBS_STORE,
    run_verification_pipeline,
)
from backend.app.sandbox.modes import get_configured_exec_mode
from backend.app.schemas import (
    ConfigResponse,
    CreateJobResponse,
    JobStage,
    JobStatusResponse,
    Report,
)

api_router = APIRouter(prefix="/api")


@api_router.get("/health")
def get_health() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "healthy"}


@api_router.get("/config", response_model=ConfigResponse)
def get_config() -> ConfigResponse:
    """Return public configuration, active execution mode, limits, and version."""
    exec_mode = get_configured_exec_mode()
    model_id = os.environ.get("NEBIUS_MODEL_ID", "nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B")
    return ConfigResponse(
        exec_mode=exec_mode.value,
        limits=DEFAULT_LIMITS,
        model_id=model_id,
        version="0.2.0",
    )


@api_router.post("/jobs/example", response_model=CreateJobResponse, status_code=status.HTTP_201_CREATED)
def create_example_job() -> CreateJobResponse:
    """Run verification on the bundled orders_api fixture without requiring an upload."""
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
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute example verification pipeline: {exc}",
        )

    return CreateJobResponse(
        job_id=job_id,
        stage=JobStage.COMPLETED,
        message="Example orders_api verification completed successfully",
    )


@api_router.post("/jobs", response_model=CreateJobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    requirements: UploadFile = File(..., description="Requirements markdown or text file"),
    repo_zip: UploadFile = File(..., description="ZIP archive containing Python project"),
) -> CreateJobResponse:
    """Submit a requirements file and project ZIP archive for verification."""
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

    try:
        req_text = req_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Requirements file must be valid UTF-8 text",
        )

    job_id = str(uuid.uuid4())

    try:
        run_verification_pipeline(
            requirements_text=req_text,
            zip_bytes=zip_bytes,
            job_id=job_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Pipeline execution error: {exc}",
        )

    return CreateJobResponse(
        job_id=job_id,
        stage=JobStage.COMPLETED,
        message="Verification completed",
    )


@api_router.get("/jobs/{job_id}", response_model=JobStatusResponse)
def get_job_status(job_id: str) -> JobStatusResponse:
    """Get the current stage and progress of a verification job."""
    job = JOBS_STORE.get(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job '{job_id}' not found",
        )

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
    job = JOBS_STORE.get(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job '{job_id}' not found",
        )

    report = job.get("report")
    if not report:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job '{job_id}' is currently in stage '{job['stage'].value}' and report is not yet ready",
        )

    return report


@api_router.get("/jobs/{job_id}/trace")
def get_job_trace(job_id: str) -> dict[str, Any]:
    """Retrieve execution trace events for a job."""
    job = JOBS_STORE.get(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job '{job_id}' not found",
        )

    return {
        "job_id": job_id,
        "events": job.get("trace", []),
    }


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
        import json
        with open(latest_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to read evaluation results: {exc}",
        )
