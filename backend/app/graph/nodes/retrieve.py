"""
backend/app/graph/nodes/retrieve.py
===================================
Candidate retrieval node (Node 4 in the pipeline).

Performs deterministic hybrid retrieval (BM25 lexical search, AST structural
expansion, and Reciprocal Rank Fusion) for each acceptance condition across
the repository index.

Invariants:
  - Every verifiable condition receives a deterministic, bounded CandidateSet.
  - Candidate ordering is strictly deterministic across repeated runs.
  - Strict caps per evidence kind (<=6 tests, <=5 symbols, <=3 docs) are enforced.
  - Documentation is retrieved only as context; documentation never counts as proof.
  - Safe against missing evidence, empty repositories, and empty condition sets.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from backend.app.inspector.ast_inspector import RepositoryIndex
from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.retrieval.retriever import HybridRetriever
from backend.app.schemas import CandidateSet, Condition, Requirement

logger = logging.getLogger(__name__)


def retrieve_candidates(
    requirements: list[Requirement],
    index: RepositoryIndex,
    *,
    retriever: Optional[HybridRetriever] = None,
    limits: Optional[JobLimits] = None,
    trace_events: Optional[list] = None,
) -> dict[str, CandidateSet]:
    """
    Retrieve ranked, bounded candidate evidence for each condition in requirements.

    Args:
        requirements: List of validated Requirement objects (e.g. from extract_requirements).
        index: Repository AST index produced by inspect_repository.
        retriever: Optional pre-built HybridRetriever instance.
        limits: Configured resource/candidate limits.
        trace_events: Optional list to append trace events for auditability.

    Returns:
        Mapping of condition_id -> CandidateSet.
    """
    effective_limits = limits or DEFAULT_LIMITS
    effective_retriever = retriever or HybridRetriever(index, limits=effective_limits)

    candidate_sets: dict[str, CandidateSet] = {}
    total_candidates_count = 0
    max_total_items = getattr(effective_limits, "max_total_retrieval_items", 400)

    for req in requirements:
        for cond in req.conditions:
            cand = effective_retriever.retrieve_candidates_for_condition(
                condition=cond,
                requirement=req,
            )
            candidate_sets[cond.id] = cand
            total_candidates_count += len(cand.all_candidate_ids)

            if trace_events is not None:
                trace_events.append({
                    "type": "candidates_retrieved",
                    "stage": "retrieve_candidates",
                    "req_id": req.id,
                    "condition_id": cond.id,
                    "test_count": len(cand.test_ids),
                    "symbol_count": len(cand.symbol_ids),
                    "doc_count": len(cand.doc_ids),
                    "top_candidates": cand.all_candidate_ids[:5],
                })

    logger.info(
        "Candidate retrieval completed: %d condition(s), %d total candidate references (cap=%d)",
        len(candidate_sets),
        total_candidates_count,
        max_total_items,
    )

    return candidate_sets
