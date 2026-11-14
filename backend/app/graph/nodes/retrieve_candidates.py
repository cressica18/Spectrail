"""
backend/app/graph/nodes/retrieve_candidates.py
===============================================
Graph node 4: Retrieve candidates node (join point after parallel branch).

Wraps the existing retrieve_candidates function with graph state I/O.
This node runs after extract_requirements and run_tests join.

On success writes:
  - candidate_sets: dict[str, CandidateSet]

On failure: appends to errors, sets failed_stage.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any

from backend.app.graph.nodes.retrieve import retrieve_candidates as _do_retrieve
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    route_on_deadline_or_cancelled,
)
from backend.app.retrieval.retriever import HybridRetriever
from backend.app.schemas import CandidateSet

logger = logging.getLogger(__name__)


def node_retrieve_candidates(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 4: Retrieve evidence candidates for each condition.

    Reads:  requirements, index, limits
    Writes: candidate_sets, trace_events, errors (on failure)
    """
    stage = "retrieve_candidates"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    try:
        # Enforce deadline and cancellation before doing work
        check_deadline_or_cancelled(state, stage)

        requirements = state.get("requirements")
        index = state.get("index")
        limits = state.get("limits")

        if not requirements:
            raise ValueError("requirements not set — extract_requirements must run first")
        if index is None:
            raise ValueError("index not set — index_repo must run first")

        retriever = HybridRetriever(index, limits=limits)
        candidate_sets = _do_retrieve(
            requirements,
            index,
            retriever=retriever,
            limits=limits,
            trace_events=trace_events,
        )

        total_candidates = sum(len(cs.all_candidate_ids) for cs in candidate_sets.values())
        logger.info(
            "retrieve_candidates: %d condition(s), %d total candidates",
            len(candidate_sets),
            total_candidates,
        )

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "success",
            "conditions": len(candidate_sets),
            "total_candidates": total_candidates,
        })

        return {
            "candidate_sets": candidate_sets,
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
            "candidate_sets": {},
            "failed_stage": stage,
            "errors": [error_record],
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []),
        }
