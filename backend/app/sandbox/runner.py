"""
backend/app/sandbox/runner.py
=============================
Isolated test runner supporting Docker containers and secure trusted-only fallback.
Enforces fixed pytest commands, bounded timeouts, network isolation, and secret scrubbing.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from backend.app.ingest.extractor import canonical_tree_hash
from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.sandbox.modes import ExecutionMode
from backend.app.schemas import (
    TestOutcome,
    TestResultItem,
    TestResults,
)


def parse_results_json(raw_data: dict[str, Any], exec_mode: str) -> TestResults:
    """Parse output from spectrail_plugin.py results.json into typed TestResults."""
    items: list[TestResultItem] = []
    for r in raw_data.get("items", []):
        outcome_str = r.get("outcome", "error").lower()
        try:
            outcome = TestOutcome(outcome_str)
        except ValueError:
            outcome = TestOutcome.ERROR

        items.append(
            TestResultItem(
                nodeid=r.get("nodeid", ""),
                outcome=outcome,
                phase=r.get("phase", "call"),
                exc_type=r.get("exc_type"),
                is_assertion_failure=bool(r.get("is_assertion_failure", False)),
                failing_file=r.get("failing_file"),
                failing_line=r.get("failing_line"),
                message_tail=r.get("message_tail"),
                duration=float(r.get("duration", 0.0)),
            )
        )

    return TestResults(
        executed=bool(raw_data.get("executed", True)),
        exec_mode=exec_mode,
        total=raw_data.get("total", len(items)),
        passed=raw_data.get("passed", sum(1 for i in items if i.outcome == TestOutcome.PASSED)),
        failed=raw_data.get("failed", sum(1 for i in items if i.outcome == TestOutcome.FAILED)),
        errors=raw_data.get("errors", sum(1 for i in items if i.outcome in (TestOutcome.ERROR, TestOutcome.TIMEOUT))),
        skipped=raw_data.get("skipped", sum(1 for i in items if i.outcome == TestOutcome.SKIPPED)),
        items=items,
        collection_errors=raw_data.get("collection_errors", []),
    )


def run_tests(
    repo_dir: Path,
    out_dir: Path,
    mode: ExecutionMode,
    trusted_hashes: set[str] | None = None,
    limits: JobLimits = DEFAULT_LIMITS,
) -> TestResults:
    """Run pytest suite under the specified execution mode and return structured results."""
    repo_dir = repo_dir.resolve()
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    results_file = out_dir / "results.json"

    # ── Disabled Mode ────────────────────────────────────────────────────────
    if mode == ExecutionMode.DISABLED:
        return TestResults(
            executed=False,
            exec_mode="disabled",
            raw_error="Execution is disabled by configuration (SPECTRAIL_EXEC_MODE=disabled)",
        )

    # ── Trusted Only Mode ───────────────────────────────────────────────────
    if mode == ExecutionMode.TRUSTED_ONLY:
        current_hash = canonical_tree_hash(repo_dir)
        allowed_hashes = set(trusted_hashes or [])

        # Default trusted hash: bundled orders_api fixture and eval cases
        bundled_fixture_path = Path(__file__).resolve().parents[3] / "examples" / "orders_api"
        if bundled_fixture_path.exists():
            allowed_hashes.add(canonical_tree_hash(bundled_fixture_path))

        eval_cases_dir = Path(__file__).resolve().parents[3] / "eval" / "cases"
        if eval_cases_dir.exists():
            for c_dir in eval_cases_dir.iterdir():
                repo_sub = c_dir / "repo"
                if repo_sub.is_dir():
                    allowed_hashes.add(canonical_tree_hash(repo_sub))

        if current_hash not in allowed_hashes:
            return TestResults(
                executed=False,
                exec_mode="trusted_only",
                raw_error=(
                    f"Execution refused: repository hash '{current_hash[:12]}' is not in the trusted allowlist. "
                    "In trusted_only mode, arbitrary uploaded code is not executed on host."
                ),
            )

        # Execute on host in an isolated environment without host secrets
        clean_env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "SPECTRAIL_RESULTS_PATH": str(results_file),
            # Do NOT include PYTHONPATH with project directories - only the plugin is needed
            # The plugin is installed in the runner image / via pip in trusted mode
        }

        # Fixed pytest command
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "spectrail_plugin",
            "-p",
            "no:cacheprovider",
            "--continue-on-collection-errors",
            "-q",
            "--tb=short",
            str(repo_dir),
        ]

        try:
            subprocess.run(
                cmd,
                cwd=str(repo_dir),
                env=clean_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=limits.test_timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            return TestResults(
                executed=True,
                exec_mode="trusted_only",
                errors=1,
                raw_error=f"Test suite timed out after {limits.test_timeout_seconds} seconds",
            )
        except Exception as exc:
            return TestResults(
                executed=False,
                exec_mode="trusted_only",
                raw_error=f"Failed to launch test runner: {exc}",
            )

        if results_file.exists():
            if results_file.stat().st_size > limits.max_results_size_bytes:
                return TestResults(
                    executed=False,
                    exec_mode="trusted_only",
                    raw_error=f"results.json exceeds maximum allowed size ({results_file.stat().st_size} > {limits.max_results_size_bytes} bytes)",
                )
            try:
                with open(results_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return parse_results_json(data, exec_mode="trusted_only")
            except Exception as exc:
                return TestResults(
                    executed=False,
                    exec_mode="trusted_only",
                    raw_error=f"Corrupt results.json: {exc}",
                )

        return TestResults(
            executed=False,
            exec_mode="trusted_only",
            raw_error="Test runner finished but results.json was not created",
        )

    # ── Docker Mode ──────────────────────────────────────────────────────────
    if mode == ExecutionMode.DOCKER:
        docker_bin = shutil.which("docker")
        if not docker_bin:
            return TestResults(
                executed=False,
                exec_mode="docker",
                raw_error="Docker executable not found on host",
            )

        # Verify Docker daemon is reachable
        try:
            subprocess.run(
                [docker_bin, "info"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3.0,
                check=True,
            )
        except subprocess.CalledProcessError:
            return TestResults(
                executed=False,
                exec_mode="docker",
                raw_error="Docker daemon not reachable",
            )
        except subprocess.TimeoutExpired:
            return TestResults(
                executed=False,
                exec_mode="docker",
                raw_error="Docker daemon did not respond in time",
            )

        # Fixed container command with strict confinement
        # Note: The runner image has a 15s pytest timeout; we add a small buffer
        container_timeout = int(limits.test_timeout_seconds) + 10
        docker_cmd = [
            docker_bin,
            "run",
            "--rm",
            "--network", "none",
            "--read-only",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--pids-limit", str(limits.docker_pids_limit),
            "--memory", limits.docker_memory_limit,
            "--cpus", limits.docker_cpus,
            "--user", "10001",
            "--tmpfs", "/work:rw,size=64m,uid=10001,gid=10001",
            "--tmpfs", "/tmp:rw,size=16m,uid=10001,gid=10001",
            "--tmpfs", "/out:rw,size=16m,uid=10001,gid=10001",
            "-v", f"{repo_dir}:/src:ro",
            "spectrail-runner:py312",
        ]

        try:
            subprocess.run(
                docker_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=container_timeout,
            )
        except subprocess.TimeoutExpired:
            return TestResults(
                executed=True,
                exec_mode="docker",
                errors=1,
                raw_error=f"Container execution timed out after {container_timeout}s",
            )
        except Exception as exc:
            return TestResults(
                executed=False,
                exec_mode="docker",
                raw_error=f"Failed to execute Docker container: {exc}",
            )

        if results_file.exists():
            if results_file.stat().st_size > limits.max_results_size_bytes:
                return TestResults(
                    executed=False,
                    exec_mode="docker",
                    raw_error=f"results.json exceeds maximum allowed size ({results_file.stat().st_size} > {limits.max_results_size_bytes} bytes)",
                )
            try:
                with open(results_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return parse_results_json(data, exec_mode="docker")
            except Exception as exc:
                return TestResults(
                    executed=False,
                    exec_mode="docker",
                    raw_error=f"Corrupt results.json from container: {exc}",
                )

        return TestResults(
            executed=False,
            exec_mode="docker",
            raw_error="Container finished but results.json was not produced",
        )

    return TestResults(executed=False, exec_mode="unknown", raw_error=f"Unknown execution mode: {mode}")
