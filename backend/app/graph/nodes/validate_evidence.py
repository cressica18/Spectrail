"""
backend/app/graph/nodes/validate_evidence.py
=============================================
Graph node 6: Deterministic evidence claim validation.

Applies strict validation rules to every proposed claim from link_evidence:
- Exact ID resolution (evidence_id must exist in index)
- Kind match (only TEST items can be asserts-relation covering evidence)
- Assertion quote validation (quote must substring-match an extracted assertion)
- Condition ID existence check

This is a pure deterministic function: no LLM calls, no randomness.
Any claim that fails validation is recorded as a RejectedClaim with a
reason code and detail message.

On success writes:
  - validated_links: list[ValidatedLink]
  - rejected_claims: list[RejectedClaim]

On failure: falls back to empty lists, appends to errors.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any

from backend.app.retrieval.linker import validate_proposed_claim
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    route_on_deadline_or_cancelled,
)
from backend.app.schemas import RejectedClaim, ValidatedLink

logger = logging.getLogger(__name__)


def node_validate_evidence(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 6: Validate proposed evidence claims against the index.

    Reads:  proposed_claims, index, requirements
    Writes: validated_links, rejected_claims, trace_events, errors (on failure)
    """
    stage = "validate_evidence"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    try:
        # Enforce deadline and cancellation before doing work
        check_deadline_or_cancelled(state, stage)

        proposed_claims: list[dict] = state.get("proposed_claims") or []
        index = state.get("index")
        requirements = state.get("requirements") or []

        if index is None:
            raise ValueError("index not set — index_repo must run first")

        known_cond_ids = {c.id for req in requirements for c in req.conditions}

        validated_links: list[ValidatedLink] = []
        rejected_claims: list[RejectedClaim] = []

        for claim in proposed_claims:
            v_link, r_claim = validate_proposed_claim(
                condition_id=claim.get("condition_id", ""),
                evidence_id=claim.get("evidence_id", ""),
                relation=claim.get("relation", "asserts"),
                assertion_quote=claim.get("assertion_quote"),
                index=index,
                known_condition_ids=known_cond_ids,
                proposed_line_range=claim.get("line_range"),
            )
            if v_link:
                validated_links.append(v_link)
            if r_claim:
                rejected_claims.append(r_claim)

        logger.info(
            "validate_evidence: %d validated, %d rejected (from %d proposed)",
            len(validated_links),
            len(rejected_claims),
            len(proposed_claims),
        )

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "success",
            "validated_count": len(validated_links),
            "rejected_count": len(rejected_claims),
        })

        return {
            "validated_links": validated_links,
            "rejected_claims": rejected_claims,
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
            "validated_links": [],
            "rejected_claims": [],
            "failed_stage": stage,
            "errors": [error_record],
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []),
        }
