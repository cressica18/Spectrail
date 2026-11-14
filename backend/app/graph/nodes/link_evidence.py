"""
backend/app/graph/nodes/link_evidence.py
==========================================
Graph node 5: LLM-based evidence linking (LLM call #2).

Proposes evidence links for each acceptance condition by calling the
Phase 5/6 retrieval + linker. In Phase 7 (baseline, no investigation),
this uses the deterministic retrieval linker directly to propose links
from candidates. The proposed claims are then validated by the
validate_evidence node.

Important: the LLM NEVER sets final statuses. This node only proposes
claims; validate_evidence then applies strict rules to accept or reject.

On success writes:
  - proposed_claims: list[dict] — raw proposed claim dicts for validation

On failure: appends to errors, sets failed_stage.
"""

from __future__ import annotations

import datetime
import logging
from pathlib import Path
from typing import Any

from backend.app.retrieval.retriever import HybridRetriever
from backend.app.retrieval.linker import link_requirements_to_evidence
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    route_on_deadline_or_cancelled,
)
from backend.app.schemas import CandidateSet

logger = logging.getLogger(__name__)


def node_link_evidence(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 5: Propose evidence links using hybrid retrieval linker.

    Reads:  requirements, index, candidate_sets, limits
    Writes: proposed_claims, trace_events, errors (on failure)

    In the baseline (Phase 7, max_investigations=0), this is the
    deterministic BM25+structural linker from Phase 6. For Phase 9,
    this node will also accept LLM-proposed claims from the investigation
    loop. Both paths are validated identically in validate_evidence.
    """
    stage = "link_evidence"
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
        candidate_sets: dict[str, CandidateSet] = state.get("candidate_sets") or {}

        if not requirements:
            raise ValueError("requirements not set — extract_requirements must run first")
        # If injected pre-computed claims were supplied (e.g. adversarial
        # evaluation), preserve and re-validate them on every loop iteration.
        # The deterministic linker is only used when no claims were injected.
        if state.get("injected_proposed_claims") is not None:
            injected_claims = state["injected_proposed_claims"]
            logger.info("Using %d injected proposed_claims, bypassing retrieval linker", len(injected_claims))
            trace_events.append({
                "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
                "type": "node_end",
                "stage": stage,
                "outcome": "injected_claims",
                "proposed_count": len(injected_claims),
            })
            return {
                "proposed_claims": injected_claims,
                "trace_events": trace_events,
                "completed_stages": state.get("completed_stages", []) + [stage],
                "errors": [],
            }

        if index is None:
            raise ValueError("index not set — index_repo must run first")

        retriever = HybridRetriever(index, limits=limits)

        # Use Phase 6 deterministic linker to propose links
        _, validated_links_raw, rejected_claims_raw = link_requirements_to_evidence(
            requirements=requirements,
            index=index,
            retriever=retriever,
            candidate_sets=candidate_sets if candidate_sets else None,
        )

        # Convert to proposed claims dicts (same format accepted by validate_evidence)
        proposed_claims = [
            {
                "condition_id": vl.condition_id,
                "evidence_id": vl.evidence_id,
                "relation": vl.relation,
                "assertion_quote": vl.assertion_quote,
                "line_range": list(vl.line_range) if vl.line_range else None,
            }
            for vl in validated_links_raw
        ]

        logger.info(
            "link_evidence: %d proposed links, %d pre-rejected by linker",
            len(proposed_claims),
            len(rejected_claims_raw),
        )

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "success",
            "proposed_count": len(proposed_claims),
            "pre_rejected_count": len(rejected_claims_raw),
        })

        return {
            "proposed_claims": proposed_claims,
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
            "proposed_claims": [],
            "failed_stage": stage,
            "errors": [error_record],
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []),
        }
