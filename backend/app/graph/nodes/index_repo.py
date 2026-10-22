"""
backend/app/graph/nodes/index_repo.py
======================================
Graph node 2: Static AST inspection and index building.

Calls inspect_repository() on the extracted repo_dir and stores the
resulting RepositoryIndex in graph state. The index is kept as an
in-memory Python object passed through state (not serialised to disk)
because the graph runs synchronously in one process.

On success writes:
  - index: RepositoryIndex

On failure appends to state["errors"] and sets state["failed_stage"].
"""

from __future__ import annotations

import datetime
import logging
from pathlib import Path
from typing import Any

from backend.app.inspector.ast_inspector import inspect_repository

logger = logging.getLogger(__name__)


def node_index_repo(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 2: Build repository AST index.

    Reads:  repo_dir
    Writes: index, trace_events (appended), errors (on failure)
    """
    stage = "index_repo"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    try:
        repo_dir: Path | None = state.get("repo_dir")
        if not repo_dir:
            raise ValueError("repo_dir is not set in state — ingest must run first")

        index = inspect_repository(repo_dir)
        n_symbols = len(index.get_symbols())
        n_tests = len(index.get_tests())
        n_docs = len(index.get_docs())
        logger.info(
            "AST index built: %d symbols, %d tests, %d docs",
            n_symbols, n_tests, n_docs,
        )

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "success",
            "symbols": n_symbols,
            "tests": n_tests,
            "docs": n_docs,
        })

        return {
            "index": index,
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []) + [stage],
            "errors": [],
        }

    except Exception as exc:
        logger.exception("Node '%s' failed: %s", stage, exc)
        error_record = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "stage": stage,
            "error": str(exc),
            "type": "stage_error",
        }
        trace_events.append(error_record)
        return {
            "failed_stage": stage,
            "errors": [error_record],
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []),
        }
