"""
backend/app/retrieval/fusion.py
==============================
Reciprocal Rank Fusion (RRF) and candidate bounding.
Combines BM25 lexical ranking and structural graph links into a unified,
deterministic candidate ranking per acceptance condition.
"""

from __future__ import annotations

from typing import Sequence

RRF_K = 60.0


def reciprocal_rank_fusion(
    ranked_lists: Sequence[list[tuple[str, float]]],
    weights: Sequence[float] | None = None,
) -> list[tuple[str, float]]:
    """Compute Reciprocal Rank Fusion over multiple ranked result lists.

    Formula: RRF_score(d) = sum_i( weight_i / (K + rank_i(d)) )
    where rank_i is 1-based.
    """
    if not ranked_lists:
        return []

    if weights is None:
        weights = [1.0] * len(ranked_lists)

    scores: dict[str, float] = {}

    for r_list, weight in zip(ranked_lists, weights):
        for rank_zero, (doc_id, _) in enumerate(r_list):
            rank = rank_zero + 1  # 1-based rank
            rrf_val = weight / (RRF_K + rank)
            scores[doc_id] = scores.get(doc_id, 0.0) + rrf_val

    # Sort descending by RRF score, breaking ties by doc_id for determinism
    sorted_items = sorted(scores.items(), key=lambda x: (x[1], x[0]), reverse=True)
    return sorted_items


def filter_and_cap_candidates(
    ranked_candidates: list[tuple[str, float]],
    cap: int,
    min_score: float = 0.0,
) -> list[tuple[str, float]]:
    """Apply score threshold and strict capacity caps per evidence kind."""
    filtered = [c for c in ranked_candidates if c[1] >= min_score]
    return filtered[:cap]
