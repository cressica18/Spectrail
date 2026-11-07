"""
backend/app/llm/cache.py
========================
SHA-256 disk cache for multi-provider LLM responses (Gemini + Groq).

Key: sha256(model_id + prompt_version + rendered_prompt)
Value: the raw JSON response dict stored as a .json file under data/cache/.

Design rules:
  - Prompt versions are versioned constants in prompts.py; bumping the version
    invalidates all cache entries for that prompt automatically.
  - The key never contains the API key or any secret.
  - Cache is bypassable with bypass=True (used for live eval --no-cache).
  - Errors reading/writing the cache are logged and silently ignored so a
    corrupted cache never blocks inference.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

_DEFAULT_CACHE_DIR = Path(os.environ.get("SPECTRAIL_CACHE_DIR", "data/cache"))


def _cache_key(model_id: str, prompt_version: str, prompt: str) -> str:
    """Return a hex SHA-256 of the three inputs concatenated with null bytes."""
    raw = "\x00".join([model_id, prompt_version, prompt]).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def cache_get(
    model_id: str,
    prompt_version: str,
    prompt: str,
    cache_dir: Path | None = None,
    bypass: bool = False,
) -> Optional[dict[str, Any]]:
    """
    Return the cached response dict, or None on a miss / bypass / error.

    Args:
        model_id: The model identifier (or provider:model).
        prompt_version: Version string from ``prompts.PROMPT_VERSIONS``.
        prompt: The fully rendered prompt string.
        cache_dir: Override the cache directory (used in tests).
        bypass: If True, always return None (treat as a miss).
    """
    if bypass:
        return None
    cache_dir = (cache_dir or _DEFAULT_CACHE_DIR).resolve()
    key = _cache_key(model_id, prompt_version, prompt)
    cache_file = cache_dir / f"{key}.json"
    if not cache_file.exists():
        return None
    try:
        return json.loads(cache_file.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Cache read error for key %s: %s", key[:12], exc)
        return None


def cache_put(
    model_id: str,
    prompt_version: str,
    prompt: str,
    response: dict[str, Any],
    cache_dir: Path | None = None,
) -> None:
    """
    Write response to the cache.

    Silently ignores write errors (e.g. read-only filesystem in tests).
    """
    cache_dir = (cache_dir or _DEFAULT_CACHE_DIR).resolve()
    key = _cache_key(model_id, prompt_version, prompt)
    tmp_file: Optional[Path] = None
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{key}.json"
        tmp_file = cache_dir / f".{key}.{os.getpid()}.tmp"
        tmp_file.write_text(json.dumps(response, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_file, cache_file)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Cache write error for key %s: %s", key[:12], exc)
        if tmp_file is not None and tmp_file.exists():
            try:
                tmp_file.unlink()
            except Exception:
                pass


def cache_key_for(model_id: str, prompt_version: str, prompt: str) -> str:
    """Expose the key computation for tracing / dedup without hitting disk."""
    return _cache_key(model_id, prompt_version, prompt)
