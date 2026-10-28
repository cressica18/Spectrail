"""
backend/app/sandbox/policy.py
=============================
Execution security policy for SpecTrail jobs.
Enforces that uploaded code is never executed under hosted demo profile,
and fails closed when safe isolation cannot be guaranteed.
"""

from __future__ import annotations

import os
import logging
from typing import Optional

from backend.app.sandbox.modes import ExecutionMode
from backend.app.schemas import JobSource

logger = logging.getLogger(__name__)


def get_deployment_profile() -> str:
    """Return the active deployment profile.

    Defaults to 'hosted_demo' whenever SPECTRAIL_PRODUCTION is set or
    SPECTRAIL_DEPLOYMENT_PROFILE is explicitly 'hosted_demo'.
    """
    profile = os.environ.get("SPECTRAIL_DEPLOYMENT_PROFILE", "").strip().lower()
    if profile:
        return profile
    if os.environ.get("SPECTRAIL_PRODUCTION", "").strip().lower() in ("1", "true", "yes"):
        return "hosted_demo"
    return "development"


def resolve_execution(
    source: JobSource | str,
    configured_mode: ExecutionMode | str,
    profile: Optional[str] = None,
) -> tuple[ExecutionMode, Optional[str]]:
    """
    Resolve effective execution mode and refusal reason based on job source,
    configured mode, and deployment profile.

    Rules:
    1. 'hosted_demo' profile:
       - USER_UPLOAD => forced DISABLED. Subprocess/Docker is NEVER invoked.
       - BUNDLED_EXAMPLE => TRUSTED_ONLY (unless configured_mode is DISABLED).
    2. Other profiles (local development / Option C):
       - USER_UPLOAD => DOCKER only if configured_mode == DOCKER.
         If configured_mode != DOCKER, fails closed to DISABLED with clear message.
       - BUNDLED_EXAMPLE => configured_mode.
    """
    active_profile = profile or get_deployment_profile()
    src = JobSource(source) if isinstance(source, str) else source
    cfg_mode = ExecutionMode(configured_mode) if isinstance(configured_mode, str) else configured_mode

    if active_profile == "hosted_demo":
        if src == JobSource.USER_UPLOAD:
            return (
                ExecutionMode.DISABLED,
                "Uploaded code and tests were not executed in this hosted demo; verdicts requiring runtime evidence are Unverified.",
            )
        else:
            if cfg_mode == ExecutionMode.DISABLED:
                return ExecutionMode.DISABLED, "Execution is disabled by configuration (SPECTRAIL_EXEC_MODE=disabled)"
            return ExecutionMode.TRUSTED_ONLY, None

    # If globally disabled by config, always honor DISABLED
    if cfg_mode == ExecutionMode.DISABLED:
        return ExecutionMode.DISABLED, "Execution is disabled by configuration (SPECTRAIL_EXEC_MODE=disabled)"

    # Development / Option C profile
    if src == JobSource.USER_UPLOAD:
        if cfg_mode == ExecutionMode.DOCKER:
            return ExecutionMode.DOCKER, None
        return (
            ExecutionMode.DISABLED,
            f"Execution refused: uploaded code is not executed in '{cfg_mode.value}' mode outside Docker isolation.",
        )

    # Bundled example in development
    return cfg_mode, None
