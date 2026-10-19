"""
backend/app/limits.py
=====================
Strict resource and security limits for SpecTrail repository ingestion,
extraction, and test sandbox execution.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class JobLimits(BaseModel):
    # Archive upload & extraction limits
    max_upload_size_bytes: int = Field(default=5 * 1024 * 1024, description="Max 5 MB compressed archive")
    max_extracted_size_bytes: int = Field(default=15 * 1024 * 1024, description="Max 15 MB uncompressed")
    max_files: int = Field(default=300, description="Max 300 total files in archive")
    max_file_size_bytes: int = Field(default=256 * 1024, description="Max 256 KB per individual file")
    max_nesting_depth: int = Field(default=10, description="Max 10 directory levels")
    allowed_extensions: set[str] = Field(
        default_factory=lambda: {".py", ".md", ".txt", ".toml", ".cfg", ".ini", ".json"},
        description="Allowed file extensions in uploaded archives",
    )
    max_requirements_size_bytes: int = Field(default=1024 * 1024, description="Max 1 MB requirements file")

    # Execution limits
    test_timeout_seconds: float = Field(default=15.0, description="Max execution time per pytest suite")
    max_job_duration_seconds: float = Field(default=60.0, description="Max wall-clock job duration")
    docker_memory_limit: str = Field(default="512m", description="Container memory limit")
    docker_cpus: str = Field(default="1", description="Container CPU count")
    docker_pids_limit: int = Field(default=128, description="Max process threads in container")
    max_results_size_bytes: int = Field(default=1024 * 1024, description="Max 1 MB for results.json")


DEFAULT_LIMITS = JobLimits()
