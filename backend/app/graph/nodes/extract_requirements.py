"""
backend/app/graph/nodes/extract_requirements.py
================================================
Graph node 3a: LLM-based requirement extraction (parallel branch with run_tests).

Wraps the Phase 5 extract_requirements function with graph-compatible
state I/O. Handles LLM call errors by failing gracefully and routing
to finalize_partial.

On success writes:
  - requirements: list[Requirement] (LLM-extracted + validated)

On failure: appends to errors, sets failed_stage.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any, Optional

from backend.app.graph.nodes.extract import (
    extract_requirements as _do_extract,
    ExtractionError,
)
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    route_on_deadline_or_cancelled,
)
from backend.app.llm.budget import Budget
from backend.app.schemas import Requirement

logger = logging.getLogger(__name__)


def node_extract_requirements(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 3a: Extract and validate requirements via LLM (parallel with run_tests).

    When the LLM is not configured (no API key / budget), falls back to the
    already-parsed requirements from the ingest node if available.

    Reads:  requirements_text, requirements (fallback), limits
    Writes: requirements (updated), trace_events, errors (on failure)
    """
    stage = "extract_requirements"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    requirements_text: str = state.get("requirements_text", "")
    fallback_requirements: list[Requirement] = state.get("requirements") or []
    budget: Optional[Budget] = state.get("budget")

    if state.get("has_pre_extracted_requirements") and fallback_requirements:
        logger.info(
            "extract_requirements: using %d pre-extracted requirements (skipping LLM extraction)",
            len(fallback_requirements),
        )
        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "skipped_pre_extracted",
            "requirements_count": len(fallback_requirements),
        })
        return {
            "requirements": fallback_requirements,
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []) + [stage],
            "errors": [],
        }

    try:
        # Enforce deadline and cancellation before doing work
        check_deadline_or_cancelled(state, stage)

        extracted = _do_extract(
            requirements_doc=requirements_text,
            budget=budget,
            trace_events=trace_events,
        )

        logger.info(
            "extract_requirements: %d requirements extracted via LLM",
            len(extracted),
        )

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "success",
            "requirements_count": len(extracted),
        })

        return {
            "requirements": extracted,
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []) + [stage],
            "errors": [],
        }

    except (PipelineDeadlineExceeded, JobCancelled) as exc:
        logger.warning("Node '%s' %s: %s", stage, type(exc).__name__, exc)
        return route_on_deadline_or_cancelled(state, stage, exc)
    except ExtractionError as exc:
        # LLM extraction failed — fall back to parsed requirements if available
        logger.warning(
            "LLM extraction failed (%s). Falling back to parsed requirements (%d).",
            exc.reason,
            len(fallback_requirements),
        )
        error_record = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "stage": stage,
            "error": exc.reason,
            "stage_error": exc.stage_error,
            "type": "stage_error",
            "fallback": "parsed_requirements",
        }
        trace_events.append(error_record)

        if fallback_requirements:
            # Use existing parsed requirements — no LLM-enriched conditions
            trace_events.append({
                "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
                "type": "node_end",
                "stage": stage,
                "outcome": "fallback",
                "requirements_count": len(fallback_requirements),
            })
            return {
                "requirements": fallback_requirements,
                "trace_events": trace_events,
                "completed_stages": state.get("completed_stages", []) + [stage],
                "errors": [error_record],
            }
        else:
            # No fallback — actual failure
            trace_events.append({
                "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
                "type": "node_end",
                "stage": stage,
                "outcome": "failure",
            })
            return {
                "failed_stage": stage,
                "errors": [error_record],
                "trace_events": trace_events,
                "completed_stages": state.get("completed_stages", []),
            }

    except Exception as exc:
        logger.exception("Node '%s' unexpected error: %s", stage, exc)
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
