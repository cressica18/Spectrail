"""
backend/tests/test_phase3_ai_usage.py
=====================================
Tests for Phase 3: Honest AI usage reporting (F13, F14, F15):
1. Mock LLM success: ai_usage live_calls > 0, extraction_source == "llm_live", fallback_used == False.
2. Mock LLM cache hit: ai_usage cache_hits > 0, extraction_source == "llm_cache".
3. Mock LLM auth failure: fallback_used == True, extraction_source == "parser_fallback", sanitized reasons.
4. Mock LLM budget exhaustion: observable in ai_usage and limitations.
5. Mock malformed JSON response: falls back to parser, recorded in ai_usage.
6. /api/config returns honest booleans and never exposes secrets.
7. Server-side SPECTRAIL_MAX_INVESTIGATIONS ceiling is enforced.
8. scripts/smoke_live.py requires --confirm-live flag and refuses to run without it.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import _cap_investigations
from backend.app.llm.budget import Budget, BudgetExhausted
from backend.app.llm.client import (
    LLMAuthError,
    LLMBudgetError,
    LLMError,
    LLMResponseError,
)
from backend.app.main import app
from backend.app.pipeline import run_verification_pipeline
from backend.app.sandbox.modes import ExecutionMode
from backend.app.schemas import JobSource, RequirementStatus

client = TestClient(app)


def _make_dummy_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("app.py", "def add(a, b): return a + b\n")
        zf.writestr("tests/test_app.py", "from app import add\ndef test_add(): assert add(1, 2) == 3\n")
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. Mock LLM Success
# ---------------------------------------------------------------------------

def test_mock_llm_success_populates_ai_usage(tmp_path: Path):
    """When LLM extraction succeeds, ai_usage records live_calls and extraction_source='llm_live'."""
    req_text = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    zip_bytes = _make_dummy_zip()

    mock_llm_response = {
        "requirements": [
            {
                "id": "REQ-001",
                "title": "Addition",
                "text": "add(1, 2) returns 3",
                "conditions": [
                    {
                        "description": "add(1, 2) returns 3",
                        "source_phrase": "add(1, 2) returns 3",
                        "non_verifiable": False,
                    }
                ],
            }
        ]
    }

    with patch.dict(os.environ, {
        "GEMINI_API_KEY": "dummy_test_key",
        "GEMINI_MODEL": "gemini-3.5-flash",
    }):
        with patch("backend.app.graph.nodes.extract.complete_json", return_value=mock_llm_response) as mock_complete:
            # Side effect to simulate budget consumption
            def side_effect(*args, **kwargs):
                budget = kwargs.get("budget")
                if budget:
                    budget.record_call(tokens_in=250, tokens_out=80, cache_hit=False)
                trace_events = kwargs.get("trace_events")
                if trace_events is not None:
                    trace_events.append({
                        "type": "llm_call",
                        "stage": "extract_requirements",
                        "cache_hit": False,
                        "tokens_in": 250,
                        "tokens_out": 80,
                    })
                return mock_llm_response

            mock_complete.side_effect = side_effect

            report = run_verification_pipeline(
                requirements_text=req_text,
                zip_bytes=zip_bytes,
                data_dir=tmp_path / "data",
                job_source=JobSource.USER_UPLOAD,
            )

    ai = report.ai_usage
    assert ai.llm_configured is True
    assert ai.live_calls >= 1
    assert ai.tokens_in >= 250
    assert ai.tokens_out >= 80
    assert ai.extraction_source == "llm_live"
    assert ai.fallback_used is False
    assert ai.fallback_reasons == []

    # Limitations must truthfully record Gemini usage and NOT claim fallback
    assert any("Google Gemini" in lim for lim in report.limitations)
    assert not any("fell back to regex/heuristic" in lim for lim in report.limitations)


# ---------------------------------------------------------------------------
# 2. Mock LLM Cache Hit
# ---------------------------------------------------------------------------

def test_mock_llm_cache_hit_populates_ai_usage(tmp_path: Path):
    """When LLM extraction is cached, ai_usage records cache_hits and extraction_source='llm_cache'."""
    req_text = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    zip_bytes = _make_dummy_zip()

    mock_llm_response = {
        "requirements": [
            {
                "id": "REQ-001",
                "title": "Addition",
                "text": "add(1, 2) returns 3",
                "conditions": [
                    {
                        "description": "add(1, 2) returns 3",
                        "source_phrase": "add(1, 2) returns 3",
                        "non_verifiable": False,
                    }
                ],
            }
        ]
    }

    with patch.dict(os.environ, {
        "NEBIUS_API_KEY": "dummy_test_key",
        "NEBIUS_MODEL_ID": "nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B",
    }):
        with patch("backend.app.graph.nodes.extract.complete_json") as mock_complete:
            def side_effect(*args, **kwargs):
                budget = kwargs.get("budget")
                if budget:
                    budget.record_call(cache_hit=True)
                trace_events = kwargs.get("trace_events")
                if trace_events is not None:
                    trace_events.append({
                        "type": "llm_call",
                        "stage": "extract_requirements",
                        "cache_hit": True,
                    })
                return mock_llm_response

            mock_complete.side_effect = side_effect

            report = run_verification_pipeline(
                requirements_text=req_text,
                zip_bytes=zip_bytes,
                data_dir=tmp_path / "data",
                job_source=JobSource.USER_UPLOAD,
            )

    ai = report.ai_usage
    assert ai.cache_hits >= 1
    assert ai.live_calls == 0
    assert ai.extraction_source == "llm_cache"
    assert ai.fallback_used is False
    assert any("Requirements extracted via cache" in lim for lim in report.limitations)


# ---------------------------------------------------------------------------
# 3. Mock LLM Auth Failure
# ---------------------------------------------------------------------------

def test_mock_llm_auth_failure_falls_back_and_sanitizes(tmp_path: Path):
    """Auth failure causes fallback to parser, visible in ai_usage, with no leaked key."""
    req_text = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    zip_bytes = _make_dummy_zip()

    with patch.dict(os.environ, {
        "GEMINI_API_KEY": "super_secret_auth_token_xyz987",
        "GEMINI_MODEL": "gemini-3.5-flash",
    }):
        with patch(
            "backend.app.graph.nodes.extract.complete_json",
            side_effect=LLMAuthError("AuthenticationError 401: Invalid bearer token super_secret_auth_token_xyz987"),
        ):
            report = run_verification_pipeline(
                requirements_text=req_text,
                zip_bytes=zip_bytes,
                data_dir=tmp_path / "data",
                job_source=JobSource.USER_UPLOAD,
            )

    ai = report.ai_usage
    assert ai.fallback_used is True
    assert ai.extraction_source == "parser_fallback"
    assert len(ai.fallback_reasons) > 0

    # Assert secret was redacted
    for reason in ai.fallback_reasons:
        assert "super_secret_auth_token_xyz987" not in reason
    for lim in report.limitations:
        assert "super_secret_auth_token_xyz987" not in lim

    assert any("fell back to regex/heuristic parser" in lim for lim in report.limitations)


# ---------------------------------------------------------------------------
# 4. Mock LLM Budget Exhaustion
# ---------------------------------------------------------------------------

def test_mock_llm_budget_exhaustion_observability(tmp_path: Path):
    """Budget exhaustion triggers UNV_BUDGET_EXHAUSTED and honest ai_usage fallback."""
    req_text = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    zip_bytes = _make_dummy_zip()

    with patch.dict(os.environ, {
        "GEMINI_API_KEY": "dummy_test_key",
        "GEMINI_MODEL": "gemini-3.5-flash",
    }):
        with patch(
            "backend.app.graph.nodes.extract.complete_json",
            side_effect=LLMBudgetError("Budget exhausted: max_calls=30 reached (stage=extract_requirements)"),
        ):
            report = run_verification_pipeline(
                requirements_text=req_text,
                zip_bytes=zip_bytes,
                data_dir=tmp_path / "data",
                job_source=JobSource.USER_UPLOAD,
            )

    ai = report.ai_usage
    assert ai.fallback_used is True
    assert ai.extraction_source == "parser_fallback"
    assert any("Budget exhausted" in r or "UNV_BUDGET_EXHAUSTED" in r for r in ai.fallback_reasons)
    assert any("fell back to regex/heuristic parser" in lim for lim in report.limitations)


# ---------------------------------------------------------------------------
# 5. Mock Malformed JSON Response
# ---------------------------------------------------------------------------

def test_mock_malformed_json_triggers_fallback(tmp_path: Path):
    """Malformed JSON response causes clean fallback to parser without pipeline crash."""
    req_text = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    zip_bytes = _make_dummy_zip()

    with patch.dict(os.environ, {
        "GEMINI_API_KEY": "dummy_test_key",
        "GEMINI_MODEL": "gemini-3.5-flash",
    }):
        with patch(
            "backend.app.graph.nodes.extract.complete_json",
            side_effect=LLMResponseError("Could not repair JSON from response"),
        ):
            report = run_verification_pipeline(
                requirements_text=req_text,
                zip_bytes=zip_bytes,
                data_dir=tmp_path / "data",
                job_source=JobSource.USER_UPLOAD,
            )

    ai = report.ai_usage
    assert ai.fallback_used is True
    assert ai.extraction_source == "parser_fallback"
    assert any("fell back to regex/heuristic parser" in lim for lim in report.limitations)


def test_mock_llm_404_not_found_triggers_parser_fallback(tmp_path: Path):
    """When Gemini returns 404 NotFoundError (e.g. deprecated/unavailable model),
    extraction cleanly falls back to parser_fallback with honest telemetry."""
    req_text = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    zip_bytes = _make_dummy_zip()

    with patch.dict(os.environ, {
        "GEMINI_API_KEY": "dummy_test_key",
        "GEMINI_MODEL": "gemini-3.5-flash",
    }):
        with patch(
            "backend.app.graph.nodes.extract.complete_json",
            side_effect=LLMError("HTTP 404: NotFoundError (HTTP 404) — model not found on Gemini; verify GEMINI_MODEL"),
        ):
            report = run_verification_pipeline(
                requirements_text=req_text,
                zip_bytes=zip_bytes,
                data_dir=tmp_path / "data",
                job_source=JobSource.USER_UPLOAD,
            )

    ai = report.ai_usage
    assert ai.fallback_used is True
    assert ai.extraction_source == "parser_fallback"
    assert ai.live_calls == 0
    assert any("NotFoundError (HTTP 404)" in r and "verify GEMINI_MODEL" in r for r in ai.fallback_reasons)
    assert len(report.requirements) > 0
    assert report.requirements[0].req_id == "REQ-001"


# ---------------------------------------------------------------------------
# 6. /api/config honest fields and no secret exposure
# ---------------------------------------------------------------------------

def test_api_config_honest_booleans():
    """GET /api/config returns honest booleans and never exposes keys."""
    with patch.dict(os.environ, {
        "GEMINI_API_KEY": "my_super_secret_gemini_key",
        "GEMINI_MODEL": "gemini-3.5-flash",
        "SPECTRAIL_DEPLOYMENT_PROFILE": "hosted_demo",
    }):
        resp = client.get("/api/config")
        assert resp.status_code == 200
        data = resp.json()

        assert data["llm_configured"] is True
        assert data["analysis_only"] is True
        assert data["deployment_profile"] == "hosted_demo"
        assert data["example_executes_tests"] is True

        # Assert no key leaked in response body
        raw_text = resp.text
        assert "my_super_secret_gemini_key" not in raw_text


# ---------------------------------------------------------------------------
# 7. Server-side max_investigations ceiling
# ---------------------------------------------------------------------------

def test_max_investigations_ceiling_clamped():
    """Server clamps max_investigations against SPECTRAIL_MAX_INVESTIGATIONS ceiling."""
    with patch.dict(os.environ, {"SPECTRAIL_MAX_INVESTIGATIONS": "2"}):
        assert _cap_investigations(10) == 2
        assert _cap_investigations(2) == 2
        assert _cap_investigations(1) == 1
        assert _cap_investigations(-5) == 0

    with patch.dict(os.environ, {"SPECTRAIL_MAX_INVESTIGATIONS": "1"}):
        assert _cap_investigations(5) == 1


# ---------------------------------------------------------------------------
# 8. scripts/smoke_live.py requires --confirm-live flag
# ---------------------------------------------------------------------------

def test_smoke_live_requires_confirm_live_flag():
    """scripts/smoke_live.py must exit non-zero if --confirm-live is omitted."""
    repo_root = Path(__file__).resolve().parents[2]
    script_path = repo_root / "scripts" / "smoke_live.py"
    assert script_path.exists(), "scripts/smoke_live.py missing"

    proc = subprocess.run(
        [sys.executable, str(script_path)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    combined = proc.stdout + proc.stderr
    assert "--confirm-live" in combined
    assert "REFUSED" in combined


# ---------------------------------------------------------------------------
# 9. Telemetry accuracy: provider/model reflect actual usage, not env presence
# ---------------------------------------------------------------------------

def _trace_event(provider: str, model: str, cache_hit: bool = False, tokens_in: int = 100, tokens_out: int = 40) -> dict:
    return {
        "type": "llm_call",
        "stage": "extract_requirements",
        "cache_hit": cache_hit,
        "provider": provider,
        "model": model,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
    }


def test_ai_usage_provider_reflects_actual_usage_single(tmp_path: Path):
    """When both keys are configured but only Gemini was called, provider is 'Google Gemini'."""
    req_text = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    zip_bytes = _make_dummy_zip()
    mock_response = {
        "requirements": [{
            "id": "REQ-001", "title": "Addition", "text": "add(1, 2) returns 3",
            "conditions": [{"description": "add(1, 2) returns 3", "source_phrase": "add(1, 2) returns 3", "non_verifiable": False}],
        }]
    }

    with patch.dict(os.environ, {
        "GEMINI_API_KEY": "gemini-key",
        "GEMINI_MODEL": "gemini-3.5-flash",
        "GROQ_API_KEY": "groq-key",
        "GROQ_MODEL": "openai/gpt-oss-120b",
    }):
        with patch("backend.app.graph.nodes.extract.complete_json", return_value=mock_response) as mock_complete:
            def side_effect(*args, **kwargs):
                budget = kwargs.get("budget")
                if budget:
                    budget.record_call(tokens_in=100, tokens_out=40, cache_hit=False)
                te = kwargs.get("trace_events")
                if te is not None:
                    te.append(_trace_event("gemini", "gemini-3.5-flash"))
                return mock_response
            mock_complete.side_effect = side_effect
            report = run_verification_pipeline(
                requirements_text=req_text, zip_bytes=zip_bytes, data_dir=tmp_path / "data",
                job_source=JobSource.USER_UPLOAD,
            )

    ai = report.ai_usage
    assert ai.llm_configured is True
    assert ai.live_calls >= 1
    # Provider must reflect actual usage (only Gemini called), not that both keys exist
    assert ai.provider == "Google Gemini", f"unexpected provider: {ai.provider!r}"
    assert ai.model_id == "gemini-3.5-flash"
    assert ai.extraction_source == "llm_live"
    assert ai.fallback_used is False


def test_ai_usage_provider_reflects_actual_usage_both(tmp_path: Path):
    """When both Gemini and Groq calls are traced, provider lists both."""
    req_text = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    zip_bytes = _make_dummy_zip()
    mock_response = {
        "requirements": [{
            "id": "REQ-001", "title": "Addition", "text": "add(1, 2) returns 3",
            "conditions": [{"description": "add(1, 2) returns 3", "source_phrase": "add(1, 2) returns 3", "non_verifiable": False}],
        }]
    }

    with patch.dict(os.environ, {
        "GEMINI_API_KEY": "gemini-key",
        "GEMINI_MODEL": "gemini-3.5-flash",
        "GROQ_API_KEY": "groq-key",
        "GROQ_MODEL": "openai/gpt-oss-120b",
    }):
        with patch("backend.app.graph.nodes.extract.complete_json", return_value=mock_response) as mock_complete:
            def side_effect(*args, **kwargs):
                budget = kwargs.get("budget")
                if budget:
                    budget.record_call(tokens_in=100, tokens_out=40, cache_hit=False)
                te = kwargs.get("trace_events")
                if te is not None:
                    te.append(_trace_event("gemini", "gemini-3.5-flash"))
                    te.append(_trace_event("groq", "openai/gpt-oss-120b"))
                return mock_response
            mock_complete.side_effect = side_effect
            report = run_verification_pipeline(
                requirements_text=req_text, zip_bytes=zip_bytes, data_dir=tmp_path / "data",
                job_source=JobSource.USER_UPLOAD,
            )

    ai = report.ai_usage
    assert ai.live_calls >= 2
    assert ai.provider == "Google Gemini, Groq", f"unexpected provider: {ai.provider!r}"
    assert ai.extraction_source == "llm_live"


# ---------------------------------------------------------------------------
# 10. Telemetry: cache hits are not counted as live calls
# ---------------------------------------------------------------------------

def test_ai_usage_cache_hits_not_live_calls(tmp_path: Path):
    """Cache-hit calls increment cache_hits, not live_calls or tokens."""
    req_text = "## REQ-001: Addition\n- REQ-001.C1: add(1, 2) returns 3\n"
    zip_bytes = _make_dummy_zip()
    mock_response = {
        "requirements": [{
            "id": "REQ-001", "title": "Addition", "text": "add(1, 2) returns 3",
            "conditions": [{"description": "add(1, 2) returns 3", "source_phrase": "add(1, 2) returns 3", "non_verifiable": False}],
        }]
    }

    with patch.dict(os.environ, {
        "GEMINI_API_KEY": "gemini-key",
        "GEMINI_MODEL": "gemini-3.5-flash",
    }):
        with patch("backend.app.graph.nodes.extract.complete_json", return_value=mock_response) as mock_complete:
            def side_effect(*args, **kwargs):
                budget = kwargs.get("budget")
                if budget:
                    budget.record_call(cache_hit=True)
                te = kwargs.get("trace_events")
                if te is not None:
                    te.append(_trace_event("gemini", "gemini-3.5-flash", cache_hit=True))
                return mock_response
            mock_complete.side_effect = side_effect
            report = run_verification_pipeline(
                requirements_text=req_text, zip_bytes=zip_bytes, data_dir=tmp_path / "data",
                job_source=JobSource.USER_UPLOAD,
            )

    ai = report.ai_usage
    assert ai.cache_hits >= 1
    assert ai.live_calls == 0
    assert ai.tokens_in == 0
    assert ai.tokens_out == 0
    assert ai.extraction_source == "llm_cache"
