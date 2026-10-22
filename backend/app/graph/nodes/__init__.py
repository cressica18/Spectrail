"""
backend/app/graph/nodes/__init__.py
===================================
Pipeline graph nodes for SpecTrail.
"""

from backend.app.graph.nodes.extract import extract_requirements
from backend.app.graph.nodes.retrieve import retrieve_candidates

# Phase 7 graph nodes
from backend.app.graph.nodes.ingest import node_ingest
from backend.app.graph.nodes.index_repo import node_index_repo
from backend.app.graph.nodes.extract_requirements import node_extract_requirements
from backend.app.graph.nodes.run_tests import node_run_tests
from backend.app.graph.nodes.retrieve_candidates import node_retrieve_candidates
from backend.app.graph.nodes.link_evidence import node_link_evidence
from backend.app.graph.nodes.validate_evidence import node_validate_evidence
from backend.app.graph.nodes.assess_sufficiency import node_assess_sufficiency, route_after_assess
from backend.app.graph.nodes.investigate import node_investigate
from backend.app.graph.nodes.compute_status import node_compute_status
from backend.app.graph.nodes.build_report import node_build_report
from backend.app.graph.nodes.finalize_partial import node_finalize_partial

__all__ = [
    "extract_requirements",
    "retrieve_candidates",
    # Phase 7 graph nodes
    "node_ingest",
    "node_index_repo",
    "node_extract_requirements",
    "node_run_tests",
    "node_retrieve_candidates",
    "node_link_evidence",
    "node_validate_evidence",
    "node_assess_sufficiency",
    "route_after_assess",
    # Phase 9 investigation node
    "node_investigate",
    "node_compute_status",
    "node_build_report",
    "node_finalize_partial",
]
