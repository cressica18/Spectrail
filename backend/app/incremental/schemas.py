"""
backend/app/incremental/schemas.py
===================================
Pydantic v2 schemas for Phase 9 Incremental Verification.

Models cover change detection, dependency impact analysis, caching,
and incremental execution results with provenance tracking.
"""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class ChangeType(str, Enum):
    """Type of file change detected."""

    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"
    RENAMED = "renamed"
    UNKNOWN = "unknown"


class FileChange(BaseModel):
    """A single file change detected in the repository."""

    path: str = Field(..., description="Relative path of the changed file")
    change_type: ChangeType = Field(..., description="Type of change")
    old_path: str | None = Field(default=None, description="Original path for renamed files")
    content_hash: str | None = Field(default=None, description="SHA-256 hash of current file content")
    old_content_hash: str | None = Field(default=None, description="SHA-256 hash of previous file content")
    symbols_changed: list[str] = Field(default_factory=list, description="Qualnames of symbols that changed in this file")


class ChangeSet(BaseModel):
    """Collection of all changes detected between two repository states."""

    base_ref: str | None = Field(default=None, description="Git base reference (commit/branch) or None for full analysis")
    head_ref: str | None = Field(default=None, description="Git head reference or None")
    changes: list[FileChange] = Field(default_factory=list)
    has_git_history: bool = Field(default=False, description="Whether Git history is available")
    requires_full_analysis: bool = Field(default=False, description="True if safe fallback to full analysis is needed")
    reason: str | None = Field(default=None, description="Reason for full analysis fallback if applicable")


class ImpactAnalysis(BaseModel):
    """Result of dependency impact analysis."""

    directly_affected_files: list[str] = Field(default_factory=list)
    indirectly_affected_files: list[str] = Field(default_factory=list)
    all_affected_files: list[str] = Field(default_factory=list)
    affected_requirements: list[str] = Field(default_factory=list)
    affected_conditions: list[str] = Field(default_factory=list)
    affected_tests: list[str] = Field(default_factory=list)
    affected_symbols: list[str] = Field(default_factory=list)
    invalidated_evidence: list[str] = Field(default_factory=list)
    traversal_depth: int = Field(default=0, description="Max depth of dependency traversal")
    bounded_traversal: bool = Field(default=True, description="Whether traversal was bounded")
    selection_reason: str = Field(default="", description="Explanation of why components were selected")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Confidence in impact analysis (1.0 = certain)")


class CacheEntry(BaseModel):
    """A cached result entry with provenance and validation metadata."""

    key: str = Field(..., description="Cache key (content hash + dependency fingerprint)")
    content_hash: str = Field(..., description="Hash of the analyzed content")
    dependency_fingerprint: str = Field(..., description="Hash of dependencies")
    result_type: str = Field(..., description="Type of cached result")
    result_data: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(..., description="ISO timestamp of cache entry creation")
    last_validated: str | None = Field(default=None)
    valid: bool = Field(default=True)


class CacheStats(BaseModel):
    """Statistics about cache usage."""

    total_entries: int = 0
    hits: int = 0
    misses: int = 0
    invalidations: int = 0
    hit_rate: float = 0.0


class IncrementalResult(BaseModel):
    """Result of incremental verification execution."""

    mode: str = Field(default="incremental", description="'incremental' or 'full'")
    change_set: ChangeSet | None = None
    impact_analysis: ImpactAnalysis | None = None
    reused_components: list[str] = Field(default_factory=list)
    recomputed_components: list[str] = Field(default_factory=list)
    cache_stats: CacheStats = Field(default_factory=CacheStats)
    full_analysis_fallback: bool = Field(default=False)
    fallback_reason: str | None = None
    time_saved_ms: float | None = Field(default=None, description="Estimated time saved vs full analysis")
    execution_time_ms: float | None = None
    equivalence_verified: bool | None = Field(default=None, description="Whether equivalence with full analysis was verified")
    equivalence_details: dict[str, Any] | None = None
