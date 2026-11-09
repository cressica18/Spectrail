"""
backend/tests/test_pipeline_and_api.py
======================================
Integration and API tests for the complete verification pipeline.
Validates:
- End-to-end pipeline run on examples/orders_api yields 3 Verified / 1 Failed / 2 Unverified.
- FastAPI endpoints: /health, /config, /jobs/example, /jobs upload, /jobs/{id}/report, /jobs/{id}/trace.
- HTTP error responses for non-existent jobs or invalid inputs.
- Job ownership enforcement (HMAC-based, with disk persistence).
"""

from __future__ import annotations

import io
import json
import os
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.pipeline import run_verification_pipeline, _load_job_ownership
from backend.app.sandbox.modes import ExecutionMode
from backend.app.schemas import (
    ReasonCode,
    RequirementStatus,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API_DIR = REPO_ROOT / "examples" / "orders_api"

# Import routes module to patch its module-level variables
import backend.app.api.routes as routes_module

# Create test client after potential patching
client = TestClient(app)


def _make_test_zip() -> bytes:
    """Create a simple test project ZIP."""
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("app.py", "def add(a, b): return a + b\n")
        zf.writestr("tests/test_app.py", "from app import add\ndef test_add(): assert add(1, 2) == 3\n")
    return zip_buf.getvalue()


def _make_test_files() -> dict:
    """Create test upload files."""
    req_content = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    return {
        "requirements": ("requirements.md", io.BytesIO(req_content.encode("utf-8")), "text/markdown"),
        "repo_zip": ("repo.zip", io.BytesIO(_make_test_zip()), "application/zip"),
    }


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
    assert data["base_url"] == "https://generativelanguage.googleapis.com/v1beta/openai/"


def test_api_config_reports_model_id() -> None:
    """The /api/config endpoint reports the configured model ID."""
    resp = client.get("/api/config")
    assert resp.status_code == 200
    data = resp.json()
    assert data["model_id"] == "gemini-3.5-flash"


def test_api_config_does_not_expose_api_key() -> None:
    """The /api/config endpoint never exposes the API key secrets."""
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


def test_api_list_jobs() -> None:
    # 1. Create example job
    create_resp = client.post("/api/jobs/example")
    assert create_resp.status_code == 201
    job_id = create_resp.json()["job_id"]

    # 2. List jobs
    list_resp = client.get("/api/jobs")
    assert list_resp.status_code == 200
    jobs = list_resp.json()
    assert isinstance(jobs, list)
    assert len(jobs) >= 1

    # 3. Find our created job
    matching = [j for j in jobs if j["job_id"] == job_id]
    assert len(matching) == 1
    item = matching[0]
    assert item["job_id"] == job_id
    assert item["status"] == "completed"
    assert item["summary"]["total_requirements"] == 6
    assert item["summary"]["verified_count"] == 3
    assert item["summary"]["failed_count"] == 1
    assert item["summary"]["unverified_count"] == 2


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


# ---------------------------------------------------------------------------
# Job ownership enforcement regression tests
# ---------------------------------------------------------------------------

import backend.app.api.routes as routes_module


def _make_test_zip() -> bytes:
    """Create a simple test project ZIP."""
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("app.py", "def add(a, b): return a + b\n")
        zf.writestr("tests/test_app.py", "from app import add\ndef test_add(): assert add(1, 2) == 3\n")
    return zip_buf.getvalue()


def _make_test_files() -> dict:
    """Create test upload files."""
    req_content = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    return {
        "requirements": ("requirements.md", io.BytesIO(req_content.encode("utf-8")), "text/markdown"),
        "repo_zip": ("repo.zip", io.BytesIO(_make_test_zip()), "application/zip"),
    }


class TestJobOwnership:
    """Tests for HMAC-based job ownership enforcement."""

    def test_new_job_authorized_access(self) -> None:
        """A newly created job can be accessed by its authorized client."""
        with patch.object(routes_module, '_UPLOAD_CODE', 'test-upload-code'), \
             patch.object(routes_module, '_OWNERSHIP_HMAC_SECRET', 'test-upload-code'):
            files = _make_test_files()
            resp = client.post("/api/jobs", files=files, headers={"X-Upload-Code": "test-upload-code"})
            assert resp.status_code == 201
            job_id = resp.json()["job_id"]

            # Access status with correct code
            status_resp = client.get(f"/api/jobs/{job_id}", headers={"X-Upload-Code": "test-upload-code"})
            assert status_resp.status_code == 200
            assert status_resp.json()["stage"] == "completed"

            # Access report with correct code
            report_resp = client.get(f"/api/jobs/{job_id}/report", headers={"X-Upload-Code": "test-upload-code"})
            assert report_resp.status_code == 200

            # Access trace with correct code
            trace_resp = client.get(f"/api/jobs/{job_id}/trace", headers={"X-Upload-Code": "test-upload-code"})
            assert trace_resp.status_code == 200

    def test_new_job_wrong_credential_denied(self) -> None:
        """Access with wrong credential is denied."""
        with patch.object(routes_module, '_UPLOAD_CODE', 'correct-code'), \
             patch.object(routes_module, '_OWNERSHIP_HMAC_SECRET', 'correct-code'):
            files = _make_test_files()
            resp = client.post("/api/jobs", files=files, headers={"X-Upload-Code": "correct-code"})
            assert resp.status_code == 201
            job_id = resp.json()["job_id"]

            # Access with wrong code - should be forbidden
            status_resp = client.get(f"/api/jobs/{job_id}", headers={"X-Upload-Code": "wrong-code"})
            assert status_resp.status_code == 403

            report_resp = client.get(f"/api/jobs/{job_id}/report", headers={"X-Upload-Code": "wrong-code"})
            assert report_resp.status_code == 403

            trace_resp = client.get(f"/api/jobs/{job_id}/trace", headers={"X-Upload-Code": "wrong-code"})
            assert trace_resp.status_code == 403

            # Access without any code - should be forbidden
            status_resp = client.get(f"/api/jobs/{job_id}")
            assert status_resp.status_code == 403

    def test_job_access_after_process_restart(self, tmp_path: Path) -> None:
        """Job can be accessed after loading from disk (simulating process restart)."""
        data_dir = tmp_path / "data"
        # Keep patches active for the entire test including verification calls
        with patch.object(routes_module, '_UPLOAD_CODE', 'restart-test-code'), \
             patch.object(routes_module, '_OWNERSHIP_HMAC_SECRET', 'restart-test-code'), \
             patch.dict(os.environ, {"SPECTRAIL_DATA_DIR": str(data_dir)}):
            # Create and complete a job
            req_text = (ORDERS_API_DIR / "requirements.md").read_text(encoding="utf-8")
            report = run_verification_pipeline(
                requirements_text=req_text,
                zip_bytes=None,
                repo_dir_override=ORDERS_API_DIR,
                exec_mode=ExecutionMode.TRUSTED_ONLY,
                data_dir=data_dir,
                upload_code="restart-test-code",
            )
            job_id = report.job_id

            # Verify ownership HMAC was persisted
            job_dir = data_dir / job_id
            meta_path = job_dir / "job_meta.json"
            assert meta_path.exists(), f"Expected job_meta.json at {meta_path}"
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            assert "ownership_hmac" in meta
            assert meta["ownership_hmac"]

            loaded_hmac = _load_job_ownership(job_dir)
            assert loaded_hmac == meta["ownership_hmac"]

            # Now simulate process restart by clearing in-memory store
            from backend.app.pipeline import JOBS_STORE
            JOBS_STORE.clear()

            # Access should still work with correct code
            status_resp = client.get(f"/api/jobs/{job_id}", headers={"X-Upload-Code": "restart-test-code"})
            assert status_resp.status_code == 200
            assert status_resp.json()["stage"] == "completed"

            report_resp = client.get(f"/api/jobs/{job_id}/report", headers={"X-Upload-Code": "restart-test-code"})
            assert report_resp.status_code == 200

            trace_resp = client.get(f"/api/jobs/{job_id}/trace", headers={"X-Upload-Code": "restart-test-code"})
            assert trace_resp.status_code == 200

            # Wrong code should still be denied (patches still active)
            status_resp = client.get(f"/api/jobs/{job_id}", headers={"X-Upload-Code": "wrong-code"})
            assert status_resp.status_code == 403

    def test_legacy_job_without_ownership_metadata_denied(self, tmp_path: Path) -> None:
        """Legacy job without ownership metadata is denied access (fail closed)."""
        data_dir = tmp_path / "data"
        with patch.dict(os.environ, {"SPECTRAIL_DATA_DIR": str(data_dir)}), \
             patch.object(routes_module, '_UPLOAD_CODE', 'legacy-test-code'), \
             patch.object(routes_module, '_OWNERSHIP_HMAC_SECRET', 'legacy-test-code'):
            import uuid
            job_id = str(uuid.uuid4())
            job_dir = data_dir / job_id
            job_dir.mkdir(parents=True, exist_ok=True)

            # Write a dummy report but NO job_meta.json
            dummy_report = {
                "job_id": job_id,
                "created_at": "2024-01-01T00:00:00+00:00",
                "exec_mode": "trusted_only",
                "summary": {"total_requirements": 0, "verified_count": 0, "failed_count": 0, "unverified_count": 0, "total_tests": 0, "tests_passed": 0, "tests_failed": 0},
                "requirements": [],
                "test_results": {"executed": False, "total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0, "items": [], "collection_errors": []},
                "evidence_items": [],
                "candidate_sets": {},
                "validated_links": [],
                "rejected_claims": [],
                "limitations": [],
            }
            (job_dir / "report.json").write_text(json.dumps(dummy_report), encoding="utf-8")

            # Access should be denied (403) because no ownership metadata
            status_resp = client.get(f"/api/jobs/{job_id}", headers={"X-Upload-Code": "legacy-test-code"})
            assert status_resp.status_code == 403, f"Expected 403, got {status_resp.status_code}: {status_resp.text}"
            assert "legacy" in status_resp.json()["detail"].lower()

            report_resp = client.get(f"/api/jobs/{job_id}/report", headers={"X-Upload-Code": "legacy-test-code"})
            assert report_resp.status_code == 403

            trace_resp = client.get(f"/api/jobs/{job_id}/trace", headers={"X-Upload-Code": "legacy-test-code"})
            assert trace_resp.status_code == 403

    def test_invalid_or_rotated_credential_denied(self, tmp_path: Path) -> None:
        """Access with rotated/invalid credential is denied."""
        data_dir = tmp_path / "data"
        # Create a job with original code
        with patch.object(routes_module, '_UPLOAD_CODE', 'original-code'), \
             patch.object(routes_module, '_OWNERSHIP_HMAC_SECRET', 'original-code'), \
             patch.dict(os.environ, {"SPECTRAIL_DATA_DIR": str(data_dir)}):
            req_text = (ORDERS_API_DIR / "requirements.md").read_text(encoding="utf-8")
            report = run_verification_pipeline(
                requirements_text=req_text,
                zip_bytes=None,
                repo_dir_override=ORDERS_API_DIR,
                exec_mode=ExecutionMode.TRUSTED_ONLY,
                data_dir=data_dir,
                upload_code="original-code",
            )
            job_id = report.job_id

        # Simulate process restart by clearing in-memory store
        from backend.app.pipeline import JOBS_STORE
        JOBS_STORE.clear()

        # Now simulate credential rotation by changing the upload code
        # Keep patches active for the verification
        with patch.object(routes_module, '_UPLOAD_CODE', 'rotated-code'), \
             patch.object(routes_module, '_OWNERSHIP_HMAC_SECRET', 'rotated-code'), \
             patch.dict(os.environ, {"SPECTRAIL_DATA_DIR": str(data_dir)}):
            # Original code should no longer work
            status_resp = client.get(f"/api/jobs/{job_id}", headers={"X-Upload-Code": "original-code"})
            assert status_resp.status_code == 403

            # New code should also not work (HMAC was computed with original)
            status_resp = client.get(f"/api/jobs/{job_id}", headers={"X-Upload-Code": "rotated-code"})
            assert status_resp.status_code == 403

            # Note: This is expected behavior - credential rotation invalidates access to existing jobs.
            # This is documented in the deployment guide.

    def test_consistent_authorization_across_endpoints(self) -> None:
        """Authorization is consistently applied across status, report, and trace endpoints."""
        with patch.object(routes_module, '_UPLOAD_CODE', 'consistency-test-code'), \
             patch.object(routes_module, '_OWNERSHIP_HMAC_SECRET', 'consistency-test-code'):
            files = _make_test_files()
            resp = client.post("/api/jobs", files=files, headers={"X-Upload-Code": "consistency-test-code"})
            assert resp.status_code == 201
            job_id = resp.json()["job_id"]

            endpoints = [
                f"/api/jobs/{job_id}",
                f"/api/jobs/{job_id}/report",
                f"/api/jobs/{job_id}/trace",
            ]

            # All endpoints should allow with correct code
            for endpoint in endpoints:
                resp = client.get(endpoint, headers={"X-Upload-Code": "consistency-test-code"})
                assert resp.status_code == 200, f"Endpoint {endpoint} should allow with correct code"

            # All endpoints should deny with wrong code
            for endpoint in endpoints:
                resp = client.get(endpoint, headers={"X-Upload-Code": "wrong-code"})
                assert resp.status_code == 403, f"Endpoint {endpoint} should deny with wrong code"

            # All endpoints should deny without code
            for endpoint in endpoints:
                resp = client.get(endpoint)
                assert resp.status_code == 403, f"Endpoint {endpoint} should deny without code"

    def test_malformed_job_id_rejected(self) -> None:
        """Malformed job IDs are rejected safely (no information leakage)."""
        with patch.object(routes_module, '_UPLOAD_CODE', 'malformed-test'), \
             patch.object(routes_module, '_OWNERSHIP_HMAC_SECRET', 'malformed-test'):
            # Non-UUID string
            resp = client.get("/api/jobs/not-a-uuid", headers={"X-Upload-Code": "malformed-test"})
            assert resp.status_code == 404

            # Wrong length UUID
            resp = client.get("/api/jobs/12345678-1234-1234-1234-12345678901", headers={"X-Upload-Code": "malformed-test"})
            assert resp.status_code == 404

            # UUID with wrong format
            resp = client.get("/api/jobs/zzzzzzzz-zzzz-zzzz-zzzz-zzzzzzzzzzzz", headers={"X-Upload-Code": "malformed-test"})
            assert resp.status_code == 404

    def test_nonexistent_job_returns_404(self) -> None:
        """Nonexistent but well-formed job IDs return 404, not 403."""
        with patch.object(routes_module, '_UPLOAD_CODE', 'nonexistent-test'), \
             patch.object(routes_module, '_OWNERSHIP_HMAC_SECRET', 'nonexistent-test'):
            import uuid
            fake_job_id = str(uuid.uuid4())
            resp = client.get(f"/api/jobs/{fake_job_id}", headers={"X-Upload-Code": "nonexistent-test"})
            assert resp.status_code == 404

            resp = client.get(f"/api/jobs/{fake_job_id}/report", headers={"X-Upload-Code": "nonexistent-test"})
            assert resp.status_code == 404

            resp = client.get(f"/api/jobs/{fake_job_id}/trace", headers={"X-Upload-Code": "nonexistent-test"})
            assert resp.status_code == 404