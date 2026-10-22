"""
backend/app/graph/nodes/assess_sufficiency.py
==============================================
Graph node 7: Deterministic sufficiency router.

Inspects validated_links and test_results to determine whether the
investigation loop should be triggered (Phase 9) or whether we should
proceed directly to compute_status (Phase 7 baseline).

In Phase 7 (max_investigations=0), this ALWAYS routes to "done".
In Phase 9, this will route to "continue" when unresolved conditions exist
and the iteration budget allows.

This is a pure deterministic function: no LLM calls.

Returns a routing decision string, not state updates.
The actual routing is done via a conditional edge in build.py.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any

from backend.app.schemas import ValidatedLink, TestResults

logger = logging.getLogger(__name__)

# Route constants
ROUTE_DONE = "done"
ROUTE_CONTINUE = "continue"  # Reserved for Phase 9 investigation loop


def node_assess_sufficiency(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 7: Assess evidence sufficiency and record termination reason.

    Reads:  validated_links, test_results, max_investigations, requirements
    Writes: trace_events (appended)

    The conditional edge on this node reads state["_assess_route"] to decide
    where to go. In Phase 7 baseline (max_investigations=0), always "done".
    """
    stage = "assess_sufficiency"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    max_investigations: int = state.get("max_investigations", 0)
    validated_links: list[ValidatedLink] = state.get("validated_links") or []
    requirements = state.get("requirements") or []

    # Determine unresolved conditions (those with no asserts-relation link)
    covered_cond_ids = {l.condition_id for l in validated_links if l.relation == "asserts"}
    all_verifiable_cond_ids = {
        cond.id
        for req in requirements
        if not req.ambiguity_blocked
        for cond in req.conditions
    }
    unresolved = all_verifiable_cond_ids - covered_cond_ids

    termination_reason: str
    route: str

    if max_investigations == 0:
        termination_reason = "baseline_no_investigations"
        route = ROUTE_DONE
    elif not unresolved:
        termination_reason = "all_resolved"
        route = ROUTE_DONE
    else:
        # Phase 9: would check iteration budget, stall detection, etc.
        # For Phase 7: always done (max_investigations guard above handles it)
        termination_reason = "baseline_fallthrough"
        route = ROUTE_DONE

    logger.info(
        "assess_sufficiency: route=%s, reason=%s, unresolved=%d, covered=%d",
        route, termination_reason, len(unresolved), len(covered_cond_ids),
    )

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_end",
        "stage": stage,
        "outcome": route,
        "termination_reason": termination_reason,
        "unresolved_count": len(unresolved),
        "covered_count": len(covered_cond_ids),
    })

    return {
        "_assess_route": route,
        "trace_events": trace_events,
        "completed_stages": state.get("completed_stages", []) + [stage],
        "errors": [],
    }


def route_after_assess(state: dict[str, Any]) -> str:
    """
    Conditional edge function: reads _assess_route from state.
    Returns 'done' or 'continue'.
    """
    return state.get("_assess_route", ROUTE_DONE)
