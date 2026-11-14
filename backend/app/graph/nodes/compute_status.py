"""
backend/app/graph/nodes/compute_status.py
==========================================
Graph node 9: Deterministic status computation.

Computes final verification statuses for all requirements and conditions
using the existing Phase 4 status engine. The LLM NEVER sets statuses.
All statuses emerge from validated evidence links and actual test outcomes.

On success writes:
  - requirement_verifications: list[RequirementVerification]

On failure: appends to errors, sets failed_stage.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any

from backend.app.status.engine import compute_condition_status, compute_requirement_status
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    route_on_deadline_or_cancelled,
)
from backend.app.schemas import (
    CandidateSet,
    RequirementVerification,
    ValidatedLink,
)

logger = logging.getLogger(__name__)


def node_compute_status(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 9: Compute deterministic requirement verification statuses.

    Reads:  requirements, validated_links, test_results, candidate_sets
    Writes: requirement_verifications, trace_events, errors (on failure)
    """
    stage = "compute_status"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    try:
        # Enforce deadline and cancellation before doing work
        check_deadline_or_cancelled(state, stage)

        requirements = state.get("requirements") or []
        validated_links: list[ValidatedLink] = state.get("validated_links") or []
        test_results = state.get("test_results")
        candidate_sets: dict[str, CandidateSet] = state.get("candidate_sets") or {}

        # Index links by condition_id for O(1) lookup
        links_by_cond: dict[str, list[ValidatedLink]] = {}
        for link in validated_links:
            links_by_cond.setdefault(link.condition_id, []).append(link)

        requirement_verifications: list[RequirementVerification] = []

        for req in requirements:
            cond_verifs = []
            for cond in req.conditions:
                cond_links = links_by_cond.get(cond.id, [])
                c_cand = candidate_sets.get(cond.id)
                cand_ids = c_cand.all_candidate_ids if c_cand else []

                c_verif = compute_condition_status(
                    condition=cond,
                    links=cond_links,
                    test_results=test_results,
                    is_ambiguous=req.ambiguity_blocked,
                )
                c_verif.candidate_evidence_ids = cand_ids
                cond_verifs.append(c_verif)

            req_verif = compute_requirement_status(req, cond_verifs)
            requirement_verifications.append(req_verif)

        from backend.app.schemas import RequirementStatus
        verified_count = sum(1 for r in requirement_verifications if r.status == RequirementStatus.VERIFIED)
        failed_count = sum(1 for r in requirement_verifications if r.status == RequirementStatus.FAILED)
        unverified_count = sum(1 for r in requirement_verifications if r.status == RequirementStatus.UNVERIFIED)

        logger.info(
            "compute_status: %d Verified, %d Failed, %d Unverified",
            verified_count, failed_count, unverified_count,
        )

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "success",
            "verified": verified_count,
            "failed": failed_count,
            "unverified": unverified_count,
        })

        return {
            "requirement_verifications": requirement_verifications,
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
            "requirement_verifications": [],
            "failed_stage": stage,
            "errors": [error_record],
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []),
        }
