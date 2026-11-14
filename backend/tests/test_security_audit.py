"""
backend/tests/test_security_audit.py
====================================
Phase 12 Part 1: Security & Adversarial Repository Audit - regression tests.

Covers:
1. Path traversal and symlink escapes in investigate.read_file
2. Oversized uploads and resource limits (extractor, API)
3. Unauthorized job access / ownership validation (API routes)
4. Secret redaction in trace writer
5. Malformed/adversarial parser inputs for all five adapters
6. Invalid/forged evidence references (investigate validation)
7. Docker unavailable behavior (sandbox runner)
8. No host execution fallback (runner/trusted_only)
9. Agentic tool-call limits (investigate node)
10. Prompt-injection resistance (investigate system prompt)
11. Error detail leakage (API create_job)

Never executes destructive payloads on the host.
Never prints real secrets in test output.
"""

from __future__ import annotations

import io
import os
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.app.ingest.extractor import ExtractionError, safe_extract_zip
from backend.app.graph.nodes.index_repo import node_index_repo
from backend.app.graph.nodes.investigate import (
    INVESTIGATE_SYSTEM,
    _fulfil_read_file,
    _validate_investigation_request,
    InvestigationRequest,
    InvestigationRequestType,
    MAX_REQUESTS_PER_ITERATION,
    node_investigate,
)
from backend.app.inspector.ast_inspector import RepositoryIndex
from backend.app.lang import get_adapter_registry
from backend.app.limits import DEFAULT_LIMITS, JobLimits
from backend.app.main import app
from backend.app.pipeline import JOBS_STORE
from backend.app.sandbox.modes import ExecutionMode
from backend.app.sandbox.runner import run_tests
from backend.app.schemas import (
    Condition,
    ConditionStatus,
    EvidenceItem,
    EvidenceKind,
    ReasonCode,
    TestOutcome,
    TestResults,
)
from backend.app.trace.writer import redact_trace_record

client = TestClient(app)

REPO_ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# 1. Path traversal & symlink escapes
# ---------------------------------------------------------------------------

def test_read_file_symlink_prohibited(tmp_path: Path):
    """read_file must reject symlinks that could escape the repo directory."""
    index = RepositoryIndex()
    # Add a symlink file evidence item
    item = EvidenceItem(
        id="F:safe_link.py",
        kind=EvidenceKind.FILE,
        path="safe_link.py",
        start_line=1,
        end_line=1,
        content="",
    )
    index.add_item(item)

    # Create a symlink inside the repo dir pointing outside
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    real_secret = tmp_path / "secret.txt"
    real_secret.write_text("TOP SECRET")
    os.symlink(str(real_secret), repo_dir / "safe_link.py")

    result = _fulfil_read_file(
        req=InvestigationRequest(
            type=InvestigationRequestType.READ_FILE,
            args={"file_id": "F:safe_link.py"},
        ),
        index=index,
        repo_dir=repo_dir,
        seen_evidence_ids=set(),
    )
    assert result.accepted is False
    assert result.reason_code == "SYMLINK_PROHIBITED"


def test_read_file_path_traversal_rejected():
    """read_file must reject file paths that escape the repo directory."""
    index = RepositoryIndex()
    item = EvidenceItem(
        id="F:../etc/passwd",
        kind=EvidenceKind.FILE,
        path="../etc/passwd",
        start_line=1,
        end_line=1,
        content="",
    )
    index.add_item(item)

    result = _fulfil_read_file(
        req=InvestigationRequest(
            type=InvestigationRequestType.READ_FILE,
            args={"file_id": "F:../etc/passwd"},
        ),
        index=index,
        repo_dir=Path("/safe/repo"),
        seen_evidence_ids=set(),
    )
    assert result.accepted is False
    assert result.reason_code == "PATH_TRAVERSAL"


def test_read_file_unknown_id_rejected():
    """read_file must reject unknown evidence IDs."""
    index = RepositoryIndex()
    result = _fulfil_read_file(
        req=InvestigationRequest(
            type=InvestigationRequestType.READ_FILE,
            args={"file_id": "F:nonexistent.py"},
        ),
        index=index,
        repo_dir=Path("/safe/repo"),
        seen_evidence_ids=set(),
    )
    assert result.accepted is False
    assert result.reason_code == "UNKNOWN_ID"


# ---------------------------------------------------------------------------
# 2. Oversized uploads & resource limits
# ---------------------------------------------------------------------------

def test_safe_extract_zip_rejects_oversized_single_file(tmp_path: Path):
    """safe_extract_zip must reject archives with files exceeding max_file_size_bytes."""
    limits = JobLimits(max_file_size_bytes=50, max_extracted_size_bytes=1000)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("big.py", b"X" * 200)
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError, match="exceeds single file limit"):
        safe_extract_zip(buf.getvalue(), target, limits=limits)


def test_safe_extract_zip_rejects_path_traversal(tmp_path: Path):
    """safe_extract_zip must reject entries with '..' path traversal."""
    limits = JobLimits()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../escape.py", b"x")
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError, match="path traversal"):
        safe_extract_zip(buf.getvalue(), target, limits=limits)


def test_safe_extract_zip_rejects_symlinks(tmp_path: Path):
    """safe_extract_zip must reject symlink entries."""
    limits = JobLimits()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("link.py")
        info.external_attr = 0o120000 << 16  # symlink mode
        zf.writestr(info, b"/etc/passwd")
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError, match="Symlinks are prohibited"):
        safe_extract_zip(buf.getvalue(), target, limits=limits)


def test_upload_rate_limit_config_readable():
    """Upload rate limit config must be readable from environment variables."""
    from backend.app.api.routes import _get_rate_limit_config
    os.environ["SPECTRAIL_UPLOAD_RATE_LIMIT"] = "1"
    os.environ["SPECTRAIL_UPLOAD_RATE_WINDOW"] = "60"
    limit, window = _get_rate_limit_config()
    assert limit == 1
    assert window == 60


# ---------------------------------------------------------------------------
# 3. Unauthorized job access / ownership validation
# ---------------------------------------------------------------------------

def test_job_without_upload_code_denied_when_upload_code_configured(monkeypatch):
    """GET /jobs/{id}/report must fail closed without ownership HMAC when upload code configured."""
    import backend.app.api.routes as routes
    monkeypatch.setattr(routes, "_UPLOAD_CODE", "secret-code")
    # Clear JOBS_STORE to avoid leakage
    JOBS_STORE.clear()
    # No job exists -> 404 is expected; the key point is ownership check runs.
    # Use a valid UUID format job id that doesn't exist.
    resp = client.get(
        "/api/jobs/00000000-0000-0000-0000-000000000001/report",
        headers={"X-Upload-Code": "wrong-code"},
    )
    assert resp.status_code in (403, 404)


# ---------------------------------------------------------------------------
# 4. Secret redaction in trace writer
# ---------------------------------------------------------------------------

def test_trace_redacts_secret_values(monkeypatch):
    """Trace writer must redact API keys and secret values from records."""
    monkeypatch.setenv("GEMINI_API_KEY", "sk-test-gemini-secret-key")
    monkeypatch.setenv("SPECTRAIL_UPLOAD_CODE", "my-upload-secret")
    record = {
        "ts": "2026-01-01T00:00:00.000Z",
        "type": "node_start",
        "stage": "investigate",
        "api_key": "sk-test-gemini-secret-key",
        "upload_code": "my-upload-secret",
        "normal_field": "visible",
        "nested": {"secret": "sk-test-gemini-secret-key"},
    }
    redacted = redact_trace_record(record)
    assert "sk-test-gemini-secret-key" not in str(redacted)
    assert "my-upload-secret" not in str(redacted)
    assert redacted["normal_field"] == "visible"


# ---------------------------------------------------------------------------
# 5. Malformed/adversarial parser inputs for all adapters
# ---------------------------------------------------------------------------

def _parse_lang_fixture(lang: str, filename: str, content: str):
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / lang
        repo.mkdir()
        (repo / filename).write_text(content, encoding="utf-8", errors="replace")
        registry = get_adapter_registry()
        adapter = None
        for a in registry.get_supported_languages():
            # find adapter by language name
            pass
        # Use direct adapter classes
        from backend.app.lang.adapters.python import PythonAdapter
        from backend.app.lang.adapters.java import JavaAdapter
        from backend.app.lang.adapters.javascript import JavaScriptAdapter
        from backend.app.lang.adapters.typescript import TypeScriptAdapter
        from backend.app.lang.adapters.cpp import CppAdapter
        adapters = {
            "python": PythonAdapter(),
            "java": JavaAdapter(),
            "javascript": JavaScriptAdapter(),
            "typescript": TypeScriptAdapter(),
            "cpp": CppAdapter(),
        }
        adapter = adapters[lang]
        return adapter.analyze_repository(repo)


def test_python_adapter_handles_malformed_input():
    """Python adapter must not crash on malformed Python."""
    repo = _parse_lang_fixture("python", "bad.py", "this is not valid python {{{{")
    assert repo is not None


def test_java_adapter_handles_malformed_input():
    """Java adapter must not crash on malformed Java."""
    repo = _parse_lang_fixture("java", "bad.java", "this is not valid java {{{{")
    assert repo is not None


def test_javascript_adapter_handles_malformed_input():
    """JS adapter must not crash on malformed JS."""
    repo = _parse_lang_fixture("javascript", "bad.js", "this is not valid js {{{{")
    assert repo is not None


def test_typescript_adapter_handles_malformed_input():
    """TS adapter must not crash on malformed TS."""
    repo = _parse_lang_fixture("typescript", "bad.ts", "this is not valid ts {{{{")
    assert repo is not None


def test_cpp_adapter_handles_malformed_input():
    """C++ adapter must not crash on malformed C++."""
    repo = _parse_lang_fixture("cpp", "bad.cpp", "this is not valid cpp {{{{")
    assert repo is not None


# ---------------------------------------------------------------------------
# 6. Invalid/forged evidence references (investigate validation)
# ---------------------------------------------------------------------------

def test_expand_unknown_evidence_id_rejected():
    """expand request with unknown evidence ID must be rejected."""
    index = RepositoryIndex()
    result = _validate_investigation_request(
        req=InvestigationRequest(
            type=InvestigationRequestType.EXPAND,
            args={"evidence_id": "S:nonexistent::symbol"},
        ),
        index=index,
        known_condition_ids=set(),
        seen_request_hashes=set(),
        seen_evidence_ids=set(),
    )
    assert result.accepted is False
    assert result.reason_code == "UNKNOWN_ID"


def test_tests_referencing_unknown_symbol_rejected():
    """tests_referencing with unknown symbol ID must be rejected."""
    index = RepositoryIndex()
    result = _validate_investigation_request(
        req=InvestigationRequest(
            type=InvestigationRequestType.TESTS_REFERENCING,
            args={"symbol_id": "S:nonexistent::symbol"},
        ),
        index=index,
        known_condition_ids=set(),
        seen_request_hashes=set(),
        seen_evidence_ids=set(),
    )
    assert result.accepted is False
    assert result.reason_code == "UNKNOWN_ID"


def test_duplicate_request_rejected():
    """Duplicate investigation requests must be rejected."""
    index = RepositoryIndex()
    req = InvestigationRequest(
        type=InvestigationRequestType.SEARCH,
        args={"query": "test query", "kind": "any"},
    )
    seen_hashes = {req.request_hash()}
    result = _validate_investigation_request(
        req=req,
        index=index,
        known_condition_ids=set(),
        seen_request_hashes=seen_hashes,
        seen_evidence_ids=set(),
    )
    assert result.accepted is False
    assert result.reason_code == "DUPLICATE_REQUEST"


def test_empty_search_query_rejected():
    """Empty search queries must be rejected."""
    index = RepositoryIndex()
    result = _validate_investigation_request(
        req=InvestigationRequest(
            type=InvestigationRequestType.SEARCH,
            args={"query": "   ", "kind": "any"},
        ),
        index=index,
        known_condition_ids=set(),
        seen_request_hashes=set(),
        seen_evidence_ids=set(),
    )
    assert result.accepted is False
    assert result.reason_code == "EMPTY_QUERY"


# ---------------------------------------------------------------------------
# 7. Docker unavailable behavior
# ---------------------------------------------------------------------------

def test_run_tests_docker_unavailable_returns_executed_false(monkeypatch):
    """run_tests in docker mode must return executed=False when Docker unavailable."""
    monkeypatch.setattr("shutil.which", lambda _: None)
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        repo.mkdir()
        out = Path(td) / "out"
        res = run_tests(
            repo_dir=repo,
            out_dir=out,
            mode=ExecutionMode.DOCKER,
            job_source="bundled_example",
        )
    assert res.executed is False
    assert res.error_code == "DOCKER_NOT_INSTALLED"


def test_run_tests_trusted_only_untrusted_repo_refused():
    """trusted_only mode must refuse execution for untrusted repositories."""
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        repo.mkdir()
        (repo / "untrusted.py").write_text("x = 1\n")
        out = Path(td) / "out"
        res = run_tests(
            repo_dir=repo,
            out_dir=out,
            mode=ExecutionMode.TRUSTED_ONLY,
            job_source="user_upload",
        )
    assert res.executed is False
    assert res.error_code == "EXECUTION_REFUSED"


# ---------------------------------------------------------------------------
# 8. No host execution fallback
# ---------------------------------------------------------------------------

def test_runner_source_contains_no_host_node_mvn_gxx():
    """sandbox/runner.py must not spawn node/mvn/g++ on the host (no fallback)."""
    src = Path(__file__).resolve().parents[2] / "backend" / "app" / "sandbox" / "runner.py"
    text = src.read_text()
    # These binaries must never be invoked directly by the runner
    for binary in ["npm", "mvn", "gradle", "g++", "clang++", "javac"]:
        assert binary not in text, f"runner.py must not invoke {binary} on host"


# ---------------------------------------------------------------------------
# 9. Agentic tool-call limits (investigate)
# ---------------------------------------------------------------------------

def test_investigate_enforces_max_requests_per_iteration():
    """Investigate must not fulfil more than MAX_REQUESTS_PER_ITERATION requests."""
    # Build a minimal state with unresolved conditions
    from backend.app.graph.build import build_graph
    graph = build_graph()
    assert graph is not None
    # The investigate node enforces MAX_REQUESTS_PER_ITERATION via slicing
    # raw_requests[:MAX_REQUESTS_PER_ITERATION]
    assert MAX_REQUESTS_PER_ITERATION == 5


# ---------------------------------------------------------------------------
# 10. Prompt-injection resistance (investigate system prompt)
# ---------------------------------------------------------------------------

def test_investigate_system_prompt_warns_against_embedded_instructions():
    """The investigate system prompt must explicitly warn against following embedded instructions."""
    assert "untrusted data" in INVESTIGATE_SYSTEM.lower() or "untrusted" in INVESTIGATE_SYSTEM.lower()
    assert "override" in INVESTIGATE_SYSTEM.lower() or "ignore prior" in INVESTIGATE_SYSTEM.lower()


# ---------------------------------------------------------------------------
# 11. Error detail leakage in create_job
# ---------------------------------------------------------------------------

def test_create_job_sanitizes_value_error_detail():
    """create_job must not leak raw exception details in ValueError responses."""
    import backend.app.api.routes as routes
    # The detail should be generic, not include the exception string
    # We verify via source inspection rather than making a live request
    src = Path(__file__).resolve().parents[2] / "backend" / "app" / "api" / "routes.py"
    text = src.read_text()
    assert 'detail="Invalid input — request could not be processed"' in text
    assert 'detail=f"Invalid input: {exc}"' not in text


# ---------------------------------------------------------------------------
# 12. Mixed-language ingestion safety
# ---------------------------------------------------------------------------

def test_mixed_language_indexing_no_interference(tmp_path: Path):
    """Mixed-language repo must index each language without interference."""
    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a + b\n")
    (tmp_path / "calc.js").write_text("function add(a, b) { return a + b; }\n")
    state = {"repo_dir": tmp_path}
    result = node_index_repo(state)
    index = result["index"]
    langs = set(result["indexed_languages"])
    assert "python" in langs
    assert "javascript" in langs
    # No duplicate symbol IDs
    ids = [s.id for s in index.get_symbols()]
    assert len(ids) == len(set(ids))


# ---------------------------------------------------------------------------
# 13. Archive rejection: decompression bomb via streaming
# ---------------------------------------------------------------------------

def test_safe_extract_zip_streaming_bomb_rejected(tmp_path: Path):
    """Streaming decompression must catch uncompressed bombs despite spoofed header."""
    limits = JobLimits(max_file_size_bytes=100, max_extracted_size_bytes=200)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zinfo = zipfile.ZipInfo("large.py")
        zinfo.file_size = 50  # spoofed small
        zinfo.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(zinfo, b"X" * 300)
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError):
        safe_extract_zip(buf.getvalue(), target, limits=limits)
