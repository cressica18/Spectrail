"""
backend/tests/conftest.py
=========================
Pytest fixtures shared across the SpecTrail backend test suite.

Ensures test isolation by resetting mutable module-level state that would
otherwise leak between tests (rate limiter counters, in-memory job store,
etc.).
"""

from __future__ import annotations

import os
from collections import defaultdict
from threading import Lock

import pytest

from backend.app.api import routes as _routes_module


@pytest.fixture(autouse=True)
def _reset_upload_rate_limiter():
    """Reset the in-memory upload rate limiter before every test.

    The rate limiter stores per-client request timestamps in a module-level
    defaultdict. Without this fixture, tests that submit uploads accumulate
    timestamps across the session and eventually trigger HTTP 429 for
    unrelated tests (the "rate-limit isolation failure").
    """
    _routes_module._upload_request_times = defaultdict(list)
    yield
    _routes_module._upload_request_times = defaultdict(list)


@pytest.fixture(autouse=True)
def _clear_jobs_store():
    """Clear the in-memory job store before every test.

    ``JOBS_STORE`` is module-level in pipeline.py. Without this fixture,
    completed jobs from earlier tests remain visible to later tests.
    """
    from backend.app.pipeline import JOBS_STORE

    JOBS_STORE.clear()
    yield
    JOBS_STORE.clear()


@pytest.fixture(autouse=True)
def _clear_llm_env(request):
    """Clear LLM provider environment variables before every test.

    ``backend.app.main`` calls ``load_dotenv()`` at import time, which loads
    ``.env`` into ``os.environ``. Without this fixture, the live provider client
    is instantiated during tests that import ``main.py``, causing LLM extraction
    to be attempted instead of parser fallback. Tests that need live credentials
    set them explicitly via ``monkeypatch.setenv`` or ``patch.dict``.

    Live integration tests (test_llm_live_integration.py) load their own
    ``.env`` at module level and are excluded from clearing.
    """
    # Live integration tests manage their own credentials via .env loading
    if request.node.path.name == "test_llm_live_integration.py":
        yield
        return

    # Save existing values so we can restore them after the test
    saved = {}
    keys_to_clear = (
        "GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_BASE_URL",
        "GROQ_API_KEY", "GROQ_MODEL", "GROQ_BASE_URL",
        "LLM_EXTRACTION_PROVIDER", "LLM_INVESTIGATION_PROVIDER",
        "NEBIUS_API_KEY", "NEBIUS_MODEL_ID", "NEBIUS_BASE_URL",
    )
    for key in keys_to_clear:
        saved[key] = os.environ.pop(key, None)
    yield
    # Restore original values (or ensure they remain cleared)
    for key, val in saved.items():
        if val is not None:
            os.environ[key] = val
        else:
            os.environ.pop(key, None)
