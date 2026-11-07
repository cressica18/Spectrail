"""
backend/app/sandbox/runner.py
=============================
Isolated test runner supporting Docker containers and secure trusted-only fallback.
Enforces fixed pytest commands, bounded timeouts, network isolation, output capping,
and host secret scrubbing.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from backend.app.ingest.extractor import canonical_tree_hash
from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.sandbox.modes import ExecutionMode
from backend.app.sandbox.policy import resolve_execution
from backend.app.schemas import (
    JobSource,
    TestOutcome,
    TestResultItem,
    TestResults,
)

logger = logging.getLogger(__name__)

DEFAULT_RUNNER_IMAGE = "spectrail-runner:py312"
MAX_CAPTURE_BYTES = 65536  # 64 KB cap for stdout / stderr capture


def check_docker_availability(docker_bin: str | None = None) -> tuple[bool, str | None, str | None]:
    """Check if the docker binary exists and the daemon is responsive.

    Returns:
        (is_available, error_code, error_message)
    """
    bin_path = docker_bin or shutil.which("docker")
    if not bin_path:
        return (
            False,
            "DOCKER_NOT_INSTALLED",
            "Docker executable not found on host. Install Docker Desktop or ensure 'docker' is in PATH.",
        )

    try:
        proc = subprocess.run(
            [bin_path, "info"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=3.0,
            check=True,
        )
        return True, None, None
    except subprocess.CalledProcessError as exc:
        err = exc.stderr.decode("utf-8", errors="replace").strip() if exc.stderr else "socket unreachable"
        return (
            False,
            "DAEMON_UNREACHABLE",
            f"Docker daemon is not running or unreachable: {err}",
        )
    except subprocess.TimeoutExpired:
        return (
            False,
            "DAEMON_TIMEOUT",
            "Docker daemon did not respond within 3.0s. Please ensure Docker Desktop is running.",
        )
    except Exception as exc:
        return (
            False,
            "DAEMON_UNREACHABLE",
            f"Failed to connect to Docker daemon: {exc}",
        )


def get_runner_dockerfile_dir() -> Path | None:
    """Locate the directory containing docker/runner/Dockerfile."""
    env_dir = os.environ.get("SPECTRAIL_RUNNER_DIR")
    if env_dir and Path(env_dir).is_dir() and (Path(env_dir) / "Dockerfile").exists():
        return Path(env_dir)
    repo_dir = Path(__file__).resolve().parents[3] / "docker" / "runner"
    if (repo_dir / "Dockerfile").exists():
        return repo_dir
    opt_dir = Path("/opt/spectrail/runner")
    if (opt_dir / "Dockerfile").exists():
        return opt_dir
    return None


def check_runner_image_exists(docker_bin: str, image_tag: str = DEFAULT_RUNNER_IMAGE) -> bool:
    """Check if the runner image exists locally in Docker."""
    try:
        proc = subprocess.run(
            [docker_bin, "image", "inspect", image_tag],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5.0,
        )
        return proc.returncode == 0
    except Exception:
        return False


def build_runner_image(
    docker_bin: str,
    image_tag: str = DEFAULT_RUNNER_IMAGE,
    timeout: int = 180,
) -> tuple[bool, str | None]:
    """Build the runner container image from docker/runner/Dockerfile."""
    runner_dir = get_runner_dockerfile_dir()
    if not runner_dir or not (runner_dir / "Dockerfile").exists():
        return False, "Runner Dockerfile not found. Expected at 'docker/runner/Dockerfile'."

    cmd = [
        docker_bin,
        "build",
        "-t",
        image_tag,
        "-f",
        str(runner_dir / "Dockerfile"),
        str(runner_dir),
    ]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
        if proc.returncode == 0:
            logger.info("Successfully built Docker runner image '%s'", image_tag)
            return True, None
        err = proc.stderr.decode("utf-8", errors="replace")[:600]
        return False, f"Failed to build Docker runner image '{image_tag}' (exit code {proc.returncode}): {err}"
    except subprocess.TimeoutExpired:
        return False, f"Docker build timed out after {timeout}s while building '{image_tag}'."
    except Exception as exc:
        return False, f"Unexpected error building runner image '{image_tag}': {exc}"


def ensure_runner_image(
    docker_bin: str,
    image_tag: str = DEFAULT_RUNNER_IMAGE,
    timeout: int = 180,
) -> tuple[bool, str | None, str | None]:
    """Ensure the runner image exists, building it if missing. Avoids rebuilds if already present.

    Returns:
        (success, error_code, error_message)
    """
    if check_runner_image_exists(docker_bin, image_tag):
        return True, None, None

    logger.info("Runner image '%s' not found locally. Initiating build...", image_tag)
    built, err = build_runner_image(docker_bin, image_tag, timeout=timeout)
    if built:
        return True, None, None
    return False, "IMAGE_BUILD_FAILED", err


def get_plugin_dir() -> Path | None:
    """Locate the directory containing spectrail_plugin.py."""
    env_dir = os.environ.get("SPECTRAIL_PLUGIN_DIR")
    if env_dir and Path(env_dir).is_dir() and (Path(env_dir) / "spectrail_plugin.py").exists():
        return Path(env_dir)
    opt_dir = Path("/opt/spectrail")
    if (opt_dir / "spectrail_plugin.py").exists():
        return opt_dir
    repo_dir = Path(__file__).resolve().parents[3] / "docker" / "runner"
    if (repo_dir / "spectrail_plugin.py").exists():
        return repo_dir
    return None


def parse_results_json(
    raw_data: dict[str, Any],
    exec_mode: str,
    exit_code: int | None = None,
    stdout: str | None = None,
    stderr: str | None = None,
    duration: float | None = None,
) -> TestResults:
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
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        duration=duration,
    )


def run_tests(
    repo_dir: Path,
    out_dir: Path,
    mode: ExecutionMode,
    trusted_hashes: set[str] | None = None,
    limits: JobLimits = DEFAULT_LIMITS,
    job_source: JobSource | str = JobSource.BUNDLED_EXAMPLE,
    profile: str | None = None,
) -> TestResults:
    """Run pytest suite under the specified execution mode and return structured results."""
    repo_dir = repo_dir.resolve()
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    results_file = out_dir / "results.json"

    # ── Policy Enforcement (Defense in Depth) ─────────────────────────────────
    effective_mode, refusal_reason = resolve_execution(
        source=job_source,
        configured_mode=mode,
        profile=profile,
    )
    if effective_mode == ExecutionMode.DISABLED:
        return TestResults(
            executed=False,
            exec_mode="disabled",
            error_code="EXECUTION_REFUSED",
            raw_error=refusal_reason or "Execution is disabled by security policy",
        )
    mode = effective_mode

    # ── Disabled Mode ────────────────────────────────────────────────────────
    if mode == ExecutionMode.DISABLED:
        return TestResults(
            executed=False,
            exec_mode="disabled",
            error_code="EXECUTION_DISABLED",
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
                error_code="EXECUTION_REFUSED",
                raw_error=(
                    f"Execution refused: repository hash '{current_hash[:12]}' is not in the trusted allowlist. "
                    "In trusted_only mode, arbitrary uploaded code is not executed on host."
                ),
            )

        plugin_dir = get_plugin_dir()

        clean_env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "SPECTRAIL_RESULTS_PATH": str(results_file),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        if plugin_dir:
            clean_env["PYTHONPATH"] = str(plugin_dir)

        # Assert no host secrets reach child environment
        secret_keys = (
            "GEMINI_API_KEY",
            "GROQ_API_KEY",
            "NEBIUS_API_KEY",
            "SPECTRAIL_UPLOAD_CODE",
            "SPECTRAIL_ADMIN_SECRET",
            "SPECTRAIL_OWNERSHIP_HMAC_SECRET",
        )
        assert not any(
            k.startswith(("GEMINI_", "GROQ_", "NEBIUS_")) or k in secret_keys
            for k in clean_env
        ), (
            "Secrets leaked to runner environment!"
        )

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

        popen_kwargs: dict[str, Any] = {
            "cwd": str(repo_dir),
            "env": clean_env,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
        }
        if hasattr(os, "setsid"):
            popen_kwargs["start_new_session"] = True

        t_start = time.perf_counter()
        try:
            proc = subprocess.Popen(cmd, **popen_kwargs)
            try:
                stdout_bytes, stderr_bytes = proc.communicate(timeout=limits.test_timeout_seconds)
            except subprocess.TimeoutExpired:
                if hasattr(os, "killpg"):
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except OSError:
                        pass
                else:
                    proc.kill()
                stdout_bytes, stderr_bytes = proc.communicate()
                duration = time.perf_counter() - t_start
                return TestResults(
                    executed=True,
                    exec_mode="trusted_only",
                    errors=1,
                    duration=round(duration, 4),
                    error_code="EXECUTION_TIMEOUT",
                    raw_error=f"Test suite timed out after {limits.test_timeout_seconds} seconds",
                )
        except Exception as exc:
            duration = time.perf_counter() - t_start
            return TestResults(
                executed=False,
                exec_mode="trusted_only",
                duration=round(duration, 4),
                error_code="RUNNER_LAUNCH_FAILED",
                raw_error=f"Failed to launch test runner: {exc}",
            )

        duration = time.perf_counter() - t_start
        stdout_str = (
            stdout_bytes.decode("utf-8", errors="replace")[:MAX_CAPTURE_BYTES]
            if isinstance(stdout_bytes, (bytes, bytearray))
            else (stdout_bytes[:MAX_CAPTURE_BYTES] if isinstance(stdout_bytes, str) else None)
        )
        stderr_str = (
            stderr_bytes.decode("utf-8", errors="replace")[:MAX_CAPTURE_BYTES]
            if isinstance(stderr_bytes, (bytes, bytearray))
            else (stderr_bytes[:MAX_CAPTURE_BYTES] if isinstance(stderr_bytes, str) else None)
        )
        exit_code = proc.returncode if isinstance(proc.returncode, int) else None

        if results_file.exists():
            file_size = results_file.stat().st_size
            if file_size > limits.max_results_size_bytes:
                return TestResults(
                    executed=False,
                    exec_mode="trusted_only",
                    exit_code=exit_code,
                    stdout=stdout_str,
                    stderr=stderr_str,
                    duration=round(duration, 4),
                    error_code="OUTPUT_LIMIT_EXCEEDED",
                    raw_error=f"results.json exceeds maximum allowed size ({file_size} > {limits.max_results_size_bytes} bytes)",
                )
            try:
                with open(results_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return parse_results_json(
                    data,
                    exec_mode="trusted_only",
                    exit_code=exit_code,
                    stdout=stdout_str,
                    stderr=stderr_str,
                    duration=round(duration, 4),
                )
            except Exception as exc:
                return TestResults(
                    executed=False,
                    exec_mode="trusted_only",
                    exit_code=exit_code,
                    stdout=stdout_str,
                    stderr=stderr_str,
                    duration=round(duration, 4),
                    error_code="RESULTS_CORRUPT",
                    raw_error=f"Corrupt results.json: {exc}",
                )

        return TestResults(
            executed=False,
            exec_mode="trusted_only",
            exit_code=exit_code,
            stdout=stdout_str,
            stderr=stderr_str,
            duration=round(duration, 4),
            error_code="CONTAINER_ERROR",
            raw_error="Test runner finished but results.json was not created",
        )

    # ── Docker Mode ──────────────────────────────────────────────────────────
    if mode == ExecutionMode.DOCKER:
        docker_bin = shutil.which("docker")
        is_avail, err_code, err_msg = check_docker_availability(docker_bin)
        if not is_avail:
            return TestResults(
                executed=False,
                exec_mode="docker",
                error_code=err_code,
                raw_error=err_msg,
            )

        # Ensure runner image exists or build it
        image_tag = DEFAULT_RUNNER_IMAGE
        img_ok, img_err_code, img_err_msg = ensure_runner_image(docker_bin, image_tag)
        if not img_ok:
            return TestResults(
                executed=False,
                exec_mode="docker",
                error_code=img_err_code,
                raw_error=img_err_msg,
            )

        # Unique container name for targeted lifecycle cleanup
        container_name = f"spectrail-run-{uuid.uuid4().hex[:12]}"
        container_timeout = int(limits.test_timeout_seconds) + 10

        # Confinement flags:
        # - Network: none (strict network isolation)
        # - Root FS: read-only root (/)
        # - Source: read-only volume (/src:ro)
        # - Ephemeral writable mounts: in-memory tmpfs (/work, /tmp), isolated out (/out:rw)
        # - Privileges: --cap-drop ALL, --security-opt no-new-privileges
        # - Non-root execution: user 10001 (spectrail)
        # - Limits: pids, memory, cpus
        # - Secrets: scrubbed environment, no Docker socket mount
        docker_cmd = [
            docker_bin,
            "run",
            "--name", container_name,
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
            "-v", f"{out_dir}:/out:rw",
            "-v", f"{repo_dir}:/src:ro",
            image_tag,
        ]

        clean_env = {
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", "/tmp"),
        }
        if "DOCKER_HOST" in os.environ:
            clean_env["DOCKER_HOST"] = os.environ["DOCKER_HOST"]

        # Assert no host secrets reach child environment
        assert not any(
            k.startswith(("GEMINI_", "GROQ_", "NEBIUS_", "SPECTRAIL_"))
            for k in clean_env
        ), (
            "Secrets leaked to Docker runner environment!"
        )

        t_start = time.perf_counter()
        try:
            proc = subprocess.run(
                docker_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=container_timeout,
                env=clean_env,
            )
        except subprocess.TimeoutExpired:
            # Kill and remove container explicitly
            subprocess.run(
                [docker_bin, "rm", "-f", container_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5.0,
            )
            duration = time.perf_counter() - t_start
            return TestResults(
                executed=True,
                exec_mode="docker",
                errors=1,
                duration=round(duration, 4),
                error_code="EXECUTION_TIMEOUT",
                raw_error=f"Container execution timed out after {container_timeout}s",
            )
        except Exception as exc:
            subprocess.run(
                [docker_bin, "rm", "-f", container_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5.0,
            )
            duration = time.perf_counter() - t_start
            return TestResults(
                executed=False,
                exec_mode="docker",
                duration=round(duration, 4),
                error_code="CONTAINER_STARTUP_FAILED",
                raw_error=f"Failed to execute Docker container: {exc}",
            )

        duration = time.perf_counter() - t_start
        stdout_str = (
            proc.stdout.decode("utf-8", errors="replace")[:MAX_CAPTURE_BYTES]
            if isinstance(proc.stdout, (bytes, bytearray))
            else (proc.stdout[:MAX_CAPTURE_BYTES] if isinstance(proc.stdout, str) else None)
        )
        stderr_str = (
            proc.stderr.decode("utf-8", errors="replace")[:MAX_CAPTURE_BYTES]
            if isinstance(proc.stderr, (bytes, bytearray))
            else (proc.stderr[:MAX_CAPTURE_BYTES] if isinstance(proc.stderr, str) else None)
        )
        exit_code = proc.returncode if isinstance(proc.returncode, int) else None

        if results_file.exists():
            file_size = results_file.stat().st_size
            if file_size > limits.max_results_size_bytes:
                return TestResults(
                    executed=False,
                    exec_mode="docker",
                    exit_code=exit_code,
                    stdout=stdout_str,
                    stderr=stderr_str,
                    duration=round(duration, 4),
                    error_code="OUTPUT_LIMIT_EXCEEDED",
                    raw_error=f"results.json exceeds maximum allowed size ({file_size} > {limits.max_results_size_bytes} bytes)",
                )
            try:
                with open(results_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return parse_results_json(
                    data,
                    exec_mode="docker",
                    exit_code=exit_code,
                    stdout=stdout_str,
                    stderr=stderr_str,
                    duration=round(duration, 4),
                )
            except Exception as exc:
                return TestResults(
                    executed=False,
                    exec_mode="docker",
                    exit_code=exit_code,
                    stdout=stdout_str,
                    stderr=stderr_str,
                    duration=round(duration, 4),
                    error_code="RESULTS_CORRUPT",
                    raw_error=f"Corrupt results.json from container: {exc}",
                )

        # results.json was not created - diagnose root cause
        if exit_code == 137:
            err_code = "OOM_KILLED"
            err_msg = f"Container killed by OOM or SIGKILL (exit code 137). Memory limit ({limits.docker_memory_limit}) exceeded."
        elif exit_code in (126, 127):
            err_code = "CONTAINER_STARTUP_FAILED"
            err_msg = f"Container entrypoint execution failed (exit code {exit_code}): {stderr_str or 'entrypoint not executable'}"
        else:
            err_code = "CONTAINER_ERROR"
            err_msg = f"Container exited with code {exit_code} before producing results.json. Stderr: {stderr_str or 'none'}"

        return TestResults(
            executed=False,
            exec_mode="docker",
            exit_code=exit_code,
            stdout=stdout_str,
            stderr=stderr_str,
            duration=round(duration, 4),
            error_code=err_code,
            raw_error=err_msg,
        )

    return TestResults(executed=False, exec_mode="unknown", error_code="UNKNOWN_MODE", raw_error=f"Unknown execution mode: {mode}")
