"""
backend/app/graph/build.py
===========================
LangGraph StateGraph builder for the SpecTrail verification pipeline.

Assembles all Phase 7 nodes into a typed StateGraph with:
- Sequential ingestion → indexing
- Parallel branches: extract_requirements || run_tests
- Fan-in → retrieve_candidates → link_evidence → validate_evidence
- Conditional routing from assess_sufficiency (always "done" in baseline)
- compute_status → build_report → END
- Error routing: any failed_stage → finalize_partial → END

Phase 9 will add the investigation loop by wiring the "continue" route
from assess_sufficiency to the investigate node.

Usage:
    graph = build_graph()          # Compiled LangGraph app
    result = graph.invoke(state)   # Run end-to-end
"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.graph import StateGraph, END, START

from backend.app.graph.state import GraphState
from backend.app.graph.nodes.ingest import node_ingest
from backend.app.graph.nodes.index_repo import node_index_repo
from backend.app.graph.nodes.extract_requirements import node_extract_requirements
from backend.app.graph.nodes.run_tests import node_run_tests
from backend.app.graph.nodes.retrieve_candidates import node_retrieve_candidates
from backend.app.graph.nodes.link_evidence import node_link_evidence
from backend.app.graph.nodes.validate_evidence import node_validate_evidence
from backend.app.graph.nodes.assess_sufficiency import (
    node_assess_sufficiency,
    route_after_assess,
    ROUTE_DONE,
    ROUTE_CONTINUE,
)
from backend.app.graph.nodes.compute_status import node_compute_status
from backend.app.graph.nodes.build_report import node_build_report
from backend.app.graph.nodes.finalize_partial import node_finalize_partial
from backend.app.graph.nodes.investigate import node_investigate

logger = logging.getLogger(__name__)


import time

def _route_on_failure(state: dict[str, Any]) -> str:
    """
    Conditional edge: if a failed_stage is set or job deadline exceeded,
    route to finalize_partial. Otherwise proceed to the next node.
    """
    if state.get("failed_stage"):
        return "finalize_partial"
    deadline = state.get("deadline")
    if deadline and time.time() > deadline:
        state["failed_stage"] = "timeout"
        state["errors"] = (state.get("errors") or []) + [{
            "stage": "pipeline",
            "error": "Job deadline exceeded (max_job_duration_seconds)",
        }]
        return "finalize_partial"
    return "continue"


def build_graph() -> Any:
    """
    Build and compile the SpecTrail verification StateGraph.

    Topology (Phase 7 baseline; Phase 9 investigation loop wired below):

        START
          │
        ingest ──(error)──────────────────────────────────────────┐
          │                                                        │
        index_repo ──(error)─────────────────────────────────────┤
          │                                                        │
          ├──── extract_requirements ──(error / join)───┐         │
          │                                             ▼         │
          └──── run_tests ─────────────────────(join)─> │         │
                                                        ▼         │
                                            retrieve_candidates   │
                                                        │         │
                                                    link_evidence   │
                                                        │         │
                                               validate_evidence    │
                                                        │         │
                                              assess_sufficiency    │
                                                (done/continue)     │
                                                        │         │
                                              compute_status    ◄───┘ (done)
                                                        │         │
                                              build_report      │
                                                        │         │
                                                       END        │
                                                                   │
                                              investigate   ◄─────┘ (continue)
                                                        │
                                                    link_evidence   (loop back)
                                                        │
                                               validate_evidence    │
                                                        │
                                              assess_sufficiency   (re-check)
                                                        │
                                              finalize_partial  ◄───┘ (error from any node)
                                                        │
                                                       END
                                                        │
                                                link_evidence       │
                                                        │
                                               validate_evidence    │
                                                        │
                                              assess_sufficiency  (loop back)
    """
    builder = StateGraph(GraphState)

    # --- Add nodes ---
    builder.add_node("ingest", node_ingest)
    builder.add_node("index_repo", node_index_repo)
    builder.add_node("extract_requirements", node_extract_requirements)
    builder.add_node("run_tests", node_run_tests)
    builder.add_node("retrieve_candidates", node_retrieve_candidates)
    builder.add_node("link_evidence", node_link_evidence)
    builder.add_node("validate_evidence", node_validate_evidence)
    builder.add_node("assess_sufficiency", node_assess_sufficiency)
    builder.add_node("investigate", node_investigate)
    builder.add_node("compute_status", node_compute_status)
    builder.add_node("build_report", node_build_report)
    builder.add_node("finalize_partial", node_finalize_partial)

    # --- Entry ---
    builder.add_edge(START, "ingest")

    # --- ingest → index_repo (with error routing) ---
    builder.add_conditional_edges(
        "ingest",
        _route_on_failure,
        {"continue": "index_repo", "finalize_partial": "finalize_partial"},
    )

    # --- index_repo → parallel branches ---
    builder.add_conditional_edges(
        "index_repo",
        _route_on_failure,
        {
            "continue": "extract_requirements",
            "finalize_partial": "finalize_partial",
        },
    )
    # Also fan out to run_tests (parallel with extract_requirements)
    # Note: LangGraph does not support true parallel fan-out from a single node
    # via add_edge to multiple targets in the same call. We implement the
    # "parallel" branches by running them sequentially after index_repo,
    # since they read disjoint state fields (requirements_text vs repo_dir).
    # True parallelism would require asyncio and send(). For Phase 7 baseline,
    # sequential execution is correct and deterministic.
    builder.add_conditional_edges(
        "extract_requirements",
        _route_on_failure,
        {"continue": "run_tests", "finalize_partial": "finalize_partial"},
    )

    # --- run_tests → retrieve_candidates (join point) ---
    # run_tests never fails the pipeline — errors go to fallback TestResults,
    # not to finalize_partial.
    builder.add_edge("run_tests", "retrieve_candidates")

    # --- retrieve_candidates → link_evidence ---
    builder.add_conditional_edges(
        "retrieve_candidates",
        _route_on_failure,
        {"continue": "link_evidence", "finalize_partial": "finalize_partial"},
    )

    # --- link_evidence → validate_evidence ---
    builder.add_conditional_edges(
        "link_evidence",
        _route_on_failure,
        {"continue": "validate_evidence", "finalize_partial": "finalize_partial"},
    )

    # --- validate_evidence → assess_sufficiency ---
    builder.add_conditional_edges(
        "validate_evidence",
        _route_on_failure,
        {"continue": "assess_sufficiency", "finalize_partial": "finalize_partial"},
    )

    # --- assess_sufficiency: conditional routing (done/continue) ---
    builder.add_conditional_edges(
        "assess_sufficiency",
        route_after_assess,
        {
            ROUTE_DONE: "compute_status",
            ROUTE_CONTINUE: "investigate",  # Phase 9: investigation loop
        },
    )

    # --- investigate → link_evidence (re-link with new candidates) ---
    builder.add_conditional_edges(
        "investigate",
        _route_on_failure,
        {"continue": "link_evidence", "finalize_partial": "finalize_partial"},
    )

    # --- compute_status → build_report ---
    builder.add_conditional_edges(
        "compute_status",
        _route_on_failure,
        {"continue": "build_report", "finalize_partial": "finalize_partial"},
    )

    # --- Terminal edges ---
    builder.add_edge("build_report", END)
    builder.add_edge("finalize_partial", END)

    return builder.compile()
