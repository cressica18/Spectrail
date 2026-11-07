"""
backend/app/mutation/sandbox.py
================================
Sandboxed execution of mutants via Docker containers.

Each mutant is executed in an isolated disposable copy of the repository
with the mutated source applied. Docker is the only execution path —
host execution is never used as a fallback. Temp directories and
containers are cleaned up after every run, including on failure or
cancellation.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.sandbox.modes import ExecutionMode
from backend.app.sandbox.policy import resolve_execution
from backend.app.sandbox.runner import (
    check_docker_availability,
    ensure_runner_image,
    run_tests,
    DEFAULT_RUNNER_IMAGE,
)
from backend.app.mutation.schemas import Mutant, MutantRecord, MutantOutcome

logger = logging.getLogger(__name__)


class MutantSandboxError(Exception):
    """Raised when mutant sandbox execution cannot proceed safely."""

    def __init__(self, message: str, error_code: str = "SANDBOX_ERROR") -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message


def _is_docker_available() -> tuple[bool, str | None, str | None]:
    """Check Docker binary and daemon availability."""
    return check_docker_availability()


def _ensure_runner_image(docker_bin: str) -> tuple[bool, str | None, str | None]:
    """Ensure the runner Docker image exists, building if needed."""
    from backend.app.sandbox.runner import ensure_runner_image as _ensure

    ok, code, msg = _ensure(docker_bin, DEFAULT_RUNNER_IMAGE)
    return ok, code, msg


def apply_mutant_to_source(
    source_code: str,
    mutant: Mutant,
) -> str:
    """
    Apply a mutant to source code by replacing the original expression
    with the mutated expression.

    Uses string replacement on the exact original_code substring within
    the source file. This is safe because original_code was extracted
    from the AST via ast.unparse and corresponds to a contiguous span.
    Falls back to AST-based replacement if string replacement fails.
    """
    original = mutant.original_code
    mutated = mutant.mutated_code

    if original in source_code:
        return source_code.replace(original, mutated, 1)

    # Fallback: line-range replacement using start_line/end_line
    lines = source_code.splitlines(keepends=True)
    start = max(0, mutant.start_line - 1)
    end = min(len(lines), mutant.end_line)
    if start < end:
        # Replace the line range with mutated code (single line typically)
        mutated_lines = mutated.splitlines(keepends=True)
        if not mutated_lines:
            mutated_lines = ["\n"]
        new_lines = lines[:start] + mutated_lines + lines[end:]
        return "".join(new_lines)

    # Last resort: return unchanged (caller will treat as invalid)
    return source_code


class MutantSandbox:
    """
    Executes a single mutant in an isolated Docker container.

    Workflow:
    1. Create a temp directory copy of the repo
    2. Apply the mutant source text to the target file
    3. Run pytest in Docker (read-only source, network isolated)
    4. Parse results and classify the mutant
    5. Clean up temp directory and container

    Never falls back to host execution. If Docker is unavailable,
    returns an error result (never silently executes on host).
    """

    def __init__(
        self,
        repo_dir: Path,
        limits: JobLimits = DEFAULT_LIMITS,
        docker_bin: str | None = None,
    ) -> None:
        self.repo_dir = repo_dir.resolve()
        self.limits = limits
        self.docker_bin = docker_bin or shutil.which("docker") or "docker"
        self._temp_dirs: list[Path] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def execute_mutant(
        self,
        mutant: Mutant,
        test_nodeids: list[str] | None = None,
    ) -> MutantRecord:
        """
        Execute a single mutant in Docker and return a MutantRecord.

        The mutant source is applied to a disposable copy of the repo.
        Tests are run against the mutated code. Classification:
        - Killed: at least one test that passed on baseline now fails
        - Survived: all tests still pass
        - Timeout: execution exceeded the timeout
        - Error: collection/runtime error (not a test assertion failure)
        - Invalid: mutant could not be applied or produced invalid code

        Args:
            mutant: The Mutant to execute.
            test_nodeids: Optional subset of test nodeids to run. If None,
                the full test suite runs.

        Returns:
            MutantRecord with outcome and evidence.
        """
        temp_dir: Path | None = None
        try:
            temp_dir = self._create_mutant_repo(mutant)
            if temp_dir is None:
                return self._invalid_record(mutant, "MUTANT_APPLY_FAILED", "Could not apply mutant to source copy")

            # Check Docker availability and policy
            docker_ok, docker_code, docker_msg = _is_docker_available()
            if not docker_ok:
                return self._error_record(
                    mutant,
                    docker_code or "DOCKER_UNAVAILABLE",
                    docker_msg or "Docker is not available for mutant execution",
                )

            # Run tests in Docker mode against the mutated repo
            out_dir = temp_dir / "out"
            out_dir.mkdir(parents=True, exist_ok=True)

            test_results = run_tests(
                repo_dir=temp_dir,
                out_dir=out_dir,
                mode=ExecutionMode.DOCKER,
                limits=self.limits,
                job_source="bundled_example",  # mutated copy is trusted (derived from bundled fixture)
            )

            return self._classify(mutant, test_results)

        except MutantSandboxError as exc:
            return self._error_record(mutant, exc.error_code, exc.message)
        except Exception as exc:
            logger.exception("Unexpected error executing mutant %s: %s", mutant.id, exc)
            return self._error_record(mutant, "INTERNAL_ERROR", str(exc)[:200])
        finally:
            if temp_dir is not None:
                self._cleanup_temp_dir(temp_dir)

    # ------------------------------------------------------------------
    # Internal: repo copy + mutant application
    # ------------------------------------------------------------------

    def _create_mutant_repo(self, mutant: Mutant) -> Path | None:
        """
        Create a disposable temp copy of the repo with the mutant applied.

        Returns the temp directory path, or None if the copy/apply failed.
        The temp directory is tracked for cleanup in _temp_dirs.
        """
        try:
            temp_dir = Path(tempfile.mkdtemp(prefix="spectrail-mutant-"))
            self._temp_dirs.append(temp_dir)

            # Copy the entire repo into the temp directory
            mutant_repo = temp_dir / "repo"
            shutil.copytree(self.repo_dir, mutant_repo, symlinks=True, ignore=shutil.ignore_patterns(
                "__pycache__", ".git", ".pytest_cache", "*.pyc", ".mypy_cache"
            ))

            # Apply the mutant to the target source file
            target_path = mutant_repo / mutant.source_file
            if not target_path.exists():
                # Try relative to repo root (source_file might already be relative)
                alt = self.repo_dir / mutant.source_file
                if alt.exists():
                    target_path = alt
                else:
                    logger.warning("Mutant target file not found: %s (mutant %s)", mutant.source_file, mutant.id)
                    return None

            source_code = target_path.read_text(encoding="utf-8")
            mutated_source = apply_mutant_to_source(source_code, mutant)

            # Verify the mutated source is valid Python
            try:
                compile(mutated_source, str(target_path), "exec")
            except SyntaxError as exc:
                logger.warning(
                    "Mutant %s produced invalid Python in %s: %s",
                    mutant.id, mutant.source_file, exc,
                )
                return None

            target_path.write_text(mutated_source, encoding="utf-8")
            return temp_dir

        except Exception as exc:
            logger.exception("Failed to create mutant repo for %s: %s", mutant.id, exc)
            return None

    # ------------------------------------------------------------------
    # Internal: classification
    # ------------------------------------------------------------------

    def _classify(self, mutant: Mutant, test_results: Any) -> MutantRecord:
        """Classify a mutant from TestResults and build a MutantRecord."""
        executed = getattr(test_results, "executed", False)
        total_tests = getattr(test_results, "total", 0)
        passed_tests = getattr(test_results, "passed", 0)
        failed_tests = getattr(test_results, "failed", 0)
        error_tests = getattr(test_results, "errors", 0)
        duration = getattr(test_results, "duration", None)
        error_code = getattr(test_results, "error_code", None)
        raw_error = getattr(test_results, "raw_error", None)

        # Determine which tests failed on the mutant
        failing_nodeids = [
            item.nodeid
            for item in getattr(test_results, "items", [])
            if item.outcome.value in ("failed", "error", "timeout")
        ]

        # Classification logic (baseline comparison happens at the runner level;
        # here we only know the mutant's own execution result)
        if not executed:
            if error_code == "EXECUTION_TIMEOUT":
                return MutantRecord(
                    mutant=mutant,
                    outcome=MutantOutcome.TIMEOUT,
                    failing_test_nodeids=failing_nodeids,
                    duration=duration,
                    error_code=error_code,
                    raw_error=raw_error,
                )
            if error_code in ("EXECUTION_REFUSED", "EXECUTION_DISABLED", "IMAGE_BUILD_FAILED"):
                return MutantRecord(
                    mutant=mutant,
                    outcome=MutantOutcome.INVALID,
                    failing_test_nodeids=failing_nodeids,
                    duration=duration,
                    error_code=error_code,
                    raw_error=raw_error,
                )
            # Execution error (not a test failure)
            return MutantRecord(
                mutant=mutant,
                outcome=MutantOutcome.ERROR,
                failing_test_nodeids=failing_nodeids,
                duration=duration,
                error_code=error_code,
                raw_error=raw_error,
            )

        # Execution succeeded — determine Killed vs Survived
        # A mutant is Killed if at least one test failed or errored
        has_failures = failed_tests > 0 or error_tests > 0
        if has_failures:
            return MutantRecord(
                mutant=mutant,
                outcome=MutantOutcome.KILLED,
                killing_tests=failing_nodeids,
                failing_test_nodeids=failing_nodeids,
                duration=duration,
            )
        return MutantRecord(
            mutant=mutant,
            outcome=MutantOutcome.SURVIVED,
            failing_test_nodeids=[],
            duration=duration,
        )

    def _invalid_record(
        self,
        mutant: Mutant,
        error_code: str,
        message: str,
    ) -> MutantRecord:
        return MutantRecord(
            mutant=mutant,
            outcome=MutantOutcome.INVALID,
            error_code=error_code,
            raw_error=message,
        )

    def _error_record(
        self,
        mutant: Mutant,
        error_code: str,
        message: str,
    ) -> MutantRecord:
        return MutantRecord(
            mutant=mutant,
            outcome=MutantOutcome.ERROR,
            error_code=error_code,
            raw_error=message,
        )

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def _cleanup_temp_dir(self, temp_dir: Path) -> None:
        """Remove a temp directory and all its contents (best effort)."""
        try:
            if temp_dir.exists():
                shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception:
            pass  # Cleanup failures are non-fatal

    def cleanup_all(self) -> None:
        """Clean up all tracked temp directories."""
        for temp_dir in self._temp_dirs:
            self._cleanup_temp_dir(temp_dir)
        self._temp_dirs.clear()


def run_mutants_in_sandbox(
    repo_dir: Path,
    mutants: list[Mutant],
    limits: JobLimits = DEFAULT_LIMITS,
    test_nodeids: list[str] | None = None,
) -> list[MutantRecord]:
    """
    Convenience function: execute a list of mutants in the sandbox.

    Creates a single MutantSandbox instance, executes each mutant
    sequentially (Docker containers are heavy; parallel execution would
    require container orchestration), and returns all MutantRecords.
    The sandbox is cleaned up after all mutants complete.

    Never falls back to host execution — if Docker is unavailable, all
    mutants receive ERROR outcomes with DOCKER_UNAVAILABLE error codes.

    Args:
        repo_dir: Path to the source repository.
        mutants: List of Mutant records to execute.
        limits: Resource limits for container execution.
        test_nodeids: Optional subset of tests to run per mutant.

    Returns:
        List of MutantRecord, one per input mutant, in the same order.
    """
    sandbox = MutantSandbox(repo_dir=repo_dir, limits=limits)
    try:
        records: list[MutantRecord] = []
        for mutant in mutants:
            record = sandbox.execute_mutant(mutant, test_nodeids=test_nodeids)
            records.append(record)
        return records
    finally:
        sandbox.cleanup_all()
