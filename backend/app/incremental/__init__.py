"""
backend/app/incremental/__init__.py
=====================================
SpecTrail Phase 9: Incremental Verification subsystem.

Detects repository changes via Git diffs (with safe fallback), performs
dependency impact analysis using AST call graphs and traceability, and
selectively re-evaluates only affected components while caching results
with content hashes and dependency fingerprints.

Never reuses stale cache entries; falls back to full analysis when
correctness cannot be guaranteed. Results are equivalent to fresh
full analysis for identical repository state and specification.
"""

from __future__ import annotations

from backend.app.incremental.schemas import (
    ChangeType,
    FileChange,
    ChangeSet,
    ImpactAnalysis,
    CacheEntry,
    IncrementalResult,
    CacheStats,
)
from backend.app.incremental.detector import ChangeDetector, detect_changes
from backend.app.incremental.impact import ImpactAnalyzer, analyze_impact
from backend.app.incremental.cache import IncrementalCache, cache_key_for
from backend.app.incremental.runner import run_incremental_verification, IncrementalVerificationError

__all__ = [
    "ChangeType",
    "FileChange",
    "ChangeSet",
    "ImpactAnalysis",
    "CacheEntry",
    "IncrementalResult",
    "CacheStats",
    "ChangeDetector",
    "detect_changes",
    "ImpactAnalyzer",
    "analyze_impact",
    "IncrementalCache",
    "cache_key_for",
    "run_incremental_verification",
    "IncrementalVerificationError",
]
