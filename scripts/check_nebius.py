#!/usr/bin/env python3
"""
scripts/check_nebius.py
=======================
Nebius Token Factory smoke test.

Usage:
    python scripts/check_nebius.py              # /models + 50-token completion
    python scripts/check_nebius.py --json       # + tests response_format JSON mode
    python scripts/check_nebius.py --tools      # + records tool-calling capability
    python scripts/check_nebius.py --embeddings # + tests embeddings endpoint

SECURITY:
  - Never prints the API key (only length).
  - Reads from environment / .env file only.
  - At most: 1 call baseline + 1 per flag (--json, --tools, --embeddings).
  - Exits non-zero on any failure.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any

# ---------------------------------------------------------------------------
# Load .env *before* importing openai so the env vars are present.
# ---------------------------------------------------------------------------
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv optional for CLI; env vars must be set manually then.

try:
    from openai import OpenAI
    import openai as _openai_module
except ImportError as exc:  # pragma: no cover
    sys.exit(f"openai package not installed: {exc}")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"
SMOKE_PROMPT = "Say: hello"
MAX_TOKENS_SMOKE = 50


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _redact(value: str) -> str:
    """Return a safe display string that never exposes the key value."""
    if not value:
        return "(empty)"
    return f"set ({len(value)} chars)"


def _check_required_vars() -> dict[str, str]:
    """Collect required env vars; exit with a useful message if any are missing."""
    required = {
        "NEBIUS_API_KEY": os.environ.get("NEBIUS_API_KEY", ""),
        "NEBIUS_BASE_URL": os.environ.get("NEBIUS_BASE_URL", DEFAULT_BASE_URL),
        "NEBIUS_MODEL_ID": os.environ.get("NEBIUS_MODEL_ID", ""),
    }
    missing = [k for k, v in required.items() if not v]
    if missing:
        print("ERROR: Missing required environment variables:")
        for m in missing:
            print(f"  {m} — set in .env or export it (never paste the value here)")
        sys.exit(1)
    return required


def _make_client(base_url: str, api_key: str) -> OpenAI:
    return OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=60.0,
        max_retries=0,  # we handle retries manually for smoke; keep it simple
    )


def _map_error(exc: Exception) -> str:
    """Classify common Nebius / OpenAI SDK errors into a human-readable label."""
    import httpx

    status = getattr(exc, "status_code", None)
    err_type = type(exc).__name__

    if isinstance(exc, _openai_module.AuthenticationError):
        msg = f"401/403 AuthenticationError — check NEBIUS_API_KEY and NEBIUS_BASE_URL"
    elif isinstance(exc, _openai_module.NotFoundError):
        msg = f"404 NotFoundError — model ID not found; compare against /models list"
    elif isinstance(exc, _openai_module.RateLimitError):
        msg = f"429 RateLimitError — rate limit hit; retry later"
    elif isinstance(exc, _openai_module.APIStatusError):
        msg = f"HTTP {status} {err_type}"
    elif isinstance(exc, _openai_module.APIConnectionError):
        msg = f"Connection error — check NEBIUS_BASE_URL and network: {exc}"
    elif isinstance(exc, _openai_module.APITimeoutError):
        msg = f"Timeout — endpoint did not respond within 60 s"
    else:
        msg = f"{err_type}: {exc}"

    raw_key = os.environ.get("NEBIUS_API_KEY", "")
    if raw_key and len(raw_key) > 5 and raw_key in msg:
        msg = msg.replace(raw_key, "[REDACTED_API_KEY]")
    return msg


# ---------------------------------------------------------------------------
# Smoke-test steps
# ---------------------------------------------------------------------------

def step_models(client: OpenAI, model_id: str) -> dict[str, Any]:
    """GET /models — verify the model ID is listed."""
    print("\n[1] GET /models ...")
    t0 = time.monotonic()
    try:
        models_page = client.models.list()
    except Exception as exc:
        return {"ok": False, "error": _map_error(exc)}
    elapsed = time.monotonic() - t0

    model_ids = [m.id for m in models_page.data]
    found = model_id in model_ids
    print(f"    Listed {len(model_ids)} model(s) in {elapsed:.2f}s")
    if not found:
        print(f"    WARNING: '{model_id}' NOT found in the list.")
        print(f"    Available (sample): {model_ids[:10]}")
    else:
        print(f"    OK — '{model_id}' found.")
    return {"ok": found, "count": len(model_ids), "latency_s": round(elapsed, 3),
            "sample_ids": model_ids[:10]}


def step_completion(client: OpenAI, model_id: str) -> dict[str, Any]:
    """Single 50-token completion — check status, latency, and usage."""
    print("\n[2] POST /chat/completions (50-token smoke) ...")
    t0 = time.monotonic()
    try:
        resp = client.chat.completions.create(
            model=model_id,
            messages=[{"role": "user", "content": SMOKE_PROMPT}],
            max_tokens=MAX_TOKENS_SMOKE,
            temperature=0,
        )
    except Exception as exc:
        return {"ok": False, "error": _map_error(exc)}
    elapsed = time.monotonic() - t0

    content = resp.choices[0].message.content or ""
    # Strip reasoning blocks (<think>...</think> or separate reasoning field)
    clean = _strip_reasoning(content)

    usage = resp.usage
    print(f"    Status: OK  |  Latency: {elapsed:.2f}s")
    print(f"    Tokens in: {usage.prompt_tokens}  out: {usage.completion_tokens}")
    print(f"    Reply: {clean[:120]!r}")

    return {
        "ok": True,
        "latency_s": round(elapsed, 3),
        "tokens_in": usage.prompt_tokens,
        "tokens_out": usage.completion_tokens,
        "reply_excerpt": clean[:120],
    }


def _strip_reasoning(text: str) -> str:
    """Remove <think>...</think> blocks from model output."""
    import re
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def step_json_mode(client: OpenAI, model_id: str) -> dict[str, Any]:
    """Test response_format={type: json_object} — required for structured output."""
    print("\n[--json] Testing JSON mode ...")
    prompt = 'Return a JSON object with key "status" and value "ok". Output JSON only.'
    t0 = time.monotonic()
    try:
        resp = client.chat.completions.create(
            model=model_id,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=60,
            temperature=0,
            response_format={"type": "json_object"},
        )
    except Exception as exc:
        err = _map_error(exc)
        print(f"    FAILED: {err}")
        return {"ok": False, "supported": False, "error": err}
    elapsed = time.monotonic() - t0

    raw = resp.choices[0].message.content or ""
    try:
        parsed = json.loads(_strip_reasoning(raw))
        valid_json = True
    except json.JSONDecodeError:
        parsed = {}
        valid_json = False

    supported = valid_json and "status" in parsed
    print(f"    response_format=json_object: {'SUPPORTED' if supported else 'NOT HONOURED'}")
    print(f"    Raw: {raw[:200]!r}  |  Latency: {elapsed:.2f}s")
    return {
        "ok": True,
        "supported": supported,
        "valid_json": valid_json,
        "latency_s": round(elapsed, 3),
        "raw_excerpt": raw[:200],
    }


def step_tools(client: OpenAI, model_id: str) -> dict[str, Any]:
    """Diagnostic: does the model accept a tools array? Result recorded for README only."""
    print("\n[--tools] Testing tool-calling (diagnostic, result for README only) ...")
    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_status",
                "description": "Return system status.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        }
    ]
    t0 = time.monotonic()
    try:
        resp = client.chat.completions.create(
            model=model_id,
            messages=[{"role": "user", "content": "Call get_status."}],
            tools=tools,  # type: ignore[arg-type]
            tool_choice="auto",
            max_tokens=60,
            temperature=0,
        )
    except Exception as exc:
        err = _map_error(exc)
        print(f"    FAILED: {err}")
        return {"ok": False, "supported": False, "error": err}
    elapsed = time.monotonic() - t0

    choice = resp.choices[0]
    called = choice.finish_reason == "tool_calls" and bool(
        getattr(choice.message, "tool_calls", None)
    )
    print(f"    Tool calling: {'SUPPORTED (model called the tool)' if called else 'NOT INVOKED'}")
    print(f"    finish_reason: {choice.finish_reason}  |  Latency: {elapsed:.2f}s")
    return {
        "ok": True,
        "supported": called,
        "finish_reason": choice.finish_reason,
        "latency_s": round(elapsed, 3),
    }


def step_embeddings(client: OpenAI) -> dict[str, Any]:
    """Test /embeddings endpoint with NEBIUS_EMBEDDING_MODEL_ID."""
    emb_model = os.environ.get("NEBIUS_EMBEDDING_MODEL_ID", "")
    if not emb_model:
        print("\n[--embeddings] NEBIUS_EMBEDDING_MODEL_ID not set — skipping.")
        return {"ok": False, "error": "NEBIUS_EMBEDDING_MODEL_ID not set"}
    print(f"\n[--embeddings] Testing embeddings with model '{emb_model}' ...")
    t0 = time.monotonic()
    try:
        resp = client.embeddings.create(
            model=emb_model,
            input=["hello world"],
        )
    except Exception as exc:
        err = _map_error(exc)
        print(f"    FAILED: {err}")
        return {"ok": False, "model": emb_model, "error": err}
    elapsed = time.monotonic() - t0

    vec = resp.data[0].embedding
    print(f"    OK — dimension: {len(vec)}  |  Latency: {elapsed:.2f}s")
    print(f"    Usage: {resp.usage}")
    return {
        "ok": True,
        "model": emb_model,
        "dimension": len(vec),
        "latency_s": round(elapsed, 3),
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Nebius API smoke test for SpecTrail",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--json", dest="json_mode", action="store_true",
                        help="Test response_format=json_object")
    parser.add_argument("--tools", action="store_true",
                        help="Test tool-calling (diagnostic; result for README only)")
    parser.add_argument("--embeddings", action="store_true",
                        help="Test embeddings endpoint (requires NEBIUS_EMBEDDING_MODEL_ID)")
    args = parser.parse_args(argv)

    # ── Collect and display env (never print the key value) ──────────────────
    env = _check_required_vars()
    print("=== SpecTrail — Nebius smoke test ===")
    print(f"  NEBIUS_API_KEY  : {_redact(env['NEBIUS_API_KEY'])}")
    print(f"  NEBIUS_BASE_URL : {env['NEBIUS_BASE_URL']}")
    print(f"  NEBIUS_MODEL_ID : {env['NEBIUS_MODEL_ID']}")

    client = _make_client(env["NEBIUS_BASE_URL"], env["NEBIUS_API_KEY"])
    results: dict[str, Any] = {}

    # ── Step 1: /models ───────────────────────────────────────────────────────
    results["models"] = step_models(client, env["NEBIUS_MODEL_ID"])

    # ── Step 2: completion ────────────────────────────────────────────────────
    results["completion"] = step_completion(client, env["NEBIUS_MODEL_ID"])
    if not results["completion"]["ok"]:
        print(f"\nFATAL: completion failed — {results['completion']['error']}")
        _write_notes(env, results)
        return 1

    # ── Optional steps ────────────────────────────────────────────────────────
    if args.json_mode:
        results["json_mode"] = step_json_mode(client, env["NEBIUS_MODEL_ID"])

    if args.tools:
        results["tools"] = step_tools(client, env["NEBIUS_MODEL_ID"])

    if args.embeddings:
        results["embeddings"] = step_embeddings(client)

    # ── Summary ───────────────────────────────────────────────────────────────
    print("\n=== Summary ===")
    all_ok = all(v.get("ok", False) for v in results.values())
    for step, res in results.items():
        status = "OK" if res.get("ok") else "FAIL"
        detail = ""
        if step == "models":
            detail = f"model found: {res.get('ok')}, count: {res.get('count')}"
        elif step == "completion":
            detail = (f"latency={res.get('latency_s')}s, "
                      f"in={res.get('tokens_in')}, out={res.get('tokens_out')}")
        elif step == "json_mode":
            detail = f"supported={res.get('supported')}"
        elif step == "tools":
            detail = f"supported={res.get('supported')}"
        elif step == "embeddings":
            detail = f"dim={res.get('dimension')}"
        print(f"  {step:20s}: {status}  {detail}")

    _write_notes(env, results)
    print("\ndocs/NEBIUS_NOTES.md updated.")
    return 0 if all_ok else 1


def _write_notes(env: dict[str, str], results: dict[str, Any]) -> None:
    """Write results to docs/NEBIUS_NOTES.md (no secrets).

    The path is resolved relative to the current working directory so that
    test isolation via monkeypatch.chdir() redirects output correctly.
    """
    import datetime

    notes_path = os.path.join(os.getcwd(), "docs", "NEBIUS_NOTES.md")

    ts = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    lines = [
        "# NEBIUS_NOTES.md — Smoke Test Results",
        "",
        f"*Last run: {ts} UTC*",
        "",
        "## Configuration (no secret values)",
        "",
        f"| Key | Value |",
        f"|---|---|",
        f"| NEBIUS_BASE_URL | `{env.get('NEBIUS_BASE_URL', '?')}` |",
        f"| NEBIUS_MODEL_ID | `{env.get('NEBIUS_MODEL_ID', '?')}` |",
        f"| API key | {_redact(env.get('NEBIUS_API_KEY', ''))} |",
        "",
        "## Results",
        "",
        "```json",
        json.dumps(results, indent=2),
        "```",
        "",
        "## Notes",
        "",
    ]

    comp = results.get("completion", {})
    jm = results.get("json_mode", {})
    tools_res = results.get("tools", {})
    emb = results.get("embeddings", {})

    if comp.get("ok"):
        lines.append(
            f"- Completion: latency {comp.get('latency_s')}s, "
            f"in={comp.get('tokens_in')} out={comp.get('tokens_out')} tokens"
        )
    if jm:
        if jm.get("supported"):
            lines.append("- `response_format=json_object` **is honoured** → use it for structured output.")
        else:
            lines.append(
                "- `response_format=json_object` **is NOT reliably honoured** → "
                "use instruction-only JSON prompting with one repair call."
            )
    if tools_res:
        if tools_res.get("supported"):
            lines.append("- Tool calling: model invoked the function (recorded; SpecTrail does not use native tool calling).")
        else:
            lines.append("- Tool calling: model did not invoke the function (using JSON evidence-request protocol instead).")
    if emb.get("ok"):
        lines.append(
            f"- Embeddings: model=`{emb.get('model')}`, "
            f"dimension={emb.get('dimension')}, latency={emb.get('latency_s')}s. "
            "**Note: this is a non-NVIDIA model. Disclosed in README.**"
        )
    elif emb:
        lines.append(f"- Embeddings: {emb.get('error', 'failed')}")

    os.makedirs(os.path.dirname(notes_path), exist_ok=True)
    with open(notes_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
