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
