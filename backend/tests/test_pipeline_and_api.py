"""
backend/tests/test_pipeline_and_api.py
======================================
Integration and API tests for the complete verification pipeline.
Validates:
- End-to-end pipeline run on examples/orders_api yields 3 Verified / 1 Failed / 2 Unverified.
- FastAPI endpoints: /health, /config, /jobs/example, /jobs upload, /jobs/{id}/report, /jobs/{id}/trace.
- HTTP error responses for non-existent jobs or invalid inputs.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.pipeline import run_verification_pipeline
from backend.app.sandbox.modes import ExecutionMode
from backend.app.schemas import (
    ReasonCode,
    RequirementStatus,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API_DIR = REPO_ROOT / "examples" / "orders_api"
client = TestClient(app)


def test_pipeline_on_orders_api(tmp_path: Path) -> None:
    """End-to-end verification pipeline test on the bundled orders_api fixture.

    Ground truth per EXPECTED.md:
    - REQ-001: Verified
    - REQ-002: Failed (failing assertion in test_ship_unpaid_order_fails)
    - REQ-003: Verified
    - REQ-004: Verified
    - REQ-005: Unverified (UNV_NO_COVERING_TEST - audit log not asserted)
    - REQ-006: Unverified (UNV_NOT_TESTABLE - ambiguous non-measurable clause)
    Total summary: 3 Verified, 1 Failed, 2 Unverified.
    """
    req_text = (ORDERS_API_DIR / "requirements.md").read_text(encoding="utf-8")

    report = run_verification_pipeline(
        requirements_text=req_text,
        zip_bytes=None,
        repo_dir_override=ORDERS_API_DIR,
        exec_mode=ExecutionMode.TRUSTED_ONLY,
        data_dir=tmp_path / "data",
    )

    summary = report.summary
    assert summary.total_requirements == 6
    assert summary.verified_count == 3
    assert summary.failed_count == 1
    assert summary.unverified_count == 2
    assert summary.total_tests == 5
    assert summary.tests_passed == 4
    assert summary.tests_failed == 1

    # Check each requirement
    req_map = {r.req_id: r for r in report.requirements}

    assert req_map["REQ-001"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-002"].status == RequirementStatus.FAILED
    assert req_map["REQ-003"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-004"].status == RequirementStatus.VERIFIED

    assert req_map["REQ-005"].status == RequirementStatus.UNVERIFIED
    assert req_map["REQ-005"].reason_code == ReasonCode.UNV_NO_COVERING_TEST

    assert req_map["REQ-006"].status == RequirementStatus.UNVERIFIED
    assert req_map["REQ-006"].reason_code == ReasonCode.UNV_NOT_TESTABLE


def test_root_endpoint() -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    # If frontend/dist is built, it serves HTML; otherwise fallback JSON
    assert "SpecTrail" in resp.text


def test_api_health() -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "healthy"}


def test_api_config() -> None:
    resp = client.get("/api/config")
    assert resp.status_code == 200
    data = resp.json()
    assert "exec_mode" in data
    assert "limits" in data
    assert data["version"] == "0.2.0"


def test_api_config_reports_base_url() -> None:
    """The /api/config endpoint reports the Nebius base URL (non-secret)."""
    resp = client.get("/api/config")
    assert resp.status_code == 200
    data = resp.json()
    assert "base_url" in data
    assert data["base_url"] == "https://api.tokenfactory.nebius.com/v1/"


def test_api_config_reports_model_id() -> None:
    """The /api/config endpoint reports the configured Nebius model ID."""
    resp = client.get("/api/config")
    assert resp.status_code == 200
    data = resp.json()
    assert data["model_id"] == "nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B"


def test_api_config_does_not_expose_api_key() -> None:
    """The /api/config endpoint never exposes the NEBIUS_API_KEY secret."""
    resp = client.get("/api/config")
    assert resp.status_code == 200
    data = resp.json()
    assert "api_key" not in data
    assert "NEBIUS_API_KEY" not in str(data)


def test_api_jobs_example_and_report() -> None:
    # 1. Create example job
    create_resp = client.post("/api/jobs/example")
    assert create_resp.status_code == 201
    create_data = create_resp.json()
    job_id = create_data["job_id"]
    assert job_id

    # 2. Check job status
    status_resp = client.get(f"/api/jobs/{job_id}")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["stage"] == "completed"
    assert status_data["progress"] == 1.0
    assert status_data["has_report"] is True

    # 3. Retrieve report
    report_resp = client.get(f"/api/jobs/{job_id}/report")
    assert report_resp.status_code == 200
    report_data = report_resp.json()
    assert report_data["job_id"] == job_id
    assert report_data["summary"]["verified_count"] == 3
    assert report_data["summary"]["failed_count"] == 1
    assert report_data["summary"]["unverified_count"] == 2

    # 4. Check trace
    trace_resp = client.get(f"/api/jobs/{job_id}/trace")
    assert trace_resp.status_code == 200
    assert len(trace_resp.json()["events"]) >= 3


def test_api_jobs_upload_valid_zip() -> None:
    # Create simple in-memory project zip
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr(
            "app.py",
            "def add(a, b): return a + b\n"
        )
        zf.writestr(
            "tests/test_app.py",
            "from app import add\n"
            "def test_add(): assert add(1, 2) == 3\n"
        )

    req_content = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"

    files = {
        "requirements": ("requirements.md", io.BytesIO(req_content.encode("utf-8")), "text/markdown"),
        "repo_zip": ("repo.zip", io.BytesIO(zip_buf.getvalue()), "application/zip"),
    }

    resp = client.post("/api/jobs", files=files)
    assert resp.status_code == 201
    job_id = resp.json()["job_id"]
    assert job_id

    # Verify report is retrievable
    report_resp = client.get(f"/api/jobs/{job_id}/report")
    assert report_resp.status_code == 200
    report_json = report_resp.json()
    assert len(report_json["requirements"]) == 1


def test_api_jobs_not_found() -> None:
    resp = client.get("/api/jobs/non-existent-job-id")
    assert resp.status_code == 404

    resp_rep = client.get("/api/jobs/non-existent-job-id/report")
    assert resp_rep.status_code == 404
