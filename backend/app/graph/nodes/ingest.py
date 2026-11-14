"""
backend/app/graph/nodes/ingest.py
==================================
Graph node 1: Ingestion and requirements parsing.

Accepts uploaded ZIP bytes or a pre-existing repo_dir override, extracts
the archive safely, and parses/validates the raw requirements text.
All validation uses existing Phase 1/2 modules.

On success writes:
  - repo_dir: resolved path to the extracted repository.
  - requirements: list[Requirement] (parsed but not LLM-extracted yet).

On failure appends to state["errors"] and sets state["failed_stage"].
The graph router sends to finalize_partial on any failure.
"""

from __future__ import annotations

import datetime
import logging
from pathlib import Path
import shutil
from typing import Any

from backend.app.ingest.extractor import detect_repository_root, safe_extract_zip
from backend.app.ingest.requirements_parser import parse_requirements
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    route_on_deadline_or_cancelled,
)

logger = logging.getLogger(__name__)


def node_ingest(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 1: Ingest repository and parse requirements.

    Reads:  job_id, job_dir, zip_bytes | repo_dir (override), requirements_text, limits
    Writes: repo_dir, requirements, trace_events (appended), errors (appended on failure)
    """
    stage = "ingest"
    job_dir: Path = state["job_dir"]
    limits = state.get("limits")
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    try:
        # Enforce deadline and cancellation before doing work
        check_deadline_or_cancelled(state, stage)

        # --- Repository extraction ---
        repo_dir: Path | None = state.get("repo_dir")
        zip_bytes: bytes | None = state.get("zip_bytes")

        if repo_dir is None:
            if not zip_bytes:
                raise ValueError("Either zip_bytes or repo_dir must be provided in state")
            extract_target = job_dir / "repo"
            safe_extract_zip(zip_bytes, extract_target, limits=limits)
            repo_dir = detect_repository_root(extract_target)
            logger.info("Extracted repo ZIP to %s (resolved root: %s)", extract_target, repo_dir)
            trace_events.append({
                "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
                "type": "zip_extracted",
                "stage": stage,
                "extract_target": str(extract_target),
                "repo_dir": str(repo_dir),
            })
        else:
            pristine_dir = job_dir / "repo"
            if not pristine_dir.exists():
                shutil.copytree(
                    repo_dir,
                    pristine_dir,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".DS_Store"),
                )
            repo_dir = detect_repository_root(pristine_dir)
            logger.info("Using pristine copy of repo_dir at: %s", repo_dir)
            trace_events.append({
                "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
                "type": "repo_dir_override",
                "stage": stage,
                "repo_dir": str(repo_dir),
            })

        # --- Requirements parsing ---
        if state.get("has_pre_extracted_requirements") and state.get("requirements"):
            requirements = state["requirements"]
            logger.info("Using %d pre-extracted requirements", len(requirements))
        else:
            requirements_text: str = state.get("requirements_text", "")
            if not requirements_text.strip():
                raise ValueError("requirements_text is empty")
            requirements = parse_requirements(requirements_text)
            logger.info("Parsed %d requirements", len(requirements))

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "success",
            "requirements_count": len(requirements),
        })

        return {
            "repo_dir": repo_dir,
            "requirements": requirements,
            "zip_bytes": None,  # Release memory
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []) + [stage],
            "errors": [],
        }

    except (PipelineDeadlineExceeded, JobCancelled) as exc:
        logger.warning("Node '%s' %s: %s", stage, type(exc).__name__, exc)
        return route_on_deadline_or_cancelled(state, stage, exc)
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
