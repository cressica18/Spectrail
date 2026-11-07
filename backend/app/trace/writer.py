"""
backend/app/trace/writer.py
============================
Append-only trace event writer.

Writes one JSON line per event to ``data/jobs/<job_id>/trace.jsonl``.
Every event includes a UTC timestamp and the stage name.
The file is created on first write and flushed immediately so partial
runs still produce readable traces.

This module is intentionally pure: no FastAPI, no schemas dependency, just
``Path`` and ``json``.  Import it freely from nodes, the client, or tests.
"""

from __future__ import annotations

import json
import time
import datetime
from pathlib import Path
from typing import Any, Optional


import os

_SENSITIVE_KEY_NAMES = {
    "api_key", "secret", "admin_secret", "upload_code", "authorization",
    "password", "token", "ownership_hmac", "hmac_secret", "private_key"
}


def _get_known_secrets() -> set[str]:
    """Retrieve known environment secret values with length >= 4 for string masking."""
    secrets = set()
    for env_var in (
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "NEBIUS_API_KEY",
        "SPECTRAIL_UPLOAD_CODE",
        "SPECTRAIL_ADMIN_SECRET",
        "SPECTRAIL_OWNERSHIP_HMAC_SECRET",
    ):
        val = os.environ.get(env_var, "").strip()
        if val and len(val) >= 4:
            secrets.add(val)
    return secrets


def _redact_value(val: Any, secret_strings: set[str]) -> Any:
    if isinstance(val, str):
        for s in secret_strings:
            if s in val:
                val = val.replace(s, "[REDACTED]")
        return val
    elif isinstance(val, dict):
        return {
            k: (
                "[REDACTED]"
                if any(sk in k.lower() for sk in _SENSITIVE_KEY_NAMES)
                else _redact_value(v, secret_strings)
            )
            for k, v in val.items()
        }
    elif isinstance(val, list):
        return [_redact_value(x, secret_strings) for x in val]
    return val


def redact_trace_record(record: dict[str, Any]) -> dict[str, Any]:
    """Redact sensitive fields and secret strings from a trace record."""
    secret_strings = _get_known_secrets()
    return _redact_value(record, secret_strings)


class TraceWriter:
    """
    Writes trace events to ``<job_dir>/trace.jsonl``.

    Instantiate once per job; pass the ``events`` list from the in-memory
    store to ``from_events`` for backward compatibility, or use the writer
    directly in graph nodes.
    """

    def __init__(self, job_dir: Path) -> None:
        self._path = job_dir / "trace.jsonl"
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event_type: str, stage: str = "", **kwargs: Any) -> None:
        """
        Append a structured event to trace.jsonl.

        All kwargs are included as top-level fields in the JSON line.
        The key ``type``, ``stage`` and ``ts`` are always present.
        Sensitive values and secrets are automatically redacted.
        """
        raw_record: dict[str, Any] = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": event_type,
            "stage": stage,
            **kwargs,
        }
        record = redact_trace_record(raw_record)
        try:
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            # Non-fatal: trace write failure never blocks the pipeline
            pass

    def read_events(self) -> list[dict[str, Any]]:
        """Read all events back from disk (for tests / API)."""
        if not self._path.exists():
            return []
        events: list[dict[str, Any]] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return events


def emit_to_list(
    events: list[dict[str, Any]],
    event_type: str,
    stage: str = "",
    **kwargs: Any,
) -> None:
    """
    Append a trace event to an in-memory list (e.g. JOBS_STORE trace list).

    Used by pipeline.py and tests that don't have a full job directory.
    Sensitive values and secrets are automatically redacted.
    """
    raw_record: dict[str, Any] = {
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": event_type,
        "stage": stage,
        **kwargs,
    }
    record = redact_trace_record(raw_record)
    events.append(record)
