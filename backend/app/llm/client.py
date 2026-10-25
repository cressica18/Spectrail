"""
backend/app/llm/client.py
=========================
Bounded, robust Nebius LLM client for the SpecTrail verification pipeline.

Responsibilities:
  - One call per ``complete_json()`` invocation: system + user → JSON dict.
  - Timeouts: 60 s per request (configurable).
  - Retries: max 2 on 429/5xx with exponential back-off + Retry-After honour.
  - Retries are DISABLED for 4xx errors (except 429).
  - One repair call: if the response fails JSON validation, a single bounded
    repair call is made carrying the validation error.  If that also fails,
    a ``LLMResponseError`` is raised.
  - Reasoning stripping: ``<think>…</think>`` blocks are removed before
    JSON parsing.
  - Cache: ``cache_get / cache_put`` keyed by (model, prompt_version, prompt).
  - Budget: ``budget.check_or_raise()`` before every call;
    ``budget.record_call()`` after.
  - Key safety: the API key is never logged, printed, or included in traces
    or error messages.  Error messages contain only status codes and type labels.
  - response_format=json_object is used when ``json_mode=True`` (set after P1
    smoke test confirms support).

Environment variables (loaded externally via python-dotenv):
  NEBIUS_API_KEY       (required)
  NEBIUS_BASE_URL      (default: https://api.tokenfactory.nebius.com/v1/)
  NEBIUS_MODEL_ID      (required)
  SPECTRAIL_JSON_MODE  (set to "1" if P1 proved response_format works)
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any, Optional

import openai
from openai import OpenAI

from backend.app.llm.budget import Budget, BudgetExhausted
from backend.app.llm.cache import cache_get, cache_put, cache_key_for
from backend.app.llm.prompts import strip_reasoning, PROMPT_VERSIONS

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"
DEFAULT_TIMEOUT = 60.0          # seconds per request
MAX_RETRIES = 2                 # on 429 / 5xx
BASE_BACKOFF = 2.0              # seconds (doubles each retry)
MAX_BACKOFF = 30.0              # cap
MAX_COMPLETION_TOKENS = 8000    # accommodate reasoning-model token overhead
MAX_REPAIR_TOKENS = 2048


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class LLMError(Exception):
    """Base class for all client errors."""


class LLMAuthError(LLMError):
    """401/403 — bad key or insufficient permissions."""


class LLMRateLimitError(LLMError):
    """429 — rate limit; budget should stop further calls."""


class LLMServiceError(LLMError):
    """5xx — transient server error."""


class LLMResponseError(LLMError):
    """Response received but could not be parsed into the expected schema."""


class LLMBudgetError(LLMError):
    """Budget exhausted before the call was made."""


# ---------------------------------------------------------------------------
# Helper: classify SDK exceptions without leaking key
# ---------------------------------------------------------------------------

def _safe_error_message(exc: Exception) -> str:
    """
    Return a safe, non-secret error description.

    Never includes headers, full URLs with auth tokens, or raw env values.
    """
    status = getattr(exc, "status_code", None)
    exc_type = type(exc).__name__
    if isinstance(exc, openai.AuthenticationError):
        return f"AuthenticationError (HTTP 401/403) — check NEBIUS_API_KEY and NEBIUS_BASE_URL"
    if isinstance(exc, openai.NotFoundError):
        return f"NotFoundError (HTTP 404) — model not found; verify NEBIUS_MODEL_ID"
    if isinstance(exc, openai.RateLimitError):
        return f"RateLimitError (HTTP 429)"
    if isinstance(exc, openai.APIStatusError):
        return f"APIStatusError (HTTP {status or '?'}, type={exc_type})"
    if isinstance(exc, openai.APITimeoutError):
        return f"APITimeoutError — request timed out after {DEFAULT_TIMEOUT}s"
    if isinstance(exc, openai.APIConnectionError):
        return f"APIConnectionError — could not reach Nebius endpoint"
    return f"{exc_type}: {str(exc)[:120]}"


def _retry_after(exc: openai.RateLimitError) -> Optional[float]:
    """Extract Retry-After header value if present."""
    try:
        headers = exc.response.headers  # type: ignore[union-attr]
        ra = headers.get("retry-after") or headers.get("Retry-After")
        if ra:
            return min(float(ra), MAX_BACKOFF)
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Client factory
# ---------------------------------------------------------------------------

def make_client(
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT,
    http_client=None,
) -> OpenAI:
    """
    Build an OpenAI-SDK client pointed at Nebius Token Factory.

    ``max_retries=0`` because we handle retry logic ourselves (respecting the
    budget and Retry-After headers).
    """
    key = api_key or os.environ.get("NEBIUS_API_KEY", "")
    url = base_url or os.environ.get("NEBIUS_BASE_URL", DEFAULT_BASE_URL)
    if not key:
        raise LLMAuthError("NEBIUS_API_KEY is not set")

    kwargs: dict[str, Any] = dict(
        api_key=key,
        base_url=url,
        timeout=timeout,
        max_retries=0,
    )
    if http_client is not None:
        kwargs["http_client"] = http_client
    return OpenAI(**kwargs)


# ---------------------------------------------------------------------------
# Core completion helper (with retries)
# ---------------------------------------------------------------------------

def _call_with_retries(
    client: OpenAI,
    model_id: str,
    messages: list[dict],
    max_tokens: int,
    json_mode: bool,
    budget: Optional[Budget],
    stage: str,
) -> tuple[str, int, int]:
    """
    Call ``client.chat.completions.create`` with bounded retries.

    Returns ``(content_text, tokens_in, tokens_out)``.
    Raises ``LLMError`` subclasses on unrecoverable failures.
    """
    kwargs: dict[str, Any] = dict(
        model=model_id,
        messages=messages,
        max_tokens=max_tokens,
        temperature=0,
    )
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    last_exc: Optional[Exception] = None
    budget_reserved = False

    for attempt in range(MAX_RETRIES + 1):
        if budget is not None:
            try:
                # Estimate tokens from messages
                estimated_tokens = sum(len(m.get("content", "")) for m in messages)
                estimated_tokens = max(1, estimated_tokens // 4)
                # Only check/reserve on first attempt; retries reuse the reservation
                if attempt == 0:
                    budget.check_or_raise(stage, estimated_tokens_in=estimated_tokens)
                    budget_reserved = True
            except BudgetExhausted as exc:
                raise LLMBudgetError(str(exc)) from exc

        try:
            resp = client.chat.completions.create(**kwargs)
            choice = resp.choices[0]
            content = choice.message.content or ""
            finish_reason = getattr(choice, "finish_reason", None)
            if finish_reason == "length":
                logger.warning(
                    "LLM response was truncated (finish_reason='length') at max_tokens=%d in stage '%s'",
                    max_tokens,
                    stage,
                )
            usage = resp.usage
            tokens_in = usage.prompt_tokens if usage else 0
            tokens_out = usage.completion_tokens if usage else 0
            return content, tokens_in, tokens_out

        except openai.AuthenticationError as exc:
            # Must be before APIStatusError because AuthenticationError subclasses it
            if budget_reserved and budget is not None:
                budget.release_daily_reservation()
            raise LLMAuthError(_safe_error_message(exc)) from exc

        except openai.RateLimitError as exc:
            last_exc = exc
            if attempt >= MAX_RETRIES:
                break
            delay = _retry_after(exc) or min(BASE_BACKOFF * (2 ** attempt), MAX_BACKOFF)
            logger.warning("Rate limit on attempt %d; sleeping %.1fs", attempt + 1, delay)
            time.sleep(delay)

        except openai.APIStatusError as exc:
            status = getattr(exc, "status_code", 0)
            if status >= 500 and attempt < MAX_RETRIES:
                last_exc = exc
                delay = min(BASE_BACKOFF * (2 ** attempt), MAX_BACKOFF)
                logger.warning("Server error %d on attempt %d; sleeping %.1fs", status, attempt + 1, delay)
                time.sleep(delay)
                continue
            # 4xx (except 429) — non-retryable
            if budget_reserved and budget is not None:
                budget.release_daily_reservation()
            raise _reclassify(exc) from exc

        except (openai.APITimeoutError, openai.APIConnectionError) as exc:
            last_exc = exc
            if attempt >= MAX_RETRIES:
                break
            delay = min(BASE_BACKOFF * (2 ** attempt), MAX_BACKOFF)
            logger.warning("Connection/timeout on attempt %d; sleeping %.1fs", attempt + 1, delay)
            time.sleep(delay)

        except Exception as exc:
            if budget_reserved and budget is not None:
                budget.release_daily_reservation()
            raise LLMError(_safe_error_message(exc)) from exc

    # Exhausted retries
    if budget_reserved and budget is not None:
        budget.release_daily_reservation()
    raise _reclassify(last_exc) from last_exc


def _reclassify(exc: Optional[Exception]) -> LLMError:
    if exc is None:
        return LLMError("Unknown error")
    if isinstance(exc, openai.RateLimitError):
        return LLMRateLimitError(_safe_error_message(exc))
    if isinstance(exc, openai.APIStatusError):
        status = getattr(exc, "status_code", 0)
        return LLMServiceError(f"HTTP {status}: {_safe_error_message(exc)}")
    if isinstance(exc, (openai.APITimeoutError, openai.APIConnectionError)):
        return LLMServiceError(_safe_error_message(exc))
    return LLMError(_safe_error_message(exc))


# ---------------------------------------------------------------------------
# Public API: complete_json
# ---------------------------------------------------------------------------

def complete_json(
    system: str,
    user: str,
    prompt_version: str,
    model_id: Optional[str] = None,
    client: Optional[OpenAI] = None,
    budget: Optional[Budget] = None,
    stage: str = "",
    cache_dir=None,
    bypass_cache: bool = False,
    json_mode: Optional[bool] = None,
    max_tokens: int = MAX_COMPLETION_TOKENS,
    trace_events: Optional[list] = None,
) -> dict[str, Any]:
    """
    Main entry point: system + user → validated JSON dict.

    Pipeline:
        1. Cache lookup (skip if bypass_cache).
        2. Budget check.
        3. LLM call (with retries).
        4. Strip reasoning, parse JSON.
        5. If JSON fails: one repair call.
        6. Budget record; cache write; trace event.

    Args:
        system: System prompt string.
        user: User prompt string.
        prompt_version: Version constant from ``prompts.PROMPT_VERSIONS``.
        model_id: Override model; defaults to ``NEBIUS_MODEL_ID`` env var.
        client: Injected client (for tests).  Built from env if None.
        budget: Per-job budget tracker.  If None, budget limits are skipped.
        stage: Human-readable stage name for trace/budget messages.
        cache_dir: Override cache directory path.
        bypass_cache: If True, never read or write the cache.
        json_mode: If True, pass ``response_format=json_object``.  Defaults
            to the ``SPECTRAIL_JSON_MODE`` env var.
        max_tokens: Max completion tokens cap.
        trace_events: List to append trace dicts to (optional).

    Returns:
        Parsed JSON dict.

    Raises:
        LLMBudgetError: Budget exhausted before the call.
        LLMAuthError: Bad credentials.
        LLMRateLimitError: Rate limit after retries.
        LLMServiceError: 5xx / timeout after retries.
        LLMResponseError: Could not parse JSON even after one repair call.
    """
    effective_model = model_id or os.environ.get("NEBIUS_MODEL_ID", "")
    if not effective_model:
        raise LLMError("NEBIUS_MODEL_ID is not set")

    if json_mode is None:
        json_mode = os.environ.get("SPECTRAIL_JSON_MODE", "0") == "1"

    # Build full prompt for cache key (system + "\n---\n" + user)
    full_prompt = system + "\n---\n" + user
    cache_key = cache_key_for(effective_model, prompt_version, full_prompt)

    def _emit_trace(event_type: str, **kwargs) -> None:
        if trace_events is not None:
            trace_events.append({"type": event_type, "stage": stage, **kwargs})

    # 1. Cache lookup
    cached = cache_get(
        model_id=effective_model,
        prompt_version=prompt_version,
        prompt=full_prompt,
        cache_dir=cache_dir,
        bypass=bypass_cache,
    )
    if cached is not None:
        _emit_trace("llm_call", cache_hit=True, prompt_version=prompt_version, cache_key=cache_key[:12])
        if budget is not None:
            budget.record_call(cache_hit=True)
        return cached

    # 2. Budget pre-check removed - now done in _call_with_retries on first attempt only
    # This avoids double-reservation and ensures atomic check-and-reserve

    # 3. Build client if not injected
    if client is None:
        client = make_client()

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

    # 4. Call with retries
    t0 = time.monotonic()
    content, tokens_in, tokens_out = _call_with_retries(
        client=client,
        model_id=effective_model,
        messages=messages,
        max_tokens=max_tokens,
        json_mode=json_mode,
        budget=budget,
        stage=stage,
    )
    latency = time.monotonic() - t0

    # 5. Strip reasoning blocks and parse JSON
    content_stripped = strip_reasoning(content)
    parsed, parse_error = _try_parse_json(content_stripped)

    if parsed is None:
        # 5a. One repair call
        _emit_trace("llm_repair", reason=parse_error, stage=stage)
        parsed = _repair_call(
            client=client,
            model_id=effective_model,
            original_content=content_stripped,
            parse_error=parse_error or "invalid JSON",
            json_mode=json_mode,
            budget=budget,
            stage=stage,
            trace_events=trace_events,
        )

    # 6. Budget record + cache write
    if budget is not None:
        budget.record_call(tokens_in=tokens_in, tokens_out=tokens_out)

    if not bypass_cache:
        cache_put(
            model_id=effective_model,
            prompt_version=prompt_version,
            prompt=full_prompt,
            response=parsed,
            cache_dir=cache_dir,
        )

    _emit_trace(
        "llm_call",
        cache_hit=False,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_s=round(latency, 3),
        prompt_version=prompt_version,
        cache_key=cache_key[:12],
    )
    return parsed


# ---------------------------------------------------------------------------
# JSON parsing helpers
# ---------------------------------------------------------------------------

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _try_parse_json(text: str) -> tuple[Optional[dict], Optional[str]]:
    """
    Try to parse text as JSON dict.

    Returns ``(parsed_dict, None)`` on success, ``(None, error_message)`` on failure.
    Attempts a fallback regex extraction if the text has preamble.
    """
    text = text.strip()
    try:
        result = json.loads(text)
        if isinstance(result, dict):
            return result, None
        return None, f"Expected JSON object, got {type(result).__name__}"
    except json.JSONDecodeError:
        pass

    # Fallback: extract the first {...} block
    m = _JSON_RE.search(text)
    if m:
        try:
            result = json.loads(m.group(0))
            if isinstance(result, dict):
                return result, None
        except json.JSONDecodeError:
            pass

    return None, f"Could not parse JSON from response (first 200 chars): {text[:200]!r}"


def _repair_call(
    client: OpenAI,
    model_id: str,
    original_content: str,
    parse_error: str,
    json_mode: bool,
    budget: Optional[Budget],
    stage: str,
    trace_events: Optional[list],
) -> dict[str, Any]:
    """
    One bounded repair call: present the malformed output + error back to the model.

    Raises ``LLMResponseError`` if repair also fails.
    """
    repair_user = (
        "Your previous response could not be parsed as JSON.\n"
        f"Parse error: {parse_error[:300]}\n\n"
        "Previous response (first 800 chars):\n"
        f"{original_content[:800]}\n\n"
        "Return ONLY a valid JSON object matching the required schema.  "
        "No markdown, no code fences, no explanation."
    )
    repair_system = "You are a JSON repair assistant.  Output only valid JSON."

    try:
        raw, ti, to = _call_with_retries(
            client=client,
            model_id=model_id,
            messages=[
                {"role": "system", "content": repair_system},
                {"role": "user", "content": repair_user},
            ],
            max_tokens=MAX_REPAIR_TOKENS,
            json_mode=json_mode,
            budget=budget,
            stage=f"{stage}:repair",
        )
    except LLMError as exc:
        raise LLMResponseError(
            f"Repair call failed: {exc}"
        ) from exc

    if budget is not None:
        budget.record_call(tokens_in=ti, tokens_out=to)

    if trace_events is not None:
        trace_events.append({"type": "llm_repair_call", "stage": stage, "tokens_in": ti})

    repaired, err = _try_parse_json(strip_reasoning(raw))
    if repaired is None:
        raise LLMResponseError(
            f"Repair call also returned invalid JSON. Error: {err}"
        )
    return repaired
