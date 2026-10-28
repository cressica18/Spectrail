#!/usr/bin/env python3
"""
scripts/smoke_live.py
=====================
Owner-run live smoke test for SpecTrail verification with real Nebius Token Factory LLM calls.

SECURITY & INTEGRITY:
- Requires the explicit flag `--confirm-live` to execute. Without this flag, it exits immediately.
- Never prints or logs the API key or raw authorization headers (prints aggregates only).
- Runs the bundled example fixture (examples/orders_api) with live LLM extraction.
- Asserts:
    1. ai_usage.live_calls > 0
    2. ai_usage.fallback_used == False
    3. REQ-002 == Failed (intentional defect preserved)
    4. REQ-006 == Unverified (ambiguous clause)

Usage (manual run by project owner only):
    python scripts/smoke_live.py --confirm-live
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run live Nebius LLM smoke test on the bundled orders_api fixture."
    )
    parser.add_argument(
        "--confirm-live",
        action="store_true",
        default=False,
        help="Explicit confirmation to spend live API credits on Nebius Token Factory.",
    )
    args = parser.parse_args()

    if not args.confirm_live:
        print("REFUSED: scripts/smoke_live.py requires the explicit '--confirm-live' flag.")
        print("Usage: python scripts/smoke_live.py --confirm-live")
        sys.exit(1)

    api_key = os.environ.get("NEBIUS_API_KEY", "").strip()
    model_id = os.environ.get("NEBIUS_MODEL_ID", "").strip()

    if not api_key:
        print("ERROR: NEBIUS_API_KEY environment variable is not set.")
        sys.exit(1)
    if not model_id:
        print("ERROR: NEBIUS_MODEL_ID environment variable is not set.")
        sys.exit(1)

    print("=== SpecTrail Live Smoke Test ===")
    print(f"Model ID: {model_id}")
    print(f"API Key:  set ({len(api_key)} chars, redacted)")

    repo_root = Path(__file__).resolve().parents[1]
    fixture_dir = repo_root / "examples" / "orders_api"
    req_file = fixture_dir / "requirements.md"

    if not fixture_dir.exists() or not req_file.exists():
        print(f"ERROR: Bundled fixture not found at {fixture_dir}")
        sys.exit(1)

    requirements_text = req_file.read_text(encoding="utf-8")

    from backend.app.pipeline import run_verification_pipeline
    from backend.app.sandbox.modes import ExecutionMode
    from backend.app.schemas import JobSource, RequirementStatus

    print("\nRunning verification pipeline with live LLM extraction...")

    # Set SPECTRAIL_BYPASS_CACHE=1 to force live call for smoke test verification
    os.environ["SPECTRAIL_BYPASS_CACHE"] = "1"

    try:
        report = run_verification_pipeline(
            requirements_text=requirements_text,
            zip_bytes=None,
            repo_dir_override=fixture_dir,
            exec_mode=ExecutionMode.TRUSTED_ONLY,
            job_source=JobSource.BUNDLED_EXAMPLE,
        )
    except Exception as exc:
        print(f"ERROR: Pipeline run crashed: {exc}")
        sys.exit(1)

    ai = report.ai_usage
    summary = report.summary

    print("\n=== Verification Summary ===")
    print(f"Total Requirements: {summary.total_requirements}")
    print(f"Verified: {summary.verified_count}")
    print(f"Failed:   {summary.failed_count}")
    print(f"Unverified: {summary.unverified_count}")

    print("\n=== AI Usage Metrics (Aggregates) ===")
    print(f"Provider:          {ai.provider}")
    print(f"Model ID:          {ai.model_id}")
    print(f"Extraction Source: {ai.extraction_source}")
    print(f"Live Calls:        {ai.live_calls}")
    print(f"Cache Hits:        {ai.cache_hits}")
    print(f"Tokens In:         {ai.tokens_in}")
    print(f"Tokens Out:        {ai.tokens_out}")
    print(f"Fallback Used:     {ai.fallback_used}")

    req_map = {r.req_id: r for r in report.requirements}

    # Assertions
    failures: list[str] = []
    if ai.live_calls <= 0:
        failures.append(f"Assertion failed: ai_usage.live_calls ({ai.live_calls}) must be > 0")

    if ai.fallback_used:
        failures.append(f"Assertion failed: fallback_used is True (reasons: {ai.fallback_reasons})")

    req_002_status = req_map.get("REQ-002", None)
    if not req_002_status or req_002_status.status != RequirementStatus.FAILED:
        actual = req_002_status.status if req_002_status else "missing"
        failures.append(f"Assertion failed: REQ-002 must be Failed, got {actual}")

    req_006_status = req_map.get("REQ-006", None)
    if not req_006_status or req_006_status.status != RequirementStatus.UNVERIFIED:
        actual = req_006_status.status if req_006_status else "missing"
        failures.append(f"Assertion failed: REQ-006 must be Unverified, got {actual}")

    if failures:
        print("\nSMOKE TEST FAILED:")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)

    print("\nSUCCESS: All live smoke test assertions passed successfully!")
    sys.exit(0)


if __name__ == "__main__":
    main()
