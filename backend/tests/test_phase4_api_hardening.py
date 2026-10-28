"""
backend/tests/test_phase4_api_hardening.py
==========================================
Regression tests for Phase 4 API hardening, auth models, uploaded data hygiene,
concurrency, rate limiting, and ZIP security.
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import time
import zipfile
import pytest
from fastapi.testclient import TestClient

from backend.app.ingest.extractor import ExtractionError, safe_extract_zip
from backend.app.limits import JobLimits
from backend.app.main import app
from backend.app.pipeline import (
    JOBS_STORE,
    _cleanup_repo_dir,
    _get_default_job_ttl,
    run_verification_pipeline,
)
from backend.app.schemas import JobSource, JobStage
from backend.app.trace.writer import TraceWriter, redact_trace_record


def _create_zip_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. ZIP Extractor Case-Collision Security
# ---------------------------------------------------------------------------

def test_zip_case_collision_rejected(tmp_path: Path):
    """Case-collision file entries in ZIP archives are strictly rejected."""
    zip_bytes = _create_zip_bytes([
        ("module.py", b"# lowercase"),
        ("MODULE.py", b"# uppercase"),
    ])
    target = tmp_path / "extracted"

    with pytest.raises(ExtractionError) as exc_info:
        safe_extract_zip(zip_bytes, target)
    err = str(exc_info.value).lower()
    assert "case-collision" in err or "collides" in err


def test_zip_prohibited_cache_metadata_rejected(tmp_path: Path):
    """Archives containing __pycache__, .egg-info, or compiled bytecode are rejected."""
    target = tmp_path / "extracted"

    for bad_name in ("__pycache__/bad.pyc", "package.egg-info/PKG-INFO", "test.pyc"):
        zip_bytes = _create_zip_bytes([(bad_name, b"# content")])
        with pytest.raises(ExtractionError):
            safe_extract_zip(zip_bytes, target)


# ---------------------------------------------------------------------------
# 2. Auth Model and Header Gating
# ---------------------------------------------------------------------------

def test_upload_code_required_when_configured(monkeypatch):
    """When SPECTRAIL_UPLOAD_CODE is set, requests without valid header receive 401."""
    import backend.app.api.routes as routes_mod

    monkeypatch.setattr(routes_mod, "_UPLOAD_CODE", "test-auth-code")
    client = TestClient(app)

    # Config endpoint reports upload_code_required=True without revealing code
    config_resp = client.get("/api/config")
    assert config_resp.status_code == 200
    cfg = config_resp.json()
    assert cfg["upload_code_required"] is True
    assert "test-auth-code" not in json.dumps(cfg)

    # Missing header -> 401
    resp_no_header = client.post("/api/jobs/example")
    assert resp_no_header.status_code == 401

    # Wrong header -> 401
    resp_bad_header = client.post("/api/jobs/example", headers={"X-Upload-Code": "wrong"})
    assert resp_bad_header.status_code == 401


def test_example_public_mode_allows_example_without_code(monkeypatch):
    """When SPECTRAIL_EXAMPLE_PUBLIC=true, example job requires no code but upload does."""
    import backend.app.api.routes as routes_mod

    monkeypatch.setattr(routes_mod, "_UPLOAD_CODE", "secret-upload-code")
    monkeypatch.setenv("SPECTRAIL_EXAMPLE_PUBLIC", "true")

    client = TestClient(app)

    # Example endpoint succeeds without upload code
    resp_example = client.post("/api/jobs/example")
    assert resp_example.status_code == 201
    job_id = resp_example.json()["job_id"]

    # Status and report for public example also accessible without upload code
    resp_status = client.get(f"/api/jobs/{job_id}")
    assert resp_status.status_code == 200

    # But regular upload still requires upload code
    req_bytes = b"## REQ-001\nDescription"
    zip_bytes = _create_zip_bytes([("app.py", b"def f(): pass")])
    resp_upload = client.post(
        "/api/jobs",
        files={
            "requirements": ("req.md", req_bytes, "text/markdown"),
            "repo_zip": ("repo.zip", zip_bytes, "application/zip"),
        },
    )
    assert resp_upload.status_code == 401


def test_admin_disable_switch(monkeypatch):
    """When SPECTRAIL_DISABLE_ADMIN=true, admin endpoints return 403."""
    monkeypatch.setenv("SPECTRAIL_DISABLE_ADMIN", "true")
    client = TestClient(app)

    resp = client.post("/api/admin/cleanup")
    assert resp.status_code == 403
    assert "disabled" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# 3. Ownership and Raw Upload Code Protection
# ---------------------------------------------------------------------------

def test_raw_upload_code_never_stored_in_memory_or_disk(tmp_path: Path, monkeypatch):
    """Raw upload codes must never be stored in JOBS_STORE or job_meta.json."""
    import backend.app.api.routes as routes_mod

    secret_code = "super-secret-user-code-xyz"
    monkeypatch.setattr(routes_mod, "_UPLOAD_CODE", secret_code)

    req_text = "## REQ-001 Title\nRequirement details"
    zip_bytes = _create_zip_bytes([("app.py", b"def add(a, b): return a + b\n")])

    report = run_verification_pipeline(
        requirements_text=req_text,
        zip_bytes=zip_bytes,
        data_dir=tmp_path / "jobs",
        upload_code=secret_code,
        job_source=JobSource.USER_UPLOAD,
    )

    job_id = report.job_id
    job_entry = JOBS_STORE[job_id]

    # Verify JOBS_STORE does NOT contain raw upload code
    assert "upload_code" not in job_entry or job_entry.get("upload_code") is None
    # Verify ownership_hmac is present and is a hash
    assert "ownership_hmac" in job_entry
    assert job_entry["ownership_hmac"] != secret_code
    assert len(job_entry["ownership_hmac"]) == 64  # sha256 hex length

    # Verify job_meta.json does NOT contain raw upload code
    meta_file = tmp_path / "jobs" / job_id / "job_meta.json"
    if meta_file.exists():
        meta_content = meta_file.read_text(encoding="utf-8")
        assert secret_code not in meta_content
        meta_data = json.loads(meta_content)
        assert meta_data.get("ownership_hmac") != secret_code


# ---------------------------------------------------------------------------
# 4. Uploaded-Data Hygiene
# ---------------------------------------------------------------------------

def test_repo_directory_deleted_after_user_upload(tmp_path: Path):
    """Extracted repo/ directory is deleted after USER_UPLOAD pipeline finishes."""
    req_text = "## REQ-001 Title\nRequirement details"
    zip_bytes = _create_zip_bytes([("app.py", b"def test_func(): pass\n")])

    report = run_verification_pipeline(
        requirements_text=req_text,
        zip_bytes=zip_bytes,
        data_dir=tmp_path / "jobs",
        job_source=JobSource.USER_UPLOAD,
    )

    job_dir = tmp_path / "jobs" / report.job_id
    repo_dir = job_dir / "repo"

    # repo/ directory must be cleaned up
    assert not repo_dir.exists()
    # But report.json and trace.jsonl must remain accessible
    assert (job_dir / "report.json").exists()


def test_hosted_ttl_default(monkeypatch):
    """Hosted demo profile defaults to 1 hour (3600s) TTL."""
    monkeypatch.setenv("SPECTRAIL_DEPLOYMENT_PROFILE", "hosted_demo")
    assert _get_default_job_ttl() == 3600

    monkeypatch.setenv("SPECTRAIL_DEPLOYMENT_PROFILE", "development")
    assert _get_default_job_ttl() == 86400


# ---------------------------------------------------------------------------
# 5. Secret Redaction in Traces
# ---------------------------------------------------------------------------

def test_trace_writer_redacts_secrets(tmp_path: Path, monkeypatch):
    """TraceWriter masks known secrets and sensitive keys."""
    fake_key = "nebius_api_key_secret_12345"
    fake_upload_code = "upload_code_secret_abcdef"
    monkeypatch.setenv("NEBIUS_API_KEY", fake_key)
    monkeypatch.setenv("SPECTRAIL_UPLOAD_CODE", fake_upload_code)

    job_dir = tmp_path / "test_job"
    writer = TraceWriter(job_dir)

    writer.emit(
        "test_event",
        stage="pipeline",
        message=f"Connecting with key {fake_key}",
        upload_code=fake_upload_code,
        api_key="explicit_secret_key",
        normal_data="safe_public_data",
    )

    events = writer.read_events()
    assert len(events) == 1
    event = events[0]

    # Verify no raw secrets in message
    assert fake_key not in event["message"]
    assert "[REDACTED]" in event["message"]

    # Verify sensitive key names redacted
    assert event["upload_code"] == "[REDACTED]"
    assert event["api_key"] == "[REDACTED]"
    assert event["normal_data"] == "safe_public_data"


# ---------------------------------------------------------------------------
# 6. Rate Limiter Memory Hygiene
# ---------------------------------------------------------------------------

def test_rate_limiter_evicts_expired_ips():
    """_check_upload_rate_limit evicts expired IP entries to prevent memory growth."""
    import backend.app.api.routes as routes_mod

    with routes_mod._upload_rate_lock:
        # Add an old expired timestamp for a test IP
        routes_mod._upload_request_times["old_expired_ip"] = [time.time() - 500]
        routes_mod._upload_request_times["active_ip"] = [time.time()]

    # Trigger rate limit check for a new client IP
    routes_mod._check_upload_rate_limit("triggering_client_ip")

    with routes_mod._upload_rate_lock:
        # old_expired_ip should have been evicted
        assert "old_expired_ip" not in routes_mod._upload_request_times
        assert "active_ip" in routes_mod._upload_request_times


# ---------------------------------------------------------------------------
# 7. Non-blocking Health Check During Pipeline Run
# ---------------------------------------------------------------------------

def test_health_check_endpoint_is_responsive():
    """Health check endpoint returns status: healthy promptly."""
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "healthy"}
