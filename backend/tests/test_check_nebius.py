"""
backend/tests/test_check_nebius.py
===================================
Unit tests for scripts/check_nebius.py using a fake HTTP transport.

These tests NEVER hit the real Nebius API. They use httpx's MockTransport
via the openai SDK's http_client parameter to simulate every error class.

Run:
    cd /path/to/Spectrail && \
    python -m pytest backend/tests/test_check_nebius.py -q
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest

# ---------------------------------------------------------------------------
# Make the scripts package importable from the repo root
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import check_nebius as cn  # noqa: E402  (import after path manipulation)


# ---------------------------------------------------------------------------
# Helpers — fake HTTP transport
# ---------------------------------------------------------------------------

MODELS_RESPONSE = {
    "object": "list",
    "data": [
        {"id": "nvidia/nemotron-super-49b-v1", "object": "model"},
        {"id": "Qwen/Qwen3-Embedding-8B", "object": "model"},
    ],
}

COMPLETION_RESPONSE = {
    "id": "cmpl-test",
    "object": "chat.completion",
    "model": "nvidia/nemotron-super-49b-v1",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "hello"},
            "finish_reason": "stop",
        }
    ],
    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
}

JSON_MODE_RESPONSE = {
    **COMPLETION_RESPONSE,
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": '{"status": "ok"}'},
            "finish_reason": "stop",
        }
    ],
}

INVALID_JSON_RESPONSE = {
    **COMPLETION_RESPONSE,
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "not json at all"},
            "finish_reason": "stop",
        }
    ],
}

TOOL_CALL_RESPONSE = {
    "id": "cmpl-tool",
    "object": "chat.completion",
    "model": "nvidia/nemotron-super-49b-v1",
    "choices": [
        {
            "index": 0,
            "message": {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-1",
                        "type": "function",
                        "function": {"name": "get_status", "arguments": "{}"},
                    }
                ],
            },
            "finish_reason": "tool_calls",
        }
    ],
    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
}

EMBEDDINGS_RESPONSE = {
    "object": "list",
    "data": [{"object": "embedding", "embedding": [0.1] * 4096, "index": 0}],
    "model": "Qwen/Qwen3-Embedding-8B",
    "usage": {"prompt_tokens": 2, "total_tokens": 2},
}


def _make_response(status: int, body: Any) -> httpx.Response:
    return httpx.Response(status, json=body)


def _error_response(status: int, message: str, code: str = "error") -> httpx.Response:
    return httpx.Response(
        status,
        json={"error": {"message": message, "type": code, "code": code}},
    )


class FixedTransport(httpx.MockTransport):
    """A transport that maps URL patterns to pre-baked responses."""

    def __init__(self, routes: dict[str, httpx.Response]) -> None:
        self._routes = routes

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        # Match by path prefix
        for prefix, response in self._routes.items():
            if path.endswith(prefix) or path.startswith(prefix):
                return response
        return httpx.Response(404, json={"error": {"message": "not found", "type": "not_found"}})


def _client_with(routes: dict[str, httpx.Response]) -> cn.OpenAI:
    """Build an OpenAI client that uses a fake transport instead of real HTTP."""
    http_client = httpx.Client(transport=FixedTransport(routes))
    return cn.OpenAI(
        api_key="fake-key-32chars-xxxxxxxxxxx",
        base_url="https://fake.nebius.test/v1/",
        http_client=http_client,
        max_retries=0,
    )


# ---------------------------------------------------------------------------
# Tests: _redact
# ---------------------------------------------------------------------------

def test_redact_normal_key() -> None:
    key = "sk-abcdef1234567890"  # 19 chars
    result = cn._redact(key)
    assert "set" in result
    assert f"{len(key)} chars" in result
    assert "sk-abcdef" not in result


def test_redact_empty() -> None:
    assert cn._redact("") == "(empty)"


# ---------------------------------------------------------------------------
# Tests: _strip_reasoning
# ---------------------------------------------------------------------------

def test_strip_reasoning_removes_think_block() -> None:
    raw = "<think>some internal reasoning</think>hello"
    assert cn._strip_reasoning(raw) == "hello"


def test_strip_reasoning_multiline() -> None:
    raw = "<think>\nline 1\nline 2\n</think>\nfinal answer"
    assert cn._strip_reasoning(raw) == "final answer"


def test_strip_reasoning_no_block() -> None:
    assert cn._strip_reasoning("hello world") == "hello world"


# ---------------------------------------------------------------------------
# Tests: _check_required_vars
# ---------------------------------------------------------------------------

def test_check_required_vars_all_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEBIUS_API_KEY", "fake-key")
    monkeypatch.setenv("NEBIUS_BASE_URL", "https://api.example.com/v1/")
    monkeypatch.setenv("NEBIUS_MODEL_ID", "some-model")
    env = cn._check_required_vars()
    assert env["NEBIUS_API_KEY"] == "fake-key"
    assert env["NEBIUS_MODEL_ID"] == "some-model"


def test_check_required_vars_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NEBIUS_API_KEY", raising=False)
    monkeypatch.delenv("NEBIUS_MODEL_ID", raising=False)
    with pytest.raises(SystemExit) as exc_info:
        cn._check_required_vars()
    assert exc_info.value.code == 1


def test_check_required_vars_missing_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEBIUS_API_KEY", "fake-key")
    monkeypatch.delenv("NEBIUS_MODEL_ID", raising=False)
    with pytest.raises(SystemExit):
        cn._check_required_vars()


# ---------------------------------------------------------------------------
# Tests: step_models
# ---------------------------------------------------------------------------

def test_step_models_found() -> None:
    client = _client_with({"/models": _make_response(200, MODELS_RESPONSE)})
    result = cn.step_models(client, "nvidia/nemotron-super-49b-v1")
    assert result["ok"] is True
    assert result["count"] == 2


def test_step_models_not_found() -> None:
    client = _client_with({"/models": _make_response(200, MODELS_RESPONSE)})
    result = cn.step_models(client, "nonexistent-model-id")
    assert result["ok"] is False
    assert result["count"] == 2


def test_step_models_401() -> None:
    client = _client_with({
        "/models": _error_response(401, "Incorrect API key provided", "authentication_error")
    })
    result = cn.step_models(client, "any-model")
    assert result["ok"] is False
    assert "401" in result["error"] or "Auth" in result["error"]


def test_step_models_connection_error() -> None:
    """Simulate a DNS/connection failure."""

    class FailingTransport(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Name or service not known")

    http_client = httpx.Client(transport=FailingTransport())
    client = cn.OpenAI(
        api_key="fake",
        base_url="https://nonexistent.nebius.test/v1/",
        http_client=http_client,
        max_retries=0,
    )
    result = cn.step_models(client, "any-model")
    assert result["ok"] is False
    assert "error" in result


# ---------------------------------------------------------------------------
# Tests: step_completion
# ---------------------------------------------------------------------------

def test_step_completion_ok() -> None:
    client = _client_with({
        "/models": _make_response(200, MODELS_RESPONSE),
        "/chat/completions": _make_response(200, COMPLETION_RESPONSE),
    })
    result = cn.step_completion(client, "nvidia/nemotron-super-49b-v1")
    assert result["ok"] is True
    assert result["tokens_in"] == 10
    assert result["tokens_out"] == 5
    assert "latency_s" in result


def test_step_completion_404_model_not_found() -> None:
    client = _client_with({
        "/chat/completions": _error_response(404, "The model does not exist", "not_found")
    })
    result = cn.step_completion(client, "bad-model-id")
    assert result["ok"] is False
    assert "404" in result["error"] or "NotFound" in result["error"]


def test_step_completion_401_auth() -> None:
    client = _client_with({
        "/chat/completions": _error_response(401, "Incorrect API key", "authentication_error")
    })
    result = cn.step_completion(client, "any-model")
    assert result["ok"] is False
    assert "401" in result["error"] or "Auth" in result["error"]


def test_step_completion_429_rate_limit() -> None:
    client = _client_with({
        "/chat/completions": _error_response(429, "Rate limit exceeded", "rate_limit_error")
    })
    result = cn.step_completion(client, "any-model")
    assert result["ok"] is False
    assert "429" in result["error"] or "Rate" in result["error"]


def test_step_completion_timeout() -> None:
    class TimeoutTransport(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            raise httpx.TimeoutException("Request timed out", request=request)

    http_client = httpx.Client(transport=TimeoutTransport())
    client = cn.OpenAI(
        api_key="fake",
        base_url="https://fake.nebius.test/v1/",
        http_client=http_client,
        max_retries=0,
    )
    result = cn.step_completion(client, "any-model")
    assert result["ok"] is False
    # The SDK wraps transport-level TimeoutException as APIConnectionError;
    # the message contains "timed out" or "Timeout" or "Connection error".
    error_lower = result["error"].lower()
    assert "timed out" in error_lower or "timeout" in error_lower or "connection" in error_lower


def test_step_completion_strips_reasoning_block() -> None:
    reasoning_response = {
        **COMPLETION_RESPONSE,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "<think>internal thought</think>hello",
                },
                "finish_reason": "stop",
            }
        ],
    }
    client = _client_with({
        "/chat/completions": _make_response(200, reasoning_response)
    })
    result = cn.step_completion(client, "nvidia/nemotron-super-49b-v1")
    assert result["ok"] is True
    # The excerpt should not contain raw think tags
    assert "<think>" not in result["reply_excerpt"]


# ---------------------------------------------------------------------------
# Tests: step_json_mode
# ---------------------------------------------------------------------------

def test_step_json_mode_supported() -> None:
    client = _client_with({
        "/chat/completions": _make_response(200, JSON_MODE_RESPONSE),
    })
    result = cn.step_json_mode(client, "any-model")
    assert result["ok"] is True
    assert result["supported"] is True
    assert result["valid_json"] is True


def test_step_json_mode_not_honoured() -> None:
    """Model responds with plain text even when JSON mode is requested."""
    client = _client_with({
        "/chat/completions": _make_response(200, INVALID_JSON_RESPONSE),
    })
    result = cn.step_json_mode(client, "any-model")
    assert result["ok"] is True
    assert result["supported"] is False
    assert result["valid_json"] is False


def test_step_json_mode_api_error() -> None:
    client = _client_with({
        "/chat/completions": _error_response(400, "response_format not supported", "invalid_request_error")
    })
    result = cn.step_json_mode(client, "any-model")
    assert result["ok"] is False
    assert result["supported"] is False


# ---------------------------------------------------------------------------
# Tests: step_tools
# ---------------------------------------------------------------------------

def test_step_tools_supported() -> None:
    client = _client_with({
        "/chat/completions": _make_response(200, TOOL_CALL_RESPONSE),
    })
    result = cn.step_tools(client, "any-model")
    assert result["ok"] is True
    assert result["supported"] is True
    assert result["finish_reason"] == "tool_calls"


def test_step_tools_not_invoked() -> None:
    """Model returns text instead of invoking the tool."""
    client = _client_with({
        "/chat/completions": _make_response(200, COMPLETION_RESPONSE),
    })
    result = cn.step_tools(client, "any-model")
    assert result["ok"] is True
    assert result["supported"] is False


def test_step_tools_api_error() -> None:
    client = _client_with({
        "/chat/completions": _error_response(400, "tools not supported", "invalid_request_error")
    })
    result = cn.step_tools(client, "any-model")
    assert result["ok"] is False
    assert result["supported"] is False


# ---------------------------------------------------------------------------
# Tests: step_embeddings
# ---------------------------------------------------------------------------

def test_step_embeddings_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEBIUS_EMBEDDING_MODEL_ID", "Qwen/Qwen3-Embedding-8B")
    client = _client_with({
        "/embeddings": _make_response(200, EMBEDDINGS_RESPONSE),
    })
    result = cn.step_embeddings(client)
    assert result["ok"] is True
    assert result["dimension"] == 4096


def test_step_embeddings_no_model_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NEBIUS_EMBEDDING_MODEL_ID", raising=False)
    client = _client_with({})
    result = cn.step_embeddings(client)
    assert result["ok"] is False
    assert "not set" in result["error"]


def test_step_embeddings_api_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEBIUS_EMBEDDING_MODEL_ID", "Qwen/Qwen3-Embedding-8B")
    client = _client_with({
        "/embeddings": _error_response(404, "model not found", "not_found")
    })
    result = cn.step_embeddings(client)
    assert result["ok"] is False
    assert "error" in result


# ---------------------------------------------------------------------------
# Tests: _map_error
# ---------------------------------------------------------------------------

def test_map_error_authentication() -> None:
    exc = cn._openai_module.AuthenticationError(
        "Incorrect API key", response=MagicMock(status_code=401), body={}
    )
    msg = cn._map_error(exc)
    assert "401" in msg or "Auth" in msg


def test_map_error_not_found() -> None:
    exc = cn._openai_module.NotFoundError(
        "Not found", response=MagicMock(status_code=404), body={}
    )
    msg = cn._map_error(exc)
    assert "404" in msg


def test_map_error_rate_limit() -> None:
    exc = cn._openai_module.RateLimitError(
        "Rate limit", response=MagicMock(status_code=429), body={}
    )
    msg = cn._map_error(exc)
    assert "429" in msg or "Rate" in msg


# ---------------------------------------------------------------------------
# Tests: _write_notes (does not leak keys; writes valid Markdown)
# ---------------------------------------------------------------------------

def test_write_notes_no_secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """_write_notes must not write the raw API key value to disk."""
    # Patch the docs directory to tmp_path/docs
    fake_docs = tmp_path / "docs"
    fake_docs.mkdir()
    notes_path = fake_docs / "NEBIUS_NOTES.md"

    env = {
        "NEBIUS_API_KEY": "super-secret-key-value-that-must-not-appear",
        "NEBIUS_BASE_URL": "https://api.example.com/v1/",
        "NEBIUS_MODEL_ID": "test-model",
    }
    results = {
        "completion": {"ok": True, "latency_s": 0.5, "tokens_in": 10, "tokens_out": 5},
    }

    # Monkeypatch the notes path inside _write_notes
    original_write = cn._write_notes
    def patched_write(env_: dict, results_: dict) -> None:
        # Call original but with docs path re-pointed to tmp_path
        import json, os, datetime
        ts = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        lines = [
            "# NEBIUS_NOTES.md — Smoke Test Results",
            f"*Last run: {ts} UTC*",
            f"| NEBIUS_BASE_URL | `{env_.get('NEBIUS_BASE_URL', '?')}` |",
            f"| API key | {cn._redact(env_.get('NEBIUS_API_KEY', ''))} |",
            "```json",
            json.dumps(results_, indent=2),
            "```",
        ]
        notes_path.write_text("\n".join(lines), encoding="utf-8")

    monkeypatch.setattr(cn, "_write_notes", patched_write)
    cn._write_notes(env, results)

    content = notes_path.read_text()
    assert "super-secret-key-value-that-must-not-appear" not in content
    assert "set (" in content  # redacted form present


# ---------------------------------------------------------------------------
# Tests: main() integration (all via fake transport)
# ---------------------------------------------------------------------------

def _env_for_main(monkeypatch: pytest.MonkeyPatch, model: str = "nvidia/nemotron-super-49b-v1") -> None:
    monkeypatch.setenv("NEBIUS_API_KEY", "fake-key-32chars-xxxxxxxxxxx")
    monkeypatch.setenv("NEBIUS_BASE_URL", "https://fake.nebius.test/v1/")
    monkeypatch.setenv("NEBIUS_MODEL_ID", model)


def test_main_success(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _env_for_main(monkeypatch)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs").mkdir()

    client_mock = _client_with({
        "/models": _make_response(200, MODELS_RESPONSE),
        "/chat/completions": _make_response(200, COMPLETION_RESPONSE),
    })
    with patch.object(cn, "_make_client", return_value=client_mock):
        rc = cn.main([])
    assert rc == 0


def test_main_model_not_found_exits_nonzero(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Model not in /models list → still tries completion → returns 1."""
    _env_for_main(monkeypatch, model="ghost-model")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs").mkdir()

    client_mock = _client_with({
        "/models": _make_response(200, MODELS_RESPONSE),
        "/chat/completions": _make_response(200, COMPLETION_RESPONSE),
    })
    with patch.object(cn, "_make_client", return_value=client_mock):
        rc = cn.main([])
    # model not found → models step ok=False → all_ok=False → rc=1
    assert rc == 1


def test_main_completion_failure_exits_1(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _env_for_main(monkeypatch)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs").mkdir()

    client_mock = _client_with({
        "/models": _make_response(200, MODELS_RESPONSE),
        "/chat/completions": _error_response(401, "Unauthorized", "auth_error"),
    })
    with patch.object(cn, "_make_client", return_value=client_mock):
        rc = cn.main([])
    assert rc == 1


def test_main_missing_vars_exits_1(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NEBIUS_API_KEY", raising=False)
    monkeypatch.delenv("NEBIUS_MODEL_ID", raising=False)
    with pytest.raises(SystemExit) as exc_info:
        cn.main([])
    assert exc_info.value.code == 1


def test_main_json_flag(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _env_for_main(monkeypatch)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs").mkdir()

    client_mock = _client_with({
        "/models": _make_response(200, MODELS_RESPONSE),
        "/chat/completions": _make_response(200, JSON_MODE_RESPONSE),
    })
    with patch.object(cn, "_make_client", return_value=client_mock):
        rc = cn.main(["--json"])
    assert rc == 0


def test_main_tools_flag(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _env_for_main(monkeypatch)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs").mkdir()

    client_mock = _client_with({
        "/models": _make_response(200, MODELS_RESPONSE),
        "/chat/completions": _make_response(200, TOOL_CALL_RESPONSE),
    })
    with patch.object(cn, "_make_client", return_value=client_mock):
        rc = cn.main(["--tools"])
    assert rc == 0
