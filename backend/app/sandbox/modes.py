"""
backend/app/sandbox/modes.py
============================
Execution mode management and verification.
Formalizes execution security boundaries:
- 'docker': Isolated container with no-network, read-only FS, and resource limits.
- 'trusted_only': Host subprocess execution permitted ONLY for verified bundled examples.
- 'disabled': Static-only inspection. No code execution.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from enum import Enum
from pathlib import Path


class ExecutionMode(str, Enum):
    DOCKER = "docker"
    TRUSTED_ONLY = "trusted_only"
    DISABLED = "disabled"


def is_docker_available() -> bool:
    """Check if the docker binary exists and the daemon is reachable."""
    from backend.app.sandbox.runner import check_docker_availability
    available, _, _ = check_docker_availability()
    return available


def get_configured_exec_mode() -> ExecutionMode:
    """Resolve active execution mode based on environment and system availability."""
    raw = os.environ.get("SPECTRAIL_EXEC_MODE", "").lower().strip()
    if raw == "docker":
        if is_docker_available():
            return ExecutionMode.DOCKER
        # Docker explicitly requested but unavailable — fail closed.
        # Return DOCKER so the runner produces a clear diagnostic instead of
        # silently falling back to host execution.
        return ExecutionMode.DOCKER
    elif raw == "trusted_only":
        return ExecutionMode.TRUSTED_ONLY
    elif raw == "disabled":
        return ExecutionMode.DISABLED

    # Default: fail closed to trusted_only (never auto-upgrade to docker)
    return ExecutionMode.TRUSTED_ONLY

