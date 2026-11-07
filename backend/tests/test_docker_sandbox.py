"""
backend/tests/test_docker_sandbox.py
====================================
Comprehensive tests for the Docker sandbox execution runner:
- Docker availability detection (installed, daemon unreachable, timeout)
- Image lifecycle (inspect, build on demand, avoid rebuilds, build failure)
- Security confinement flags (--network none, --read-only, --user, caps, limits)
- Secret scrubbing and host protection (no docker.sock, no host env leakage)
- Container lifecycle and cleanup (named container, cleanup on failure & timeout)
- Infrastructure failure classification vs test failure
- Output size limits and corrupt results handling
- Real Docker container integration tests (conditionally executed when daemon is running)
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from backend.app.limits import JobLimits
from backend.app.sandbox.modes import ExecutionMode, is_docker_available
from backend.app.sandbox.runner import (
    DEFAULT_RUNNER_IMAGE,
    build_runner_image,
    check_docker_availability,
    check_runner_image_exists,
    ensure_runner_image,
    parse_results_json,
    run_tests,
)
from backend.app.schemas import JobSource, TestOutcome

REPO_ROOT = Path(__file__).resolve().parents[2]
ORDERS_API_DIR = REPO_ROOT / "examples" / "orders_api"


# ===========================================================================
# 1. Availability and Daemon Detection Tests (Mocked)
# ===========================================================================

def test_check_docker_availability_missing_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    """When docker binary is not in PATH, returns DOCKER_NOT_INSTALLED."""
    monkeypatch.setattr("shutil.which", lambda _: None)
    avail, code, msg = check_docker_availability()
    assert not avail
    assert code == "DOCKER_NOT_INSTALLED"
    assert "executable not found" in (msg or "").lower()


def test_check_docker_availability_daemon_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """When docker info fails, returns DAEMON_UNREACHABLE with stderr diagnostic."""
    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/docker")

    def mock_run(cmd, **kwargs):
        if cmd[1] == "info":
            raise subprocess.CalledProcessError(1, cmd, stderr=b"Cannot connect to the Docker daemon")
        return MagicMock(returncode=0)

    monkeypatch.setattr("subprocess.run", mock_run)
    avail, code, msg = check_docker_availability()
    assert not avail
    assert code == "DAEMON_UNREACHABLE"
    assert "Cannot connect to the Docker daemon" in (msg or "")


def test_check_docker_availability_daemon_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """When docker info times out, returns DAEMON_TIMEOUT."""
    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/docker")

    def mock_run(cmd, **kwargs):
        if cmd[1] == "info":
            raise subprocess.TimeoutExpired(cmd, 3.0)
        return MagicMock(returncode=0)

    monkeypatch.setattr("subprocess.run", mock_run)
    avail, code, msg = check_docker_availability()
    assert not avail
    assert code == "DAEMON_TIMEOUT"
    assert "did not respond" in (msg or "").lower()


def test_check_docker_availability_success(monkeypatch: pytest.MonkeyPatch) -> None:
    """When docker info succeeds, returns (True, None, None)."""
    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/docker")
    monkeypatch.setattr("subprocess.run", lambda cmd, **kwargs: MagicMock(returncode=0, stderr=b""))
    avail, code, msg = check_docker_availability()
    assert avail
    assert code is None
    assert msg is None


# ===========================================================================
# 2. Image Lifecycle Tests (Mocked)
# ===========================================================================

def test_ensure_runner_image_avoids_rebuild_if_present(monkeypatch: pytest.MonkeyPatch) -> None:
    """If runner image already exists, ensure_runner_image returns True without building."""
    build_called = False

    def mock_inspect(docker_bin, image_tag):
        return True

    def mock_build(docker_bin, image_tag, **kwargs):
        nonlocal build_called
        build_called = True
        return True, None

    monkeypatch.setattr("backend.app.sandbox.runner.check_runner_image_exists", mock_inspect)
    monkeypatch.setattr("backend.app.sandbox.runner.build_runner_image", mock_build)

    ok, code, msg = ensure_runner_image("/usr/bin/docker")
    assert ok
    assert not build_called
    assert code is None


def test_ensure_runner_image_builds_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """If runner image is missing, ensure_runner_image triggers build_runner_image."""
    build_called = False

    def mock_inspect(docker_bin, image_tag):
        return False

    def mock_build(docker_bin, image_tag, **kwargs):
        nonlocal build_called
        build_called = True
        return True, None

    monkeypatch.setattr("backend.app.sandbox.runner.check_runner_image_exists", mock_inspect)
    monkeypatch.setattr("backend.app.sandbox.runner.build_runner_image", mock_build)

    ok, code, msg = ensure_runner_image("/usr/bin/docker")
    assert ok
    assert build_called
    assert code is None


def test_ensure_runner_image_reports_build_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """If image build fails, returns IMAGE_BUILD_FAILED with error details."""
    monkeypatch.setattr("backend.app.sandbox.runner.check_runner_image_exists", lambda *args: False)
    monkeypatch.setattr(
        "backend.app.sandbox.runner.build_runner_image",
        lambda *args, **kwargs: (False, "RUN pip install failed: connection timeout"),
    )

    ok, code, msg = ensure_runner_image("/usr/bin/docker")
    assert not ok
    assert code == "IMAGE_BUILD_FAILED"
    assert "RUN pip install failed" in (msg or "")


# ===========================================================================
# 3. Security Confinement and Command Flags (Mocked)
# ===========================================================================

def test_docker_command_contains_all_security_confinement_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify that docker run command includes all required security flags."""
    captured_cmd: list[str] = []

    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/docker")
    monkeypatch.setattr("backend.app.sandbox.runner.check_docker_availability", lambda *_: (True, None, None))
    monkeypatch.setattr("backend.app.sandbox.runner.ensure_runner_image", lambda *_: (True, None, None))

    def mock_run(cmd, **kwargs):
        nonlocal captured_cmd
        if cmd[1] == "run":
            captured_cmd = list(cmd)
            # Create a mock results.json so runner succeeds
            out_arg = next(arg for arg in cmd if ":/out:rw" in arg)
            out_host_dir = Path(out_arg.split(":/out:rw")[0])
            (out_host_dir / "results.json").write_text(
                json.dumps({"executed": True, "items": []})
            )
            return MagicMock(returncode=0, stdout=b"ok", stderr=b"")
        return MagicMock(returncode=0)

    monkeypatch.setattr("subprocess.run", mock_run)

    out_dir = tmp_path / "out"
    results = run_tests(
        repo_dir=ORDERS_API_DIR,
        out_dir=out_dir,
        mode=ExecutionMode.DOCKER,
        job_source=JobSource.BUNDLED_EXAMPLE,
    )

    assert results.executed
    assert captured_cmd, "docker run was not called"

    # Strict isolation assertions
    assert "--network" in captured_cmd and captured_cmd[captured_cmd.index("--network") + 1] == "none"
    assert "--read-only" in captured_cmd
    assert "--cap-drop" in captured_cmd and captured_cmd[captured_cmd.index("--cap-drop") + 1] == "ALL"
    assert "--security-opt" in captured_cmd and "no-new-privileges" in captured_cmd[captured_cmd.index("--security-opt") + 1]
    assert "--user" in captured_cmd and captured_cmd[captured_cmd.index("--user") + 1] == "10001"
    assert "--pids-limit" in captured_cmd
    assert "--memory" in captured_cmd
    assert "--cpus" in captured_cmd
    assert "--tmpfs" in captured_cmd

    # Ensure no docker socket is mounted
    assert not any("docker.sock" in arg for arg in captured_cmd)

    # Ensure container has a designated name for targeted cleanup
    assert "--name" in captured_cmd
    name_idx = captured_cmd.index("--name") + 1
    assert captured_cmd[name_idx].startswith("spectrail-run-")


def test_docker_secret_scrubbing_no_secrets_in_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure host application secrets (NEBIUS_*, SPECTRAIL_*_SECRET) never reach Docker subprocess env."""
    captured_env: dict[str, str] = {}

    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/docker")
    monkeypatch.setattr("backend.app.sandbox.runner.check_docker_availability", lambda *_: (True, None, None))
    monkeypatch.setattr("backend.app.sandbox.runner.ensure_runner_image", lambda *_: (True, None, None))

    # Plant dummy secrets in host environment
    monkeypatch.setenv("GEMINI_API_KEY", "secret-gemini-token-12345")
    monkeypatch.setenv("GROQ_API_KEY", "secret-groq-token-12345")
    monkeypatch.setenv("NEBIUS_API_KEY", "secret-nebius-token-12345")
    monkeypatch.setenv("SPECTRAIL_ADMIN_SECRET", "super-admin-secret-999")
    monkeypatch.setenv("SPECTRAIL_UPLOAD_CODE", "upload-access-code-777")

    def mock_run(cmd, env=None, **kwargs):
        nonlocal captured_env
        if cmd[1] == "run":
            captured_env = dict(env or {})
            out_arg = next(arg for arg in cmd if ":/out:rw" in arg)
            out_host_dir = Path(out_arg.split(":/out:rw")[0])
            (out_host_dir / "results.json").write_text(json.dumps({"executed": True, "items": []}))
            return MagicMock(returncode=0, stdout=b"", stderr=b"")
        return MagicMock(returncode=0)

    monkeypatch.setattr("subprocess.run", mock_run)

    results = run_tests(
        repo_dir=ORDERS_API_DIR,
        out_dir=tmp_path / "out",
        mode=ExecutionMode.DOCKER,
        job_source=JobSource.BUNDLED_EXAMPLE,
    )

    assert results.executed
    assert "GEMINI_API_KEY" not in captured_env
    assert "GROQ_API_KEY" not in captured_env
    assert "NEBIUS_API_KEY" not in captured_env
    assert "SPECTRAIL_ADMIN_SECRET" not in captured_env
    assert "SPECTRAIL_UPLOAD_CODE" not in captured_env
    assert not any(k.startswith(("GEMINI_", "GROQ_", "NEBIUS_")) for k in captured_env)


# ===========================================================================
# 4. Failure Mode and Lifecycle Handling (Mocked)
# ===========================================================================

def test_docker_container_startup_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When container startup fails (exit 127), returns CONTAINER_STARTUP_FAILED."""
    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/docker")
    monkeypatch.setattr("backend.app.sandbox.runner.check_docker_availability", lambda *_: (True, None, None))
    monkeypatch.setattr("backend.app.sandbox.runner.ensure_runner_image", lambda *_: (True, None, None))

    def mock_run(cmd, **kwargs):
        if cmd[1] == "run":
            return MagicMock(returncode=127, stdout=b"", stderr=b"/entrypoint.sh: line 10: exec: not found")
        return MagicMock(returncode=0)

    monkeypatch.setattr("subprocess.run", mock_run)

    results = run_tests(
        repo_dir=ORDERS_API_DIR,
        out_dir=tmp_path / "out",
        mode=ExecutionMode.DOCKER,
        job_source=JobSource.BUNDLED_EXAMPLE,
    )

    assert not results.executed
    assert results.exec_mode == "docker"
    assert results.error_code == "CONTAINER_STARTUP_FAILED"
    assert results.exit_code == 127
    assert "entrypoint" in (results.raw_error or "").lower()


def test_docker_container_oom_killed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When container is killed by OOM (exit 137), returns OOM_KILLED."""
    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/docker")
    monkeypatch.setattr("backend.app.sandbox.runner.check_docker_availability", lambda *_: (True, None, None))
    monkeypatch.setattr("backend.app.sandbox.runner.ensure_runner_image", lambda *_: (True, None, None))

    def mock_run(cmd, **kwargs):
        if cmd[1] == "run":
            return MagicMock(returncode=137, stdout=b"", stderr=b"Killed\n")
        return MagicMock(returncode=0)

    monkeypatch.setattr("subprocess.run", mock_run)

    results = run_tests(
        repo_dir=ORDERS_API_DIR,
        out_dir=tmp_path / "out",
        mode=ExecutionMode.DOCKER,
        job_source=JobSource.BUNDLED_EXAMPLE,
    )

    assert not results.executed
    assert results.error_code == "OOM_KILLED"
    assert results.exit_code == 137
    assert "137" in (results.raw_error or "")


def test_docker_container_timeout_triggers_cleanup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When container execution exceeds timeout, container cleanup is run and EXECUTION_TIMEOUT returned."""
    cleaned_containers: list[str] = []

    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/docker")
    monkeypatch.setattr("backend.app.sandbox.runner.check_docker_availability", lambda *_: (True, None, None))
    monkeypatch.setattr("backend.app.sandbox.runner.ensure_runner_image", lambda *_: (True, None, None))

    def mock_run(cmd, **kwargs):
        if cmd[1] == "run":
            raise subprocess.TimeoutExpired(cmd, 25.0)
        if cmd[1] == "rm" and "-f" in cmd:
            cleaned_containers.append(cmd[-1])
            return MagicMock(returncode=0)
        return MagicMock(returncode=0)

    monkeypatch.setattr("subprocess.run", mock_run)

    results = run_tests(
        repo_dir=ORDERS_API_DIR,
        out_dir=tmp_path / "out",
        mode=ExecutionMode.DOCKER,
        job_source=JobSource.BUNDLED_EXAMPLE,
    )

    assert results.executed
    assert results.errors == 1
    assert results.error_code == "EXECUTION_TIMEOUT"
    assert "timed out" in (results.raw_error or "").lower()
    assert len(cleaned_containers) == 1
    assert cleaned_containers[0].startswith("spectrail-run-")


def test_docker_output_limit_exceeded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When results.json exceeds max_results_size_bytes, returns OUTPUT_LIMIT_EXCEEDED."""
    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/docker")
    monkeypatch.setattr("backend.app.sandbox.runner.check_docker_availability", lambda *_: (True, None, None))
    monkeypatch.setattr("backend.app.sandbox.runner.ensure_runner_image", lambda *_: (True, None, None))

    out_dir = tmp_path / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    # Write oversized results file
    (out_dir / "results.json").write_text("x" * 1000)

    def mock_run(cmd, **kwargs):
        return MagicMock(returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr("subprocess.run", mock_run)

    tiny_limits = JobLimits(max_results_size_bytes=500)
    results = run_tests(
        repo_dir=ORDERS_API_DIR,
        out_dir=out_dir,
        mode=ExecutionMode.DOCKER,
        limits=tiny_limits,
        job_source=JobSource.BUNDLED_EXAMPLE,
    )

    assert not results.executed
    assert results.error_code == "OUTPUT_LIMIT_EXCEEDED"
    assert "exceeds maximum allowed size" in (results.raw_error or "").lower()


def test_docker_results_corrupt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When results.json contains malformed JSON, returns RESULTS_CORRUPT."""
    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/docker")
    monkeypatch.setattr("backend.app.sandbox.runner.check_docker_availability", lambda *_: (True, None, None))
    monkeypatch.setattr("backend.app.sandbox.runner.ensure_runner_image", lambda *_: (True, None, None))

    out_dir = tmp_path / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text("not-a-json-object-{{{")

    monkeypatch.setattr("subprocess.run", lambda *args, **kwargs: MagicMock(returncode=0))

    results = run_tests(
        repo_dir=ORDERS_API_DIR,
        out_dir=out_dir,
        mode=ExecutionMode.DOCKER,
        job_source=JobSource.BUNDLED_EXAMPLE,
    )

    assert not results.executed
    assert results.error_code == "RESULTS_CORRUPT"
    assert "corrupt" in (results.raw_error or "").lower()


# ===========================================================================
# 6. Assertion failure detection for pytest.fail() / pytest.raises() (Mocked)
# ===========================================================================

def test_pytest_raises_did_not_raise_is_assertion_failure() -> None:
    """pytest.raises(expected) that does not receive the expected exception
    calls pytest.fail("DID NOT RAISE ..."). The spectrail_plugin must classify
    this as an assertion failure (is_assertion_failure=True), not a
    non-assertion failure.

    Root cause: Without this fix, a failing pytest.raises() guard (e.g. the
    REQ-002 stock reduction guard) is misclassified as UNV_NON_ASSERTION_FAILURE
    and the requirement stays Unverified instead of Failed.
    """
    import sys

    sys.path.insert(0, str(REPO_ROOT / "docker" / "runner"))
    import spectrail_plugin

    # Reset global state
    spectrail_plugin._TEST_RECORDS = []
    spectrail_plugin._COLLECTION_ERRORS = []

    # Mock the reprcrash with a "DID NOT RAISE" message
    crash = MagicMock()
    crash.path = "tests/test_inventory.py"
    crash.lineno = 14
    crash.message = "Failed: DID NOT RAISE <class 'ValueError'>"

    longrepr = MagicMock()
    longrepr.reprcrash = crash
    longrepr.reprtraceback = MagicMock()

    report = MagicMock()
    report.failed = True
    report.when = "call"
    report.longrepr = longrepr
    report.nodeid = "tests/test_inventory.py::test_reduce_stock_below_zero_fails"
    report.outcome = "failed"
    report.duration = 0.01

    spectrail_plugin.pytest_runtest_logreport(report)

    assert len(spectrail_plugin._TEST_RECORDS) == 1
    record = spectrail_plugin._TEST_RECORDS[0]
    assert record["nodeid"] == "tests/test_inventory.py::test_reduce_stock_below_zero_fails"
    assert record["outcome"] == "failed"
    assert record["is_assertion_failure"] is True, (
        "pytest.raises() DID NOT RAISE failure must be classified as assertion failure"
    )
    assert record["failing_line"] == 14


def test_pytest_fail_direct_call_is_assertion_failure() -> None:
    """pytest.fail() called directly produces a "Failed:" message. The plugin
    must classify this as an assertion failure."""
    import sys

    sys.path.insert(0, str(REPO_ROOT / "docker" / "runner"))
    import spectrail_plugin

    spectrail_plugin._TEST_RECORDS = []
    spectrail_plugin._COLLECTION_ERRORS = []

    crash = MagicMock()
    crash.path = "tests/test_example.py"
    crash.lineno = 5
    crash.message = "Failed: intentional test failure"

    longrepr = MagicMock()
    longrepr.reprcrash = crash
    longrepr.reprtraceback = MagicMock()

    report = MagicMock()
    report.failed = True
    report.when = "call"
    report.longrepr = longrepr
    report.nodeid = "tests/test_example.py::test_direct_fail"
    report.outcome = "failed"
    report.duration = 0.01

    spectrail_plugin.pytest_runtest_logreport(report)

    assert len(spectrail_plugin._TEST_RECORDS) == 1
    record = spectrail_plugin._TEST_RECORDS[0]
    assert record["is_assertion_failure"] is True, (
        "pytest.fail() must be classified as assertion failure"
    )


def test_assertion_error_still_detected_as_assertion_failure() -> None:
    """A regular assert False (AssertionError) must still be classified as
    an assertion failure (regression guard for existing behavior)."""
    import sys

    sys.path.insert(0, str(REPO_ROOT / "docker" / "runner"))
    import spectrail_plugin

    spectrail_plugin._TEST_RECORDS = []
    spectrail_plugin._COLLECTION_ERRORS = []

    crash = MagicMock()
    crash.path = "tests/test_example.py"
    crash.lineno = 3
    crash.message = "assert False"

    longrepr = MagicMock()
    longrepr.reprcrash = crash
    longrepr.reprtraceback = MagicMock()

    report = MagicMock()
    report.failed = True
    report.when = "call"
    report.longrepr = longrepr
    report.nodeid = "tests/test_example.py::test_assert_false"
    report.outcome = "failed"
    report.duration = 0.01

    spectrail_plugin.pytest_runtest_logreport(report)

    assert len(spectrail_plugin._TEST_RECORDS) == 1
    record = spectrail_plugin._TEST_RECORDS[0]
    assert record["is_assertion_failure"] is True, (
        "AssertionError must still be classified as assertion failure"
    )


# ===========================================================================
# 5. Real Docker Container Integration Tests (Live Daemon)
# ===========================================================================

@pytest.mark.skipif(not is_docker_available(), reason="Docker daemon is not running on host")
def test_live_docker_orders_api_execution(tmp_path: Path) -> None:
    """Live verification: Actually execute orders_api test suite inside Docker sandbox.

    Verifies:
    1. Container starts up cleanly under non-root user and --network none.
    2. Pytest executes and discovers tests in /work.
    3. Results are saved to /out/results.json.
    4. 4 passing tests, 1 failing test (intentional REQ-002 defect detected).
    5. exit_code == 1 (test failure, NOT infrastructure failure).
    """
    out_dir = tmp_path / "docker_out"
    results = run_tests(
        repo_dir=ORDERS_API_DIR,
        out_dir=out_dir,
        mode=ExecutionMode.DOCKER,
        job_source=JobSource.BUNDLED_EXAMPLE,
    )

    assert results.executed, f"Docker execution failed: {results.raw_error}"
    assert results.exec_mode == "docker"
    assert results.total == 5
    assert results.passed == 4
    assert results.failed == 1
    assert results.errors == 0
    assert results.exit_code == 1  # pytest exits 1 on test assertion failure
    assert results.duration is not None and results.duration > 0

    failing = next((item for item in results.items if item.outcome == TestOutcome.FAILED), None)
    assert failing is not None
    assert "test_ship_unpaid_order_fails" in failing.nodeid
    assert failing.is_assertion_failure
    assert failing.failing_line is not None


@pytest.mark.skipif(not is_docker_available(), reason="Docker daemon is not running on host")
def test_live_docker_custom_failing_repo(tmp_path: Path) -> None:
    """Live verification: Run an arbitrary repository with an intentional failure inside Docker."""
    custom_repo = tmp_path / "custom_repo"
    custom_repo.mkdir()
    (custom_repo / "calc.py").write_text("def multiply(a, b):\n    return a * b + 1  # intentional bug\n")
    tests_dir = custom_repo / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_calc.py").write_text(
        "from calc import multiply\n"
        "def test_multiply():\n"
        "    assert multiply(2, 3) == 6\n"
    )

    out_dir = tmp_path / "docker_custom_out"
    results = run_tests(
        repo_dir=custom_repo,
        out_dir=out_dir,
        mode=ExecutionMode.DOCKER,
        job_source=JobSource.USER_UPLOAD,
        profile="development",
    )

    assert results.executed, f"Docker execution failed: {results.raw_error}"
    assert results.total == 1
    assert results.failed == 1
    assert results.passed == 0
    assert results.items[0].is_assertion_failure
    assert results.items[0].nodeid == "tests/test_calc.py::test_multiply"


@pytest.mark.skipif(not is_docker_available(), reason="Docker daemon is not running on host")
def test_live_docker_security_restrictions_enforced(tmp_path: Path) -> None:
    """Live verification: Assert that security boundaries (read-only FS, no-network, non-root) are enforced."""
    sandbox_repo = tmp_path / "sandbox_probe_repo"
    sandbox_repo.mkdir()
    tests_dir = sandbox_repo / "tests"
    tests_dir.mkdir()
    
    probe_code = '''
import os
import pytest
import urllib.request
import urllib.error

def test_non_root_user():
    # User must be 10001, not 0 (root)
    assert os.getuid() == 10001, f"Expected non-root UID 10001, got {os.getuid()}"

def test_root_filesystem_is_readonly():
    # Writing to root filesystem must fail with OSError (Read-only file system)
    with pytest.raises(OSError) as excinfo:
        with open("/pwned.txt", "w") as f:
            f.write("malicious")
    assert "Read-only file system" in str(excinfo.value) or excinfo.value.errno == 30

def test_source_directory_is_readonly():
    # Writing to /src must fail because it is mounted :ro
    with pytest.raises(OSError) as excinfo:
        with open("/src/tamper.txt", "w") as f:
            f.write("tamper")
    assert "Read-only file system" in str(excinfo.value) or excinfo.value.errno == 30

def test_docker_socket_not_accessible():
    # Docker daemon socket must not exist in container
    assert not os.path.exists("/var/run/docker.sock")
    assert not os.path.exists("/run/docker.sock")

def test_network_isolation_blocked():
    # External network calls must fail because --network none is enforced
    with pytest.raises((urllib.error.URLError, OSError)):
        urllib.request.urlopen("http://1.1.1.1", timeout=1.0)
'''
    (tests_dir / "test_sandbox_security.py").write_text(probe_code.strip())

    out_dir = tmp_path / "probe_out"
    results = run_tests(
        repo_dir=sandbox_repo,
        out_dir=out_dir,
        mode=ExecutionMode.DOCKER,
        job_source=JobSource.USER_UPLOAD,
        profile="development",
    )

    assert results.executed, f"Docker execution failed: {results.raw_error}"
    assert results.total == 5
    assert results.passed == 5, f"Expected all 5 security boundary tests to pass, but items: {results.items}"
    assert results.failed == 0
    assert results.errors == 0
