"""
backend/app/graph/reliability.py
=================================
Reliability helpers for fault tolerance and recovery in the SpecTrail
verification pipeline.

Provides:
- Deadline enforcement for pipeline stages
- Job cancellation support
- Atomic file writes (temp file + os.replace) to prevent corrupted reports
- Disk space checks before writing artefacts
- Persisted job state for recovery after process restart
- Per-file parser timeout for language adapters
"""

from __future__ import annotations

import json
import logging
import multiprocessing as mp
import os
import shutil
import signal
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Optional

from backend.app.schemas import JobStage, Report

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Deadline / cancellation enforcement
# ---------------------------------------------------------------------------

class PipelineDeadlineExceeded(Exception):
    """Raised when the job's max duration has been exceeded."""


class JobCancelled(Exception):
    """Raised when a job has been cancelled."""


def check_deadline_or_cancelled(
    state: dict[str, Any],
    stage: str,
) -> None:
    """
    Check whether the job deadline has been exceeded or the job has been
    cancelled. Raises PipelineDeadlineExceeded or JobCancelled if so.

    Safe to call at the start of every graph node.
    """
    deadline = state.get("deadline")
    if deadline is not None and time.time() > deadline:
        raise PipelineDeadlineExceeded(
            f"Job deadline exceeded ({state.get('limits')} max_job_duration_seconds)"
        )

    job_id = state.get("job_id")
    if job_id:
        # Check the in-memory JOBS_STORE for cancellation
        try:
            from backend.app.pipeline import JOBS_STORE
            job_info = JOBS_STORE.get(job_id)
            if job_info and job_info.get("cancelled"):
                raise JobCancelled(f"Job {job_id} has been cancelled")
        except ImportError:
            pass


def route_on_deadline_or_cancelled(
    state: dict[str, Any],
    stage: str,
    exc: Exception,
) -> dict[str, Any]:
    """
    Build a standard failure return dict when a node hits a deadline or
    cancellation. Routes to finalize_partial via failed_stage.
    """
    error_record = {
        "ts": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="milliseconds"),
        "stage": stage,
        "error": str(exc),
        "type": "stage_error",
    }
    trace_events = state.get("trace_events", []) + [error_record]
    return {
        "failed_stage": stage,
        "errors": [error_record],
        "trace_events": trace_events,
        "completed_stages": state.get("completed_stages", []),
    }


# ---------------------------------------------------------------------------
# Atomic file writes
# ---------------------------------------------------------------------------

def atomic_write_text(path: Path, text: str, mode: str = "w", encoding: str = "utf-8") -> None:
    """
    Write text to ``path`` atomically: write to a temp file in the same
    directory, then os.replace() so readers never see a partially-written
    file. If the process crashes mid-write, the original file (if any) is
    preserved and only the temp file is left behind.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, mode, encoding=encoding) as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        # Clean up the temp file if anything went wrong
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, obj: Any, **kwargs: Any) -> None:
    """Atomically write a JSON-serialisable object to ``path``."""
    atomic_write_text(path, json.dumps(obj, indent=2, **kwargs))


# ---------------------------------------------------------------------------
# Disk space check
# ---------------------------------------------------------------------------

def check_disk_space(path: Path, required_bytes: int = 10 * 1024 * 1024) -> Optional[str]:
    """
    Check that the filesystem containing ``path`` has at least
    ``required_bytes`` free. Returns an error message if not enough space,
    or None if the check passes (or cannot be determined).
    """
    try:
        stat = shutil.disk_usage(str(path.parent if path.parent.exists() else path))
        if stat.free < required_bytes:
            return (
                f"Insufficient disk space: {stat.free} bytes free, "
                f"{required_bytes} bytes required"
            )
    except Exception as exc:
        # If we can't check, don't block — just log
        logger.debug("Could not check disk space: %s", exc)
    return None


# ---------------------------------------------------------------------------
# Job state persistence (for recovery after restart)
# ---------------------------------------------------------------------------

def persist_job_state(job_dir: Path, job_id: str, state: dict[str, Any]) -> None:
    """
    Persist a lightweight snapshot of job state to disk for recovery
    after process restart. Only serialisable fields are stored.
    """
    try:
        snapshot = {
            "job_id": job_id,
            "stage": state.get("stage") or "unknown",
            "progress": state.get("progress", 0.0),
            "failed_stage": state.get("failed_stage"),
            "completed_stages": state.get("completed_stages", []),
            "errors": state.get("errors", []),
            "indexed_languages": state.get("indexed_languages", []),
            "index_warnings": state.get("index_warnings", []),
            "updated_at": time.time(),
        }
        path = job_dir / "job_state.json"
        atomic_write_json(path, snapshot)
    except Exception as exc:
        logger.debug("Failed to persist job state: %s", exc)


def load_job_state(job_dir: Path) -> dict[str, Any]:
    """
    Load persisted job state from disk, or return empty dict if not found.
    """
    try:
        path = job_dir / "job_state.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


# ---------------------------------------------------------------------------
# Per-file parser timeout
# ---------------------------------------------------------------------------

def run_with_timeout(
    func: Callable[[], Any],
    timeout_seconds: float,
    error_message: str = "Operation timed out",
) -> Any:
    """
    Run ``func`` with a hard timeout using SIGALARM (Unix only, main thread).

    If the timeout expires, raises TimeoutError with ``error_message``.
    Falls back to running without timeout on non-Unix platforms or if
    signal.alarm is not available.
    """
    if not hasattr(signal, "SIGALRM"):
        # Non-Unix: run without timeout
        return func()

    def _handler(signum, frame):
        raise TimeoutError(error_message)

    old_handler = signal.signal(signal.SIGALRM, _handler)
    old_interrupt = signal.setitimer(signal.ITIMER_REAL, timeout_seconds)
    try:
        return func()
    except TimeoutError:
        raise
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)


def _run_adapter_analysis_worker(
    adapter_module_path: str,
    adapter_class_name: str,
    repo_path_str: str,
    result_queue: "mp.Queue[Any]",
) -> None:
    """Picklable worker: imports adapter class, analyzes repo, puts result in queue.

    Runs in a separate process so that ``proc.terminate()`` can actually stop
    resource consumption when a parse times out (unlike signal-based timeouts
    which cannot interrupt C extensions or child subprocesses).
    """
    import importlib

    module = importlib.import_module(adapter_module_path)
    adapter_class = getattr(module, adapter_class_name)
    adapter = adapter_class()
    repo_path = Path(repo_path_str)
    try:
        result = adapter.analyze_repository(repo_path)
        result_queue.put(("ok", result))
    except BaseException as exc:  # noqa: BLE001 - propagate to parent
        result_queue.put(("err", exc))


def _queue_wrapper(target_func: Callable[..., Any], args: tuple, result_queue: "mp.Queue[Any]") -> None:
    """Wrap target_func to catch exceptions and put (status, result/exc) in queue."""
    try:
        result = target_func(*args)
        result_queue.put(("ok", result))
    except BaseException as exc:  # noqa: BLE001 - propagate to parent
        result_queue.put(("err", exc))


def run_with_process_timeout(
    target_func: Callable[..., Any],
    args: tuple,
    timeout_seconds: float,
    error_message: str = "Operation timed out",
) -> Any:
    """Run ``target_func(*args, result_queue)`` in a subprocess with a hard timeout.

    Unlike ``run_with_timeout`` (signal-based), this can actually terminate
    the subprocess and stop all resource consumption when the timeout expires.
    Required for adapters that call C extensions (tree-sitter) or spawn
    child processes (node for TypeScript) which signal-based timeouts cannot
    interrupt.

    ``target_func`` must accept ``result_queue`` as its final keyword/positional
    argument and put ``("ok", result)`` or ``("err", exc)`` into it.
    Uses ``spawn`` context so the child starts fresh (no inherited state).
    """
    ctx = mp.get_context("spawn")
    result_queue: "mp.Queue[Any]" = ctx.Queue()
    proc = ctx.Process(target=target_func, args=args + (result_queue,))
    proc.start()
    proc.join(timeout=timeout_seconds)
    if proc.is_alive():
        proc.terminate()
        proc.join(timeout=5.0)
        if proc.is_alive():
            proc.kill()
            proc.join(timeout=5.0)
        raise TimeoutError(error_message)
    if not result_queue.empty():
        status, result = result_queue.get()
        if status == "ok":
            return result
        raise result  # re-raise exception from worker
    raise RuntimeError("Process terminated without producing result")


def parse_file_with_timeout(
    parse_func: Callable[[], Any],
    timeout_seconds: float = 30.0,
    file_path: str = "<unknown>",
) -> Any:
    """
    Run a language-adapter parse function with a per-file timeout.

    Returns the parse result, or raises TimeoutError if exceeded.
    """
    try:
        return run_with_timeout(
            parse_func,
            timeout_seconds,
            f"Parser timed out after {timeout_seconds}s for {file_path}",
        )
    except TimeoutError:
        logger.warning("Parser timeout for %s: timeout after %ss", file_path, timeout_seconds)
        raise
