"""
backend/tests/test_orders_api.py
================================
Validates the bundled example fixture (examples/orders_api) independent of SpecTrail.
Asserts:
- Correct directory structure and files exist.
- Canonical tree hash matches eval/cases/G01/repo.
- Pytest execution yields exactly 5 tests: 4 pass, 1 fail with AssertionError.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from backend.app.ingest.extractor import canonical_tree_hash

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API_DIR = REPO_ROOT / "examples" / "orders_api"
G01_REPO_DIR = REPO_ROOT / "eval" / "cases" / "G01" / "repo"


def test_bundled_example_structure() -> None:
    assert ORDERS_API_DIR.exists()
    assert (ORDERS_API_DIR / "app.py").is_file()
    assert (ORDERS_API_DIR / "tests" / "test_orders.py").is_file()
    assert (ORDERS_API_DIR / "requirements.md").is_file()
    assert (ORDERS_API_DIR / "EXPECTED.md").is_file()


def test_bundled_example_matches_g01() -> None:
    """Per plan (P8/P2): examples/orders_api and eval/cases/G01/repo have equal canonical tree hashes."""
    assert G01_REPO_DIR.exists()
    hash_example = canonical_tree_hash(ORDERS_API_DIR)
    hash_g01 = canonical_tree_hash(G01_REPO_DIR)
    assert hash_example == hash_g01


def test_orders_api_pytest_outcomes() -> None:
    """Running pytest on examples/orders_api/tests must yield exactly 5 tests: 4 pass, 1 fail."""
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "-q",
        "--tb=short",
        str(ORDERS_API_DIR / "tests"),
    ]
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(cmd, cwd=str(ORDERS_API_DIR), env=env, capture_output=True, text=True)

    # Pytest returns 1 when tests fail
    assert proc.returncode == 1

    combined_output = proc.stdout + proc.stderr
    assert "1 failed" in combined_output
    assert "4 passed" in combined_output
    assert "assert 200 == 400" in combined_output or "AssertionError" in combined_output
