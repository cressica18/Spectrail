"""
backend/tests/test_phase2_execution_policy.py
=============================================
Regression and security invariant tests for Phase 2:
1. Uploaded code in hosted profile NEVER invokes subprocess or Docker.
2. Tree hash hashes all regular files including cache/metadata.
3. Extractor rejects __pycache__, egg-info, and .pyc files in uploads.
4. Clients cannot influence exec_mode, trusted_hashes, or repo_dir_override.
5. Child runner process environment scrubs all NEBIUS_* secrets.
6. Report execution block is truthful and properly populated.
7. Verdict semantics: with executed=False, no requirement is Verified or Failed.
"""

from __future__ import annotations

import inspect
import io
import os
import signal
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from backend.app.api.routes import create_job, create_example_job
from backend.app.ingest.extractor import canonical_tree_hash, safe_extract_zip, ExtractionError
from backend.app.sandbox.modes import ExecutionMode
from backend.app.sandbox.policy import resolve_execution, get_deployment_profile
from backend.app.sandbox.runner import run_tests
from backend.app.schemas import (
    Condition,
    ConditionStatus,
    ConditionVerification,
    JobSource,
    ReasonCode,
    Report,
    Requirement,
    RequirementStatus,
    RequirementVerification,
    TestResults,
    ValidatedLink,
)
from backend.app.status.engine import compute_condition_status, compute_requirement_status


# ---------------------------------------------------------------------------
# Invariant 1: Upload in hosted profile NEVER invokes subprocess or Docker
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("mode_str", ["docker", "trusted_only", "disabled"])
def test_upload_in_hosted_profile_never_invokes_subprocess(tmp_path: Path, mode_str: str):
    """Under hosted_demo profile, USER_UPLOAD must never reach subprocess.run or Popen."""
    out_dir = tmp_path / "out"
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir(parents=True)
    (repo_dir / "test_dummy.py").write_text("def test_x(): pass\n")

    with patch("subprocess.run") as mock_run, patch("subprocess.Popen") as mock_popen:
        with patch.dict(os.environ, {"SPECTRAIL_DEPLOYMENT_PROFILE": "hosted_demo", "SPECTRAIL_EXEC_MODE": mode_str}):
            results = run_tests(
                repo_dir=repo_dir,
                out_dir=out_dir,
                mode=ExecutionMode(mode_str),
                job_source=JobSource.USER_UPLOAD,
                profile="hosted_demo",
            )

            mock_run.assert_not_called()
            mock_popen.assert_not_called()
            assert not results.executed
            assert results.exec_mode == "disabled"
            err = (results.raw_error or "").lower()
            assert "hosted demo" in err or "disabled" in err


def test_production_env_defaults_to_hosted_demo_profile():
    """SPECTRAIL_PRODUCTION=1 must default deployment profile to hosted_demo."""
    with patch.dict(os.environ, {"SPECTRAIL_PRODUCTION": "1"}, clear=True):
        assert get_deployment_profile() == "hosted_demo"
        mode, reason = resolve_execution(JobSource.USER_UPLOAD, ExecutionMode.DOCKER)
        assert mode == ExecutionMode.DISABLED
        assert "hosted demo" in (reason or "")


# ---------------------------------------------------------------------------
# Invariant 2: canonical_tree_hash is sensitive to metadata and cache files
# ---------------------------------------------------------------------------

def test_canonical_tree_hash_sensitive_to_all_regular_files(tmp_path: Path):
    """canonical_tree_hash must hash all regular files, not ignoring .egg-info or __pycache__."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("print('hello')\n")

    hash_before = canonical_tree_hash(repo)

    # Add an egg-info metadata file
    egg_info = repo / "pkg.egg-info"
    egg_info.mkdir()
    (egg_info / "PKG-INFO").write_text("Metadata-Version: 2.1\n")
    hash_with_egg = canonical_tree_hash(repo)

    assert hash_before != hash_with_egg, "Hash must change when .egg-info is added"

    # Add a pycache file
    pycache = repo / "__pycache__"
    pycache.mkdir()
    (pycache / "app.cpython-312.pyc").write_bytes(b"\x00\x01\x02")
    hash_with_pycache = canonical_tree_hash(repo)

    assert hash_with_egg != hash_with_pycache, "Hash must change when __pycache__ is added"


# ---------------------------------------------------------------------------
# Invariant 3: safe_extract_zip rejects cache and metadata in uploads
# ---------------------------------------------------------------------------

def test_extractor_rejects_pycache_in_uploads(tmp_path: Path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("myrepo/__pycache__/module.pyc", b"bytecode")
        zf.writestr("myrepo/module.py", b"def foo(): pass\n")
    buf.seek(0)

    target = tmp_path / "target"
    with pytest.raises(ExtractionError, match="Prohibited cache or metadata entry"):
        safe_extract_zip(buf.getvalue(), target)


def test_extractor_rejects_egg_info_in_uploads(tmp_path: Path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("myrepo/package.egg-info/PKG-INFO", b"metadata")
    buf.seek(0)

    target = tmp_path / "target"
    with pytest.raises(ExtractionError, match="Prohibited cache or metadata entry"):
        safe_extract_zip(buf.getvalue(), target)


def test_extractor_rejects_compiled_pyc_in_uploads(tmp_path: Path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("myrepo/test.pyc", b"bytecode")
    buf.seek(0)

    target = tmp_path / "target"
    with pytest.raises(ExtractionError, match="Prohibited compiled bytecode file"):
        safe_extract_zip(buf.getvalue(), target)


# ---------------------------------------------------------------------------
# Invariant 4: Clients cannot influence exec_mode or trusted_hashes
# ---------------------------------------------------------------------------

def test_public_routes_do_not_expose_exec_parameters():
    """Verify create_job and create_example_job do not accept exec_mode or repo_dir_override."""
    sig_upload = inspect.signature(create_job)
    sig_example = inspect.signature(create_example_job)

    disallowed = {"exec_mode", "repo_dir_override", "trusted_hashes", "profile"}

    for param in disallowed:
        assert param not in sig_upload.parameters, f"Parameter '{param}' must not be exposed on create_job"
        assert param not in sig_example.parameters, f"Parameter '{param}' must not be exposed on create_example_job"


# ---------------------------------------------------------------------------
# Invariant 5: Child runner environment scrubs NEBIUS_* and secret variables
# ---------------------------------------------------------------------------

def test_child_runner_env_scrubs_secrets(tmp_path: Path):
    """Verify child runner clean_env excludes all NEBIUS_* environment variables."""
    out_dir = tmp_path / "out"
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir(parents=True)
    (repo_dir / "test_x.py").write_text("def test_x(): pass\n")

    repo_hash = canonical_tree_hash(repo_dir)

    captured_env: dict[str, str] = {}

    def mock_popen_impl(cmd, **kwargs):
        captured_env.update(kwargs.get("env", {}))
        mock_proc = MagicMock()
        mock_proc.communicate.return_value = (b"", b"")
        return mock_proc

    with patch.dict(os.environ, {
        "GEMINI_API_KEY": "super_secret_gemini_key",
        "GROQ_API_KEY": "super_secret_groq_key",
        "NEBIUS_API_KEY": "super_secret_key_12345",
        "NEBIUS_MODEL_ID": "secret_model",
        "NEBIUS_BASE_URL": "https://secret.url",
        "OTHER_SECRET": "xyz",
    }):
        with patch("subprocess.Popen", side_effect=mock_popen_impl):
            run_tests(
                repo_dir=repo_dir,
                out_dir=out_dir,
                mode=ExecutionMode.TRUSTED_ONLY,
                trusted_hashes={repo_hash},
                job_source=JobSource.BUNDLED_EXAMPLE,
                profile="development",
            )

    # Assert no GEMINI_, GROQ_, or NEBIUS_ variables in captured_env
    leaked = [k for k in captured_env if k.startswith(("GEMINI_", "GROQ_", "NEBIUS_"))]
    assert not leaked, f"Secrets leaked to child runner: {leaked}"
    assert "OTHER_SECRET" not in captured_env
    assert captured_env.get("PYTHONDONTWRITEBYTECODE") == "1"
    assert "PYTHONPATH" in captured_env


# ---------------------------------------------------------------------------
# Invariant 6: Verdict semantics when executed=False
# ---------------------------------------------------------------------------

def test_unexecuted_results_yield_zero_verified_and_zero_failed():
    """When test_results.executed is False, no requirement can be Verified or Failed."""
    cond = Condition(id="REQ-001.C1", description="Test condition", source_phrase=None)
    req = Requirement(id="REQ-001", title="Test Req", text="Req text", conditions=[cond], ambiguity_blocked=False)
    link = ValidatedLink(condition_id="REQ-001.C1", evidence_id="T:tests/test_x.py::test_pass", relation="asserts")

    unexecuted_results = TestResults(
        executed=False,
        exec_mode="disabled",
        raw_error="Uploaded code and tests were not executed in this hosted demo",
    )

    c_verif = compute_condition_status(
        condition=cond,
        links=[link],
        test_results=unexecuted_results,
    )
    assert c_verif.status == ConditionStatus.UNRESOLVED
    assert c_verif.reason_code == ReasonCode.UNV_EXECUTION_DISABLED

    req_verif = compute_requirement_status(req, [c_verif])
    assert req_verif.status == RequirementStatus.UNVERIFIED


# ---------------------------------------------------------------------------
# Invariant 7: Report execution block and truthful limitations
# ---------------------------------------------------------------------------

def test_bundled_example_report_execution_metadata(tmp_path: Path):
    """Bundled example execution yields truthful report execution metadata and REQ-002 Failed."""
    from backend.app.pipeline import run_verification_pipeline

    repo_root = Path(__file__).resolve().parents[2]
    orders_api_dir = repo_root / "examples" / "orders_api"
    req_text = (orders_api_dir / "requirements.md").read_text(encoding="utf-8")

    report = run_verification_pipeline(
        requirements_text=req_text,
        zip_bytes=None,
        repo_dir_override=orders_api_dir,
        exec_mode=ExecutionMode.TRUSTED_ONLY,
        data_dir=tmp_path / "data",
        job_source=JobSource.BUNDLED_EXAMPLE,
    )

    assert report.execution.mode == "trusted_only"
    assert report.execution.source == "bundled_example"
    assert report.execution.uploaded_code_executed is False
    assert any("sandboxed test execution" in lim for lim in report.limitations)

    req_map = {r.req_id: r for r in report.requirements}
    assert req_map["REQ-001"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-002"].status == RequirementStatus.FAILED
    assert req_map["REQ-003"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-004"].status == RequirementStatus.VERIFIED
    assert req_map["REQ-005"].status == RequirementStatus.UNVERIFIED
    assert req_map["REQ-006"].status == RequirementStatus.UNVERIFIED


def test_upload_in_hosted_demo_report_truthful_limitations(tmp_path: Path):
    """Uploaded code in hosted demo mode yields unexecuted notice and zero Verified/Failed."""
    from backend.app.pipeline import run_verification_pipeline

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("app.py", "def add(a, b): return a + b\n")
        zf.writestr("tests/test_app.py", "from app import add\ndef test_add(): assert add(1, 2) == 3\n")
    zip_bytes = buf.getvalue()

    req_text = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"

    with patch.dict(os.environ, {"SPECTRAIL_DEPLOYMENT_PROFILE": "hosted_demo"}):
        report = run_verification_pipeline(
            requirements_text=req_text,
            zip_bytes=zip_bytes,
            data_dir=tmp_path / "data",
            job_source=JobSource.USER_UPLOAD,
        )

    assert report.execution.uploaded_code_executed is False
    assert report.execution.mode == "disabled"
    assert "hosted demo" in (report.execution.reason or "")
    assert any("Uploaded code and tests were not executed in this hosted demo" in lim for lim in report.limitations)
    assert report.summary.verified_count == 0
    assert report.summary.failed_count == 0
    assert report.summary.unverified_count == 1

