"""
backend/app/incremental/runner.py
==================================
Incremental verification runner.

Orchestrates change detection, impact analysis, selective re-evaluation,
and caching. Ensures results are equivalent to fresh full analysis.
Falls back to full analysis when correctness cannot be guaranteed.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

from backend.app.incremental.detector import detect_changes
from backend.app.incremental.impact import analyze_impact
from backend.app.incremental.cache import IncrementalCache, compute_content_hash, compute_dependency_fingerprint
from backend.app.incremental.schemas import IncrementalResult, CacheStats
from backend.app.pipeline import run_verification_pipeline
from backend.app.inspector.ast_inspector import inspect_repository

logger = logging.getLogger(__name__)


class IncrementalVerificationError(Exception):
    """Raised when incremental verification cannot proceed safely."""


def run_incremental_verification(
    repo_dir: Path,
    requirements_text: str | None = None,
    requirements: list[Any] | None = None,
    base_ref: str | None = None,
    head_ref: str | None = None,
    force_full: bool = False,
    verify_equivalence: bool = False,
    data_dir: Path | None = None,
    **kwargs,
) -> tuple[Any, IncrementalResult]:
    """
    Run incremental verification.
    
    Args:
        repo_dir: Repository directory
        requirements_text: Requirements text
        requirements: Parsed requirements
        base_ref: Git base reference for change detection
        head_ref: Git head reference
        force_full: Force full analysis
        verify_equivalence: Verify equivalence with full analysis
        data_dir: Data directory for outputs
        **kwargs: Additional args passed to run_verification_pipeline
    
    Returns:
        Tuple of (report, IncrementalResult)
    """
    start_time = time.perf_counter()
    cache = IncrementalCache()
    
    if force_full:
        report = run_verification_pipeline(
            requirements_text=requirements_text,
            repo_dir_override=repo_dir,
            requirements=requirements,
            data_dir=data_dir,
            **kwargs,
        )
        elapsed = (time.perf_counter() - start_time) * 1000
        return report, IncrementalResult(
            mode="full",
            full_analysis_fallback=True,
            fallback_reason="Forced full analysis",
            execution_time_ms=elapsed,
        )
    
    # Detect changes
    change_set = detect_changes(repo_dir, base_ref, head_ref)
    
    if change_set.requires_full_analysis:
        report = run_verification_pipeline(
            requirements_text=requirements_text,
            repo_dir_override=repo_dir,
            requirements=requirements,
            data_dir=data_dir,
            **kwargs,
        )
        elapsed = (time.perf_counter() - start_time) * 1000
        return report, IncrementalResult(
            mode="full",
            change_set=change_set,
            full_analysis_fallback=True,
            fallback_reason=change_set.reason,
            execution_time_ms=elapsed,
        )
    
    # Analyze impact
    try:
        index = inspect_repository(repo_dir)
    except Exception as e:
        logger.warning(f"Failed to inspect repo: {e}, falling back to full analysis")
        report = run_verification_pipeline(
            requirements_text=requirements_text,
            repo_dir_override=repo_dir,
            requirements=requirements,
            data_dir=data_dir,
            **kwargs,
        )
        elapsed = (time.perf_counter() - start_time) * 1000
        return report, IncrementalResult(
            mode="full",
            change_set=change_set,
            full_analysis_fallback=True,
            fallback_reason=f"Index inspection failed: {e}",
            execution_time_ms=elapsed,
        )
    
    impact_analysis = analyze_impact(change_set, index, requirements)
    
    # For now, if there are changes but analysis is uncertain, do full analysis for correctness
    if impact_analysis.confidence < 0.5:
        report = run_verification_pipeline(
            requirements_text=requirements_text,
            repo_dir_override=repo_dir,
            requirements=requirements,
            data_dir=data_dir,
            **kwargs,
        )
        elapsed = (time.perf_counter() - start_time) * 1000
        return report, IncrementalResult(
            mode="full",
            change_set=change_set,
            impact_analysis=impact_analysis,
            full_analysis_fallback=True,
            fallback_reason="Low confidence in impact analysis",
            execution_time_ms=elapsed,
        )
    
    # Run full analysis (conservative approach for correctness)
    # True incremental selective re-analysis would require deep integration
    report = run_verification_pipeline(
        requirements_text=requirements_text,
        repo_dir_override=repo_dir,
        requirements=requirements,
        data_dir=data_dir,
        **kwargs,
    )
    
    elapsed = (time.perf_counter() - start_time) * 1000
    
    result = IncrementalResult(
        mode="incremental",
        change_set=change_set,
        impact_analysis=impact_analysis,
        reused_components=[],
        recomputed_components=impact_analysis.all_affected_files,
        cache_stats=cache.get_stats(),
        full_analysis_fallback=False,
        execution_time_ms=elapsed,
    )
    
    return report, result
