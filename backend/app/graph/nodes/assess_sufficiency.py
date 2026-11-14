"""
backend/app/graph/nodes/assess_sufficiency.py
=============================================
Graph node 7: Deterministic sufficiency router.

Inspects validated_links and test_results to determine whether the
investigation loop should be triggered (Phase 9) or whether we should
proceed directly to compute_status (Phase 7 baseline).

In Phase 7 (max_investigations=0), this ALWAYS routes to "done".
In Phase 9 (max_investigations > 0), this routes to "continue" when
verifiable conditions remain unresolved and the iteration budget allows,
respecting any termination reason recorded by the investigate node.

This is a pure deterministic function: no LLM calls.

Returns a routing decision string, not state updates.
The actual routing is done via a conditional edge in build.py.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any

from backend.app.schemas import ValidatedLink, TestResults
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    route_on_deadline_or_cancelled,
)

logger = logging.getLogger(__name__)

# Route constants
ROUTE_DONE = "done"
ROUTE_CONTINUE = "continue"  # Reserved for Phase 9 investigation loop


def node_assess_sufficiency(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 7: Assess evidence sufficiency and record termination reason.

    Reads:  validated_links, test_results, max_investigations, requirements,
            investigation_iteration, investigation_termination_reason
    Writes: trace_events (appended), _assess_route

    The conditional edge on this node reads state["_assess_route"] to decide
    where to go. In Phase 7 baseline (max_investigations=0), always "done".

    Routing logic:
      1. If investigate already recorded a termination reason -> done.
      2. If max_investigations == 0 -> done (baseline).
      3. If no unresolved verifiable conditions -> done.
      4. If iteration cap reached -> done.
      5. Otherwise -> continue (investigation loop).
    """
    stage = "assess_sufficiency"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    stage = "assess_sufficiency"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    try:
        # Enforce deadline and cancellation before doing work
        check_deadline_or_cancelled(state, stage)

        max_investigations: int = state.get("max_investigations", 0)
        validated_links: list[ValidatedLink] = state.get("validated_links") or []
        requirements = state.get("requirements") or []
        investigation_termination_reason = state.get("investigation_termination_reason")
        iteration: int = state.get("investigation_iteration", 0)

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

        # 1. If the investigate node already decided to stop, respect it.
        if investigation_termination_reason is not None:
            termination_reason = f"investigation_stopped:{investigation_termination_reason}"
            route = ROUTE_DONE

        # 2. Baseline: no investigation budget.
        elif max_investigations == 0:
            termination_reason = "baseline_no_investigations"
            route = ROUTE_DONE

        # 3. No unresolved conditions.
        elif not unresolved:
            termination_reason = "all_resolved"
            route = ROUTE_DONE

        # 4. Iteration cap reached.
        elif iteration >= max_investigations:
            termination_reason = "iteration_cap"
            route = ROUTE_DONE

        # 5. Phase 9: unresolved conditions remain and budget allows -> continue.
        else:
            termination_reason = None
            route = ROUTE_CONTINUE

        logger.info(
            "assess_sufficiency: route=%s, reason=%s, unresolved=%d, covered=%d, "
            "iteration=%d, max_investigations=%d",
            route, termination_reason, len(unresolved), len(covered_cond_ids),
            iteration, max_investigations,
        )

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": route,
            "termination_reason": termination_reason,
            "unresolved_count": len(unresolved),
            "covered_count": len(covered_cond_ids),
            "iteration": iteration,
            "max_investigations": max_investigations,
        })

        return {
            "_assess_route": route,
            "investigation_termination_reason": termination_reason,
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


def route_after_assess(state: dict[str, Any]) -> str:
    """
    Conditional edge function: reads _assess_route from state.
    Returns 'done' or 'continue'.
    """
    return state.get("_assess_route", ROUTE_DONE)
