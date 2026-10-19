"""
backend/app/retrieval/structural.py
==================================
Structural code relationship scoring.
Exploits AST links between test cases and source symbols (call graphs, route handlers,
endpoint literals, and shared qualnames).
"""

from __future__ import annotations

from backend.app.inspector.ast_inspector import RepositoryIndex
from backend.app.schemas import EvidenceItem, EvidenceKind


def score_structural_links(
    seed_symbol_ids: list[str],
    index: RepositoryIndex,
) -> list[tuple[str, float]]:
    """Score tests structurally linked to the given seed symbols.

    Symbols higher in the seed list contribute more structural weight.
    Returns ranked list of (test_id, score).
    """
    test_scores: dict[str, float] = {}

    for rank_idx, sym_id in enumerate(seed_symbol_ids):
        rank_weight = 1.0 / (rank_idx + 1)
        linked_tests = index.symbol_to_test_links.get(sym_id, [])
        for t_id in linked_tests:
            test_scores[t_id] = test_scores.get(t_id, 0.0) + rank_weight

    return sorted(test_scores.items(), key=lambda x: x[1], reverse=True)


def score_symbols_from_tests(
    seed_test_ids: list[str],
    index: RepositoryIndex,
) -> list[tuple[str, float]]:
    """Score symbols structurally linked to the given seed tests.

    Tests higher in the seed list contribute more structural weight.
    Returns ranked list of (symbol_id, score).
    """
    symbol_scores: dict[str, float] = {}

    for rank_idx, t_id in enumerate(seed_test_ids):
        rank_weight = 1.0 / (rank_idx + 1)
        linked_symbols = index.test_to_symbol_links.get(t_id, [])
        for s_id in linked_symbols:
            symbol_scores[s_id] = symbol_scores.get(s_id, 0.0) + rank_weight

    return sorted(symbol_scores.items(), key=lambda x: x[1], reverse=True)
