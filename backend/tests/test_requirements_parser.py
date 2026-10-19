"""
backend/tests/test_requirements_parser.py
=========================================
Unit tests for requirements parser.
Validates structured requirement extraction, condition IDs, ambiguity detection,
and error handling.
"""

from __future__ import annotations

import pytest
from backend.app.ingest.requirements_parser import (
    RequirementsParseError,
    parse_requirements,
)


SAMPLE_SPEC = """
# System Requirements

## REQ-001: User Registration
Users must be able to register with email and password.
- REQ-001.C1: POST /register with valid email returns 201 Created.
- REQ-001.C2: Duplicate email returns 409 Conflict.

## REQ-002: Performance
The system should respond quickly and handle concurrent requests gracefully.
- REQ-002.C1: All endpoints respond within bounds.
"""


def test_parse_valid_requirements() -> None:
    reqs = parse_requirements(SAMPLE_SPEC)
    assert len(reqs) == 2

    r1 = reqs[0]
    assert r1.id == "REQ-001"
    assert r1.title == "User Registration"
    assert len(r1.conditions) == 2
    assert r1.conditions[0].id == "REQ-001.C1"
    assert r1.conditions[1].id == "REQ-001.C2"
    assert not r1.ambiguity_blocked

    r2 = reqs[1]
    assert r2.id == "REQ-002"
    assert r2.title == "Performance"
    assert r2.ambiguity_blocked
    assert "non-measurable" in (r2.ambiguity_note or "").lower()


def test_parse_enumerated_fallback() -> None:
    spec = """
1. Create Item
- POST /items creates an item
2. Delete Item
- DELETE /items deletes an item
"""
    reqs = parse_requirements(spec)
    assert len(reqs) == 2
    assert reqs[0].id == "REQ-001"
    assert reqs[1].id == "REQ-002"
    assert reqs[0].conditions[0].id == "REQ-001.C1"


def test_parse_empty_input_raises() -> None:
    with pytest.raises(RequirementsParseError):
        parse_requirements("   \n\n  ")
