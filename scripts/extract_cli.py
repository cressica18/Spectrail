#!/usr/bin/env python3
"""
scripts/extract_cli.py
========================
Small CLI for a live extraction smoke test on a requirements document.

Usage:
    python scripts/extract_cli.py examples/orders_api/requirements.md

Environment variables (loaded from .env):
    GEMINI_API_KEY
    GEMINI_MODEL (default: gemini-2.5-flash)
    GEMINI_BASE_URL (optional)

SECURITY: never prints the API key; reads only from environment / .env.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Allow running from repo root without installing the package
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from backend.app.graph.nodes.extract import extract_requirements, ExtractionError
from backend.app.llm.budget import Budget


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print("Usage: python scripts/extract_cli.py <requirements.md> [--no-cache]")
        return 1

    req_path = Path(args[0])
    bypass_cache = "--no-cache" in args

    if not req_path.exists():
        print(f"File not found: {req_path}")
        return 1

    doc = req_path.read_text(encoding="utf-8")
    print(f"Document: {req_path} ({len(doc)} chars)")
    print(f"Model: {os.environ.get('GEMINI_MODEL', 'gemini-2.5-flash')}")
    print(f"Cache: {'bypassed' if bypass_cache else 'enabled'}")
    print("-" * 60)

    budget = Budget()
    trace_events: list = []

    try:
        reqs = extract_requirements(
            doc,
            budget=budget,
            bypass_cache=bypass_cache,
            trace_events=trace_events,
        )
    except ExtractionError as exc:
        print(f"ERROR: {exc}")
        return 1

    print(f"\nExtracted {len(reqs)} requirement(s):\n")
    for req in reqs:
        blocked = " [AMBIGUITY_BLOCKED]" if req.ambiguity_blocked else ""
        print(f"  {req.id}: {req.title}{blocked}")
        for cond in req.conditions:
            print(f"    {cond.id}: {cond.description}")
            print(f"           source_phrase: {cond.source_phrase!r}")

    print(f"\nBudget used: calls={budget.calls}, tokens_in={budget.tokens_in}, tokens_out={budget.tokens_out}")

    cache_hits = sum(1 for e in trace_events if e.get("type") == "llm_call" and e.get("cache_hit"))
    cache_misses = sum(1 for e in trace_events if e.get("type") == "llm_call" and not e.get("cache_hit"))
    print(f"Cache: {cache_hits} hits, {cache_misses} misses")
    return 0


if __name__ == "__main__":
    sys.exit(main())
