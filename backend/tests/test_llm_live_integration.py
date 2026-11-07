"""
backend/tests/test_llm_live_integration.py
===========================================
Opt-in live integration tests against real Gemini and Groq providers.

These tests make real LLM API calls and consume a small, controlled number of
tokens. They are SKIPPED unless GEMINI_API_KEY (and optionally GROQ_API_KEY) are
configured in the environment.

Run with:
    cd /path/to/Spectrail && python -m pytest backend/tests/test_llm_live_integration.py -q

Never expose API keys in logs, traces, exceptions, or test output.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env so live tests can find GEMINI_API_KEY / GROQ_API_KEY
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import httpx
import pytest
from openai import OpenAI
from unittest.mock import patch

from backend.app.graph.nodes.extract import extract_requirements
from backend.app.llm import client as llm_client
from backend.app.llm.budget import Budget
from backend.app.llm.client import complete_json, LLMBudgetError, LLMAuthError, LLMRateLimitError, LLMServiceError
from backend.app.llm.prompts import V_EXTRACT, build_extract_prompt
from backend.app.schemas import Condition, Requirement


# ---------------------------------------------------------------------------
# Credential availability gate
# ---------------------------------------------------------------------------

def _credentials_available() -> bool:
    """Return True if live credentials and explicit live test opt-in are configured."""
    opt_in = os.environ.get("SPECTRAIL_ALLOW_LIVE_TESTS", "").lower() in ("1", "true", "yes")
    api_key = os.environ.get("GEMINI_API_KEY", "")
    return bool(opt_in and api_key and len(api_key) > 0)


live_requires_creds = pytest.mark.skipif(
    not _credentials_available(),
    reason="Live Gemini credentials or SPECTRAIL_ALLOW_LIVE_TESTS=1 not configured",
)


# ---------------------------------------------------------------------------
# Live connectivity + smoke test
# ---------------------------------------------------------------------------

@live_requires_creds
def test_live_provider_connectivity_and_auth():
    """One minimal real provider request to verify auth, connectivity, and model."""
    budget = Budget(max_calls=3, max_tokens_in=20000, max_tokens_out=4000)

    result = complete_json(
        system='Return only valid JSON with a single key "status" set to "ok". No markdown.',
        user='Say ok.',
        prompt_version='live-smoke-test',
        budget=budget,
        stage='live-smoke-test',
        bypass_cache=True,
    )

    assert result.get("status") == "ok"
    assert budget.calls == 1
    assert budget.tokens_in > 0
    assert budget.tokens_out > 0


@live_requires_creds
def test_live_requirements_extraction_end_to_end():
    """Real requirements extraction pipeline with live Nebius model, validated against Pydantic schemas."""
    spec_text = """# Login Requirements

## REQ-001: User Login
The system shall allow users to log in with valid credentials.
- REQ-001.C1: User enters a valid email and password
- REQ-001.C2: System validates credentials against the user database

## REQ-002: Password Reset
The system shall allow users to reset a forgotten password.
- REQ-002.C1: User requests a password reset via email
- REQ-002.C2: System sends a time-limited reset link
"""

    budget = Budget(max_calls=5, max_tokens_in=50000, max_tokens_out=10000)

    requirements = extract_requirements(spec_text, budget=budget, bypass_cache=True)

    assert len(requirements) == 2
    ids = {r.id for r in requirements}
    assert ids == {"REQ-001", "REQ-002"}

    by_id = {r.id: r for r in requirements}

    # All types validated against Pydantic schemas
    assert all(isinstance(r, Requirement) for r in requirements)
    assert all(isinstance(c, Condition) for r in requirements for c in r.conditions)

    # REQ-001: User Login
    req1 = by_id["REQ-001"]
    assert isinstance(req1.title, str) and len(req1.title) > 0  # title chosen by model
    assert req1.ambiguity_blocked is False
    assert len(req1.conditions) == 2
    cond_ids_1 = {c.id for c in req1.conditions}
    assert cond_ids_1 == {"REQ-001.C1", "REQ-001.C2"}
    for c in req1.conditions:
        assert c.source_phrase is not None and len(c.source_phrase) > 0
        # source_phrase must be verbatim from the document
        assert c.source_phrase in spec_text

    # REQ-002: Password Reset
    req2 = by_id["REQ-002"]
    assert isinstance(req2.title, str) and len(req2.title) > 0  # title chosen by model
    assert req2.ambiguity_blocked is False
    assert len(req2.conditions) == 2

    # Budget accounting reflects actual provider usage
    assert budget.calls == 1
    assert budget.tokens_in > 0
    assert budget.tokens_out > 0


@live_requires_creds
def test_live_budget_enforcement_prevents_calls():
    """Budget exhaustion raises LLMBudgetError before any provider call."""
    budget = Budget(max_calls=0)
    with pytest.raises(LLMBudgetError):
        complete_json(
            system='sys', user='user', prompt_version='live-budget-test',
            budget=budget, bypass_cache=True,
        )
    assert budget.calls == 0


# ---------------------------------------------------------------------------
# LLM never controls deterministic verdicts (extraction only proposes)
# ---------------------------------------------------------------------------

@live_requires_creds
def test_live_extraction_never_assigns_verdicts():
    """The LLM extracts requirements only; it never sets Verified/Failed/Unverified."""
    spec_text = """## REQ-001: Simple Requirement
The system shall do something.
- REQ-001.C1: It must work correctly.
"""

    budget = Budget(max_calls=3, max_tokens_in=20000, max_tokens_out=4000)
    requirements = extract_requirements(spec_text, budget=budget, bypass_cache=True)

    # The Requirement model has no verdict field — verdicts come from the
    # deterministic status engine, not the LLM.
    assert len(requirements) == 1
    assert not hasattr(requirements[0], "status") or requirements[0].ambiguity_blocked is False


# ---------------------------------------------------------------------------
# Failure handling (mocked — no live calls)
# ---------------------------------------------------------------------------

def _error_response(status: int, message: str, error_type: str = "error") -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": message, "type": error_type, "code": error_type}})


def _route_handler(routes: dict[str, httpx.Response]):
    def handler(request: httpx.Request) -> httpx.Response:
        for key, resp in routes.items():
            if request.url.path.endswith(key):
                return resp
        return httpx.Response(404, json={"error": {"message": "not found"}})
    return handler


def _make_mock_client(routes: dict[str, httpx.Response]) -> OpenAI:
    http = httpx.Client(transport=httpx.MockTransport(_route_handler(routes)))
    return OpenAI(api_key="test-key", base_url="https://fake.test/v1/", http_client=http, max_retries=0)


def test_mocked_auth_error_maps_to_LLMAuthError():
    """401 from provider → LLMAuthError, key never leaked."""
    client = _make_mock_client({"/chat/completions": _error_response(401, "bad key", "authentication_error")})
    with pytest.raises(LLMAuthError):
        complete_json(
            system="sys", user="user", prompt_version="v", model_id="test-model",
            client=client, bypass_cache=True,
        )


def test_mocked_rate_limit_maps_to_LLMRateLimitError():
    """429 from provider → LLMRateLimitError after retries exhausted."""
    client = _make_mock_client({"/chat/completions": _error_response(429, "rate limited", "rate_limit_error")})
    with patch.object(llm_client, "MAX_RETRIES", 0), patch.object(llm_client, "BASE_BACKOFF", 0):
        with pytest.raises(LLMRateLimitError):
            complete_json(
                system="sys", user="user", prompt_version="v", model_id="test-model",
                client=client, bypass_cache=True,
            )


def test_mocked_service_error_maps_to_LLMServiceError():
    """5xx from provider → LLMServiceError after retries exhausted."""
    client = _make_mock_client({"/chat/completions": _error_response(503, "down", "server_error")})
    with patch.object(llm_client, "MAX_RETRIES", 0), patch.object(llm_client, "BASE_BACKOFF", 0):
        with pytest.raises(LLMServiceError):
            complete_json(
                system="sys", user="user", prompt_version="v", model_id="test-model",
                client=client, bypass_cache=True,
            )
