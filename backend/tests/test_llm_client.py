"""
backend/tests/test_llm_client.py
==================================
Unit tests for backend/app/llm/client.py and backend/app/llm/cache.py.

All tests use mock HTTP transports — no real Nebius API calls are made.
Run:
    cd /path/to/Spectrail && python -m pytest backend/tests/test_llm_client.py -q
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from unittest.mock import patch, MagicMock

import httpx
import pytest

import openai
from openai import OpenAI

from backend.app.llm import client as llm_client
from backend.app.llm.client import (
    complete_json,
    make_client,
    LLMAuthError,
    LLMBudgetError,
    LLMRateLimitError,
    LLMResponseError,
    LLMServiceError,
    _safe_error_message,
    _try_parse_json,
)
from backend.app.llm.budget import Budget, BudgetExhausted
from backend.app.llm.cache import cache_get, cache_put, _cache_key


# ---------------------------------------------------------------------------
# Fake HTTP transport helpers
# ---------------------------------------------------------------------------

def _json_response(status: int, body: Any) -> httpx.Response:
    return httpx.Response(status, json=body)


def _error_response(status: int, message: str, error_type: str = "error") -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": message, "type": error_type, "code": error_type}})


GOOD_COMPLETION = {
    "id": "cmpl-test",
    "object": "chat.completion",
    "model": "test-model",
    "choices": [
        {"index": 0, "message": {"role": "assistant", "content": '{"requirements": []}'}, "finish_reason": "stop"}
    ],
    "usage": {"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
}

JSON_DICT_RESPONSE = {
    **GOOD_COMPLETION,
    "choices": [
        {"index": 0, "message": {"role": "assistant", "content": '{"key": "value", "n": 42}'}, "finish_reason": "stop"}
    ],
}

MALFORMED_JSON_RESPONSE = {
    **GOOD_COMPLETION,
    "choices": [
        {"index": 0, "message": {"role": "assistant", "content": "not json at all"}, "finish_reason": "stop"}
    ],
}

REASONING_THEN_JSON = {
    **GOOD_COMPLETION,
    "choices": [
        {
            "index": 0,
            "message": {
                "role": "assistant",
                "content": "<think>reasoning block</think>{\"answer\": 1}",
            },
            "finish_reason": "stop",
        }
    ],
}


class FixedTransport(httpx.BaseTransport):
    """Routes URL paths to pre-baked responses."""

    def __init__(self, routes: dict[str, httpx.Response]) -> None:
        self._routes = routes

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        for key, resp in self._routes.items():
            if path.endswith(key):
                return resp
        return httpx.Response(404, json={"error": {"message": "not found", "type": "not_found"}})


class SequentialTransport(httpx.BaseTransport):
    """Returns responses in sequence; last one repeated."""

    def __init__(self, responses: list[httpx.Response]) -> None:
        self._responses = list(responses)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if self._responses:
            return self._responses.pop(0)
        return httpx.Response(500, json={"error": {"message": "exhausted", "type": "server_error"}})


def _make_test_client(routes: dict[str, httpx.Response]) -> OpenAI:
    http = httpx.Client(transport=FixedTransport(routes))
    return OpenAI(
        api_key="fake-key-32chars-xxxxxxxxxxx",
        base_url="https://fake.nebius.test/v1/",
        http_client=http,
        max_retries=0,
    )


def _call(
    client: OpenAI,
    system: str = "You are helpful.",
    user: str = "Say hi.",
    prompt_version: str = "test-v1",
    budget: Budget | None = None,
    trace_events: list | None = None,
    bypass_cache: bool = True,
    cache_dir=None,
    model_id: str = "test-model",
) -> dict:
    return complete_json(
        system=system,
        user=user,
        prompt_version=prompt_version,
        model_id=model_id,
        client=client,
        budget=budget,
        trace_events=trace_events,
        bypass_cache=bypass_cache,
        cache_dir=cache_dir,
    )


# ---------------------------------------------------------------------------
# _safe_error_message
# ---------------------------------------------------------------------------

def test_safe_error_message_auth() -> None:
    exc = openai.AuthenticationError("bad key", response=MagicMock(status_code=401), body={})
    msg = _safe_error_message(exc)
    assert "401" in msg or "Auth" in msg
    # Must never reveal the actual key string
    assert "fake-key" not in msg


def test_safe_error_message_not_found() -> None:
    exc = openai.NotFoundError("model not found", response=MagicMock(status_code=404), body={})
    msg = _safe_error_message(exc)
    assert "404" in msg


def test_safe_error_message_rate_limit() -> None:
    exc = openai.RateLimitError("too many", response=MagicMock(status_code=429), body={})
    msg = _safe_error_message(exc)
    assert "429" in msg or "Rate" in msg


# ---------------------------------------------------------------------------
# _try_parse_json
# ---------------------------------------------------------------------------

def test_try_parse_json_valid() -> None:
    result, err = _try_parse_json('{"a": 1}')
    assert result == {"a": 1}
    assert err is None


def test_try_parse_json_with_preamble() -> None:
    text = "Here is the JSON:\n\n{\"x\": 99}\n\nDone."
    result, err = _try_parse_json(text)
    assert result == {"x": 99}
    assert err is None


def test_try_parse_json_invalid() -> None:
    result, err = _try_parse_json("this is not json")
    assert result is None
    assert err is not None


def test_try_parse_json_list_not_dict() -> None:
    result, err = _try_parse_json("[1, 2, 3]")
    assert result is None


# ---------------------------------------------------------------------------
# complete_json: happy path
# ---------------------------------------------------------------------------

def test_complete_json_returns_dict() -> None:
    client = _make_test_client({"/chat/completions": _json_response(200, JSON_DICT_RESPONSE)})
    result = _call(client)
    assert result == {"key": "value", "n": 42}


def test_complete_json_strips_reasoning() -> None:
    client = _make_test_client({"/chat/completions": _json_response(200, REASONING_THEN_JSON)})
    result = _call(client)
    assert result == {"answer": 1}


def test_complete_json_records_trace_event() -> None:
    client = _make_test_client({"/chat/completions": _json_response(200, JSON_DICT_RESPONSE)})
    events: list = []
    _call(client, trace_events=events)
    assert any(e["type"] == "llm_call" for e in events)
    call_event = next(e for e in events if e["type"] == "llm_call")
    assert call_event["cache_hit"] is False
    assert "tokens_in" in call_event


def test_complete_json_records_budget() -> None:
    client = _make_test_client({"/chat/completions": _json_response(200, JSON_DICT_RESPONSE)})
    budget = Budget()
    _call(client, budget=budget)
    assert budget.calls == 1
    assert budget.tokens_in > 0
    assert budget.tokens_out > 0


# ---------------------------------------------------------------------------
# complete_json: repair call
# ---------------------------------------------------------------------------

def test_complete_json_repair_on_bad_json(tmp_path: Path) -> None:
    """First call returns invalid JSON; second (repair) call returns valid JSON."""
    good_repair = {
        **GOOD_COMPLETION,
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": '{"repaired": true}'}, "finish_reason": "stop"}
        ],
    }
    responses = [
        _json_response(200, MALFORMED_JSON_RESPONSE),
        _json_response(200, good_repair),
    ]
    http = httpx.Client(transport=SequentialTransport(responses))
    client = OpenAI(
        api_key="fake-key-32chars-xxxxxxxxxxx",
        base_url="https://fake.nebius.test/v1/",
        http_client=http,
        max_retries=0,
    )
    events: list = []
    result = complete_json(
        system="sys",
        user="user",
        prompt_version="test-v1",
        model_id="test-model",
        client=client,
        bypass_cache=True,
        trace_events=events,
    )
    assert result == {"repaired": True}
    assert any(e["type"] == "llm_repair" for e in events)


def test_complete_json_raises_response_error_if_repair_fails() -> None:
    """Both main call and repair return invalid JSON → LLMResponseError."""
    responses = [
        _json_response(200, MALFORMED_JSON_RESPONSE),
        _json_response(200, MALFORMED_JSON_RESPONSE),
    ]
    http = httpx.Client(transport=SequentialTransport(responses))
    client = OpenAI(
        api_key="fake-key-32chars-xxxxxxxxxxx",
        base_url="https://fake.nebius.test/v1/",
        http_client=http,
        max_retries=0,
    )
    with pytest.raises(LLMResponseError):
        complete_json(
            system="sys",
            user="user",
            prompt_version="test-v1",
            model_id="test-model",
            client=client,
            bypass_cache=True,
        )


def test_complete_json_repair_counts_both_calls() -> None:
    """A successful repair increments budget.calls twice (main + repair) and records both token totals."""
    good_repair = {
        **GOOD_COMPLETION,
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": '{"repaired": true}'}, "finish_reason": "stop"}
        ],
        "usage": {"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40},
    }
    responses = [
        _json_response(200, MALFORMED_JSON_RESPONSE),
        _json_response(200, good_repair),
    ]
    http = httpx.Client(transport=SequentialTransport(responses))
    client = OpenAI(
        api_key="fake-key-32chars-xxxxxxxxxxx",
        base_url="https://fake.nebius.test/v1/",
        http_client=http,
        max_retries=0,
    )
    budget = Budget(max_calls=30)
    result = complete_json(
        system="sys",
        user="user",
        prompt_version="test-v1",
        model_id="test-model",
        client=client,
        budget=budget,
        bypass_cache=True,
    )
    assert result == {"repaired": True}
    # Main call + repair call
    assert budget.calls == 2
    assert budget.tokens_in == 50 + 30  # main prompt_tokens + repair prompt_tokens
    assert budget.tokens_out == 20 + 10  # main completion_tokens + repair completion_tokens


# ---------------------------------------------------------------------------
# complete_json: error mapping
# ---------------------------------------------------------------------------

def test_complete_json_401_raises_auth_error() -> None:
    client = _make_test_client({
        "/chat/completions": _error_response(401, "Incorrect API key", "authentication_error")
    })
    with pytest.raises(LLMAuthError):
        _call(client)


def test_complete_json_429_raises_rate_limit() -> None:
    # No retries: we override MAX_RETRIES to 0 via the client's max_retries=0,
    # but our own retry loop needs to exhaust.  Use SequentialTransport with
    # all 429s.
    responses = [_error_response(429, "rate limited", "rate_limit_error")] * 3
    http = httpx.Client(transport=SequentialTransport(responses))
    client = OpenAI(
        api_key="fake",
        base_url="https://fake.nebius.test/v1/",
        http_client=http,
        max_retries=0,
    )
    with patch.object(llm_client, "MAX_RETRIES", 0):  # skip retry loop
        with pytest.raises(LLMRateLimitError):
            complete_json(
                system="sys",
                user="user",
                prompt_version="test-v1",
                model_id="test-model",
                client=client,
                bypass_cache=True,
            )


def test_complete_json_500_raises_service_error() -> None:
    responses = [_error_response(503, "Service unavailable", "server_error")] * 3
    http = httpx.Client(transport=SequentialTransport(responses))
    client = OpenAI(
        api_key="fake",
        base_url="https://fake.nebius.test/v1/",
        http_client=http,
        max_retries=0,
    )
    with patch.object(llm_client, "MAX_RETRIES", 0), patch.object(llm_client, "BASE_BACKOFF", 0):
        with pytest.raises(LLMServiceError):
            complete_json(
                system="sys",
                user="user",
                prompt_version="test-v1",
                model_id="test-model",
                client=client,
                bypass_cache=True,
            )


def test_complete_json_timeout_raises_service_error() -> None:
    class TimeoutTransport(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            raise httpx.TimeoutException("timed out", request=request)

    http = httpx.Client(transport=TimeoutTransport())
    client = OpenAI(
        api_key="fake",
        base_url="https://fake.nebius.test/v1/",
        http_client=http,
        max_retries=0,
    )
    with patch.object(llm_client, "MAX_RETRIES", 0), patch.object(llm_client, "BASE_BACKOFF", 0):
        with pytest.raises((LLMServiceError, LLMAuthError, llm_client.LLMError)):
            complete_json(
                system="sys",
                user="user",
                prompt_version="test-v1",
                model_id="test-model",
                client=client,
                bypass_cache=True,
            )


# ---------------------------------------------------------------------------
# Budget enforcement
# ---------------------------------------------------------------------------

def test_budget_stop_before_call() -> None:
    """Budget exhausted → LLMBudgetError before any HTTP call is made."""
    client = _make_test_client({"/chat/completions": _json_response(200, JSON_DICT_RESPONSE)})
    budget = Budget(max_calls=0)  # already at limit
    with pytest.raises(LLMBudgetError):
        _call(client, budget=budget)


def test_budget_exhausted_tokens_in() -> None:
    budget = Budget(max_calls=10, max_tokens_in=0)
    client = _make_test_client({"/chat/completions": _json_response(200, JSON_DICT_RESPONSE)})
    with pytest.raises(LLMBudgetError):
        _call(client, budget=budget)


# ---------------------------------------------------------------------------
# Cache behaviour
# ---------------------------------------------------------------------------

def test_cache_hit_skips_call(tmp_path: Path) -> None:
    """If cache already has a result, no HTTP call is made."""
    model = "test-model"
    version = "test-v1"
    system = "sys"
    user = "user"
    full_prompt = system + "\n---\n" + user

    # Pre-populate cache
    cached_data = {"cached": True}
    cache_put(model, version, full_prompt, cached_data, cache_dir=tmp_path)

    # Client that would error if called
    client = _make_test_client({})

    result = complete_json(
        system=system,
        user=user,
        prompt_version=version,
        model_id=model,
        client=client,
        bypass_cache=False,
        cache_dir=tmp_path,
    )
    assert result == {"cached": True}


def test_cache_populated_after_call(tmp_path: Path) -> None:
    """Successful call writes result to disk cache."""
    client = _make_test_client({"/chat/completions": _json_response(200, JSON_DICT_RESPONSE)})
    complete_json(
        system="sys",
        user="user",
        prompt_version="v-write",
        model_id="test-model",
        client=client,
        bypass_cache=False,
        cache_dir=tmp_path,
    )
    # Second call (same params) should hit cache
    events: list = []
    result = complete_json(
        system="sys",
        user="user",
        prompt_version="v-write",
        model_id="test-model",
        client=_make_test_client({}),  # empty client — would fail if called
        bypass_cache=False,
        cache_dir=tmp_path,
        trace_events=events,
    )
    assert result == {"key": "value", "n": 42}
    assert any(e.get("cache_hit") is True for e in events)


def test_bypass_cache_ignores_cached_value(tmp_path: Path) -> None:
    """bypass_cache=True forces a real call even when cache has a value."""
    model, version, system, user = "test-model", "test-v1", "sys", "user"
    full_prompt = system + "\n---\n" + user
    cache_put(model, version, full_prompt, {"cached": True}, cache_dir=tmp_path)

    client = _make_test_client({"/chat/completions": _json_response(200, JSON_DICT_RESPONSE)})
    result = complete_json(
        system=system,
        user=user,
        prompt_version=version,
        model_id=model,
        client=client,
        bypass_cache=True,
        cache_dir=tmp_path,
    )
    assert result == {"key": "value", "n": 42}  # fresh result, not cached


def test_cache_key_different_prompt_version() -> None:
    """Different prompt_version → different cache key (invalidation)."""
    k1 = _cache_key("model", "v1", "prompt")
    k2 = _cache_key("model", "v2", "prompt")
    assert k1 != k2


def test_cache_key_different_model() -> None:
    k1 = _cache_key("model-a", "v1", "prompt")
    k2 = _cache_key("model-b", "v1", "prompt")
    assert k1 != k2


# ---------------------------------------------------------------------------
# make_client & multi-provider resolution
# ---------------------------------------------------------------------------

def test_make_client_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("NEBIUS_API_KEY", raising=False)
    with pytest.raises(LLMAuthError):
        make_client(provider="gemini")


def test_make_client_with_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-for-unit-test")
    c = make_client(provider="gemini")
    assert c is not None


def test_resolve_provider_config_gemini_extraction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
    provider, key, url, model = llm_client.resolve_provider_config(task="extraction")
    assert provider == "gemini"
    assert key == "gemini-test-key"
    assert "googleapis.com" in url
    assert model == "gemini-3.5-flash"


def test_resolve_provider_config_groq_investigation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "groq-test-key")
    provider, key, url, model = llm_client.resolve_provider_config(stage="investigate")
    assert provider == "groq"
    assert key == "groq-test-key"
    assert "groq.com" in url
    assert model == "openai/gpt-oss-120b"


def test_resolve_provider_config_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_EXTRACTION_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "custom-groq-key")
    monkeypatch.setenv("GROQ_MODEL", "custom-model")
    provider, key, url, model = llm_client.resolve_provider_config(task="extraction")
    assert provider == "groq"
    assert key == "custom-groq-key"
    assert model == "custom-model"
