"""
backend/tests/test_upload_integration.py
=========================================
End-to-end HTTP upload integration, repository root detection,
manifest discovery, unittest support, and isolated Docker execution tests.

Covers:
1. Repository root detection (flattened, wrapped directory, macOS metadata).
2. Manifest identification (requirements.txt, pyproject.toml, etc.).
3. Unittest assertion and test discovery.
4. Genuine HTTP upload endpoint execution (/api/jobs) with real Docker container.
5. Controlled Docker-unavailable HTTP upload handling without host fallback.
6. Verification that uploaded code is never executed on the host.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import JOBS_STORE
from backend.app.ingest.extractor import detect_repository_root, safe_extract_zip
from backend.app.inspector.ast_inspector import inspect_repository
from backend.app.main import app
from backend.app.sandbox.modes import ExecutionMode, is_docker_available
from backend.app.schemas import ConditionStatus, JobSource, RequirementStatus, TestOutcome

client = TestClient(app)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_custom_repo_zip(wrap_dir: str | None = "custom_inventory-1.0") -> bytes:
    """Build a ZIP archive containing a custom Python repository with:
    - requirements.txt (manifest)
    - src/inventory.py (source code)
    - tests/test_inventory.py (passing pytest test, failing test, and unittest TestCase)
    """
    buf = io.BytesIO()
    prefix = f"{wrap_dir}/" if wrap_dir else ""

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # Dependency manifest
        zf.writestr(
            f"{prefix}requirements.txt",
            "# Inventory Service dependencies\n",
        )
        # Source code
        zf.writestr(
            f"{prefix}src/inventory.py",
            (
                "class Inventory:\n"
                "    def __init__(self):\n"
                "        self.items = {}\n"
                "\n"
                "    def create_item(self, item_id: str, stock: int):\n"
                "        if stock < 0:\n"
                "            raise ValueError('Initial stock must be non-negative')\n"
                "        self.items[item_id] = stock\n"
                "        return {'item_id': item_id, 'stock': stock}\n"
                "\n"
                "    def reduce_stock(self, item_id: str, quantity: int):\n"
                "        # Intentional defect: does not check if stock - quantity < 0\n"
                "        current = self.items.get(item_id, 0)\n"
                "        self.items[item_id] = current - quantity\n"
                "        return self.items[item_id]\n"
            ),
        )
        # Tests (mix of pytest assertions and unittest.TestCase)
        zf.writestr(
            f"{prefix}tests/test_inventory.py",
            (
                "import unittest\n"
                "import pytest\n"
                "from src.inventory import Inventory\n"
                "\n"
                "def test_create_item_success():\n"
                "    inv = Inventory()\n"
                "    res = inv.create_item('sku-001', 50)\n"
                "    assert res['stock'] == 50\n"
                "    assert res['item_id'] == 'sku-001'\n"
                "\n"
                "def test_reduce_stock_below_zero_fails():\n"
                "    inv = Inventory()\n"
                "    inv.create_item('sku-002', 5)\n"
                "    with pytest.raises(ValueError):\n"
                "        inv.reduce_stock('sku-002', 10)\n"
                "\n"
                "class TestInventoryUnittest(unittest.TestCase):\n"
                "    def test_stock_non_negative_validation(self):\n"
                "        inv = Inventory()\n"
                "        with self.assertRaises(ValueError):\n"
                "            inv.create_item('sku-003', -1)\n"
            ),
        )
    return buf.getvalue()


CUSTOM_REQ_TEXT = """# Inventory Management Specification

## REQ-001: Item Creation
- REQ-001.C1: Creating an item with positive stock returns the item with correct stock

## REQ-002: Stock Reduction Guard
- REQ-002.C1: Reducing stock below zero must raise ValueError

## REQ-003: Negative Stock Initialization
- REQ-003.C1: Initializing an item with negative stock must raise ValueError

## REQ-004: Audit Trail Logging
- REQ-004.C1: Every inventory modification must emit an audit log entry
"""


# ---------------------------------------------------------------------------
# Unit Tests: Root Detection & Manifests
# ---------------------------------------------------------------------------

def test_detect_repository_root_flattened(tmp_path: Path) -> None:
    """When archive files are at root, root directory is returned."""
    repo_dir = tmp_path / "flat_repo"
    repo_dir.mkdir()
    (repo_dir / "src").mkdir()
    (repo_dir / "src" / "app.py").write_text("print('hello')\n")
    (repo_dir / "tests").mkdir()
    (repo_dir / "tests" / "test_app.py").write_text("def test(): pass\n")

    detected = detect_repository_root(repo_dir)
    assert detected == repo_dir


def test_detect_repository_root_single_wrapper_dir(tmp_path: Path) -> None:
    """When archive contains a single top-level directory, that directory is resolved as root."""
    extract_dir = tmp_path / "extracted"
    extract_dir.mkdir()
    inner_dir = extract_dir / "project-v1.0"
    inner_dir.mkdir()
    (inner_dir / "calc.py").write_text("x = 1\n")

    detected = detect_repository_root(extract_dir)
    assert detected == inner_dir


def test_detect_repository_root_with_macos_metadata(tmp_path: Path) -> None:
    """System metadata (__MACOSX, .DS_Store) does not prevent wrapper detection."""
    extract_dir = tmp_path / "extracted_mac"
    extract_dir.mkdir()
    inner_dir = extract_dir / "my_project"
    inner_dir.mkdir()
    (inner_dir / "calc.py").write_text("x = 1\n")

    # Add macOS metadata artifacts
    (extract_dir / "__MACOSX").mkdir()
    (extract_dir / ".DS_Store").write_text("binary-junk")

    detected = detect_repository_root(extract_dir)
    assert detected == inner_dir


def test_unittest_assertions_and_manifest_discovery(tmp_path: Path) -> None:
    """AST inspector extracts unittest assertions and discovers dependency manifests."""
    zip_bytes = _build_custom_repo_zip(wrap_dir="my_service")
    repo_target = tmp_path / "unpacked"
    safe_extract_zip(zip_bytes, repo_target)
    root = detect_repository_root(repo_target)

    index = inspect_repository(root)

    # Manifest discovery
    manifests = index.get_manifests()
    assert "requirements.txt" in manifests

    # Check that unittest test and its assertions were extracted
    test_items = index.get_tests()
    unittest_item = next(
        (t for t in test_items if "test_stock_non_negative_validation" in t.id),
        None,
    )
    assert unittest_item is not None, "Unittest method was not extracted as test evidence"
    assert len(unittest_item.assertions) >= 1, "Unittest self.assertRaises was not extracted"


# ---------------------------------------------------------------------------
# Live Integration Test: Full HTTP Upload -> Docker Execution -> Report
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not is_docker_available(), reason="Docker daemon is not running on host")
def test_live_http_upload_docker_execution_end_to_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Live verification: Submit a custom repository ZIP through the actual POST /api/jobs endpoint.

    Verifies:
    1. HTTP POST /api/jobs accepts requirements + repository ZIP and returns 201 Created.
    2. Correct repository root is detected from wrapper directory.
    3. LangGraph pipeline runs and invokes Docker sandbox.
    4. Pytest inside Docker container executes both pytest and unittest tests.
    5. Passing tests (REQ-001, REQ-003) pass.
    6. Failing test (REQ-002) detects assertion failure.
    7. Uncovered requirement (REQ-004) has no test coverage and remains Unverified.
    8. Deterministic verdict engine computes final statuses:
       - REQ-001: Verified
       - REQ-002: Failed
       - REQ-003: Verified
       - REQ-004: Unverified
    9. GET /api/jobs/{job_id}, GET /api/jobs/{job_id}/report, and GET /api/jobs/{job_id}/trace
       are fully retrievable through the HTTP API.
    10. Report execution metadata confirms uploaded_code_executed=True, exec_mode="docker".
    """
    monkeypatch.setenv("SPECTRAIL_EXEC_MODE", "docker")
    monkeypatch.setenv("SPECTRAIL_DATA_DIR", str(tmp_path / "jobs"))
    monkeypatch.delenv("SPECTRAIL_UPLOAD_CODE", raising=False)
    monkeypatch.delenv("SPECTRAIL_PRODUCTION", raising=False)
    monkeypatch.setenv("SPECTRAIL_DEPLOYMENT_PROFILE", "development")

    zip_bytes = _build_custom_repo_zip(wrap_dir="inventory-v1.0")

    files = {
        "requirements": ("requirements.md", io.BytesIO(CUSTOM_REQ_TEXT.encode("utf-8")), "text/markdown"),
        "repo_zip": ("inventory_repo.zip", io.BytesIO(zip_bytes), "application/zip"),
    }

    # Step 1: Submit via actual HTTP upload endpoint
    upload_resp = client.post("/api/jobs", files=files)
    assert upload_resp.status_code == 201, f"Upload failed: {upload_resp.text}"
    job_data = upload_resp.json()
    job_id = job_data["job_id"]
    assert job_id

    # Step 2: Retrieve job status
    status_resp = client.get(f"/api/jobs/{job_id}")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["stage"] == "completed"
    assert status_data["progress"] == 1.0
    assert status_data["has_report"] is True

    # Step 3: Retrieve completed report
    report_resp = client.get(f"/api/jobs/{job_id}/report")
    assert report_resp.status_code == 200
    report = report_resp.json()

    # Step 4: Verify Docker container execution results
    assert report["exec_mode"] == "docker"
    execution = report.get("execution", {})
    assert execution.get("uploaded_code_executed") is True, "Uploaded code was not executed in Docker"
    assert execution.get("source") == JobSource.USER_UPLOAD.value

    test_results = report["test_results"]
    assert test_results["executed"] is True
    assert test_results["exec_mode"] == "docker"
    assert test_results["total"] == 3
    assert test_results["passed"] == 2
    assert test_results["failed"] == 1
    assert test_results["errors"] == 0

    # Step 5: Verify requirement verdicts from deterministic engine
    req_map = {r["req_id"]: r for r in report["requirements"]}
    assert len(req_map) == 4

    # REQ-001: Item creation -> Verified
    assert req_map["REQ-001"]["status"] == RequirementStatus.VERIFIED.value

    # REQ-002: Stock reduction guard -> Failed (assertion failure caught)
    assert req_map["REQ-002"]["status"] == RequirementStatus.FAILED.value

    # REQ-003: Negative stock initialization -> Verified (unittest TestCase assertion)
    assert req_map["REQ-003"]["status"] == RequirementStatus.VERIFIED.value

    # REQ-004: Audit logging -> Unverified (no covering test)
    assert req_map["REQ-004"]["status"] == RequirementStatus.UNVERIFIED.value
    cond_004 = req_map["REQ-004"]["conditions"][0]
    assert cond_004["status"] == ConditionStatus.UNRESOLVED.value
    assert cond_004["reason_code"] == "UNV_NO_COVERING_TEST"

    # Step 6: Verify summary counts
    summary = report["summary"]
    assert summary["total_requirements"] == 4
    assert summary["verified_count"] == 2
    assert summary["failed_count"] == 1
    assert summary["unverified_count"] == 1
    assert summary["total_tests"] == 3
    assert summary["tests_passed"] == 2
    assert summary["tests_failed"] == 1

    # Step 7: Verify execution trace events retrievable via HTTP API
    trace_resp = client.get(f"/api/jobs/{job_id}/trace")
    assert trace_resp.status_code == 200
    trace_data = trace_resp.json()
    assert trace_data["job_id"] == job_id
    events = trace_data["events"]
    assert len(events) > 0
    event_types = [e.get("type") for e in events]
    assert "job_start" in event_types
    assert "job_end" in event_types

    # Step 8: Verify hygiene: extracted repo dir was deleted after completion
    extracted_repo_dir = tmp_path / "jobs" / job_id / "repo"
    assert not extracted_repo_dir.exists(), "Extracted user repo was not cleaned up"


# ---------------------------------------------------------------------------
# Controlled Test: Docker Unavailable Structured Failure (No Host Fallback)
# ---------------------------------------------------------------------------

def test_http_upload_docker_unavailable_structured_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When Docker is configured but daemon is unreachable, the HTTP upload workflow
    honestly reports execution unavailable without falling back to host execution.
    """
    monkeypatch.setenv("SPECTRAIL_EXEC_MODE", "docker")
    monkeypatch.setenv("SPECTRAIL_DATA_DIR", str(tmp_path / "jobs_no_docker"))
    monkeypatch.delenv("SPECTRAIL_UPLOAD_CODE", raising=False)
    monkeypatch.delenv("SPECTRAIL_PRODUCTION", raising=False)
    monkeypatch.setenv("SPECTRAIL_DEPLOYMENT_PROFILE", "development")

    # Simulate unreachable Docker daemon
    monkeypatch.setattr(
        "backend.app.sandbox.runner.check_docker_availability",
        lambda *_: (False, "DAEMON_UNREACHABLE", "Cannot connect to the Docker daemon at unix:///var/run/docker.sock"),
    )

    zip_bytes = _build_custom_repo_zip(wrap_dir=None)

    files = {
        "requirements": ("requirements.md", io.BytesIO(CUSTOM_REQ_TEXT.encode("utf-8")), "text/markdown"),
        "repo_zip": ("repo.zip", io.BytesIO(zip_bytes), "application/zip"),
    }

    upload_resp = client.post("/api/jobs", files=files)
    assert upload_resp.status_code == 201
    job_id = upload_resp.json()["job_id"]

    report_resp = client.get(f"/api/jobs/{job_id}/report")
    assert report_resp.status_code == 200
    report = report_resp.json()

    # Honest failure reporting: tests were NOT executed
    test_results = report["test_results"]
    assert test_results["executed"] is False
    assert test_results["exec_mode"] == "docker"
    assert test_results["error_code"] == "DAEMON_UNREACHABLE"
    assert "Cannot connect to the Docker daemon" in test_results["raw_error"]

    # Requirements remain UNVERIFIED with UNV_EXECUTION_UNAVAILABLE
    for req in report["requirements"]:
        assert req["status"] == RequirementStatus.UNVERIFIED.value
        for cond in req["conditions"]:
            assert cond["status"] == ConditionStatus.UNRESOLVED.value
            assert cond["reason_code"] in ("UNV_EXECUTION_UNAVAILABLE", "UNV_NO_COVERING_TEST")

    # Limitations explicitly disclose Docker daemon failure
    limitations_text = " ".join(report.get("limitations", []))
    assert "Test execution unavailable" in limitations_text or "DAEMON_UNREACHABLE" in limitations_text


def test_uploaded_code_never_executes_on_host(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Ensure that under trusted_only mode, uploaded code is refused and never executed on host."""
    monkeypatch.setenv("SPECTRAIL_EXEC_MODE", "trusted_only")
    monkeypatch.setenv("SPECTRAIL_DATA_DIR", str(tmp_path / "jobs_trusted_only"))
    monkeypatch.delenv("SPECTRAIL_UPLOAD_CODE", raising=False)
    monkeypatch.delenv("SPECTRAIL_PRODUCTION", raising=False)
    monkeypatch.setenv("SPECTRAIL_DEPLOYMENT_PROFILE", "development")

    zip_bytes = _build_custom_repo_zip(wrap_dir=None)

    files = {
        "requirements": ("requirements.md", io.BytesIO(CUSTOM_REQ_TEXT.encode("utf-8")), "text/markdown"),
        "repo_zip": ("repo.zip", io.BytesIO(zip_bytes), "application/zip"),
    }

    upload_resp = client.post("/api/jobs", files=files)
    assert upload_resp.status_code == 201
    job_id = upload_resp.json()["job_id"]

    report_resp = client.get(f"/api/jobs/{job_id}/report")
    assert report_resp.status_code == 200
    report = report_resp.json()

    # Uploaded code execution refused on host
    assert report["test_results"]["executed"] is False
    assert report["test_results"]["exec_mode"] == "disabled"
    assert "refused" in (report["test_results"]["raw_error"] or "").lower()
    assert report["execution"]["uploaded_code_executed"] is False
