"""
backend/app/retrieval/structural.py
=====================================
Structural code relationship scoring.
Exploits AST links between test cases and source symbols (call graphs, route handlers,
endpoint literals, and shared qualnames).
"""

from __future__ import annotations

from collections import deque

from backend.app.inspector.ast_inspector import RepositoryIndex
from backend.app.schemas import EvidenceItem, EvidenceKind

# Call-graph expansion: how many interprocedural hops to traverse and the
# per-hop decay applied to structural weight. Values kept intentionally low
# so call-graph expansion only supplements direct test<->symbol links.
CALL_GRAPH_MAX_HOPS = 2
CALL_GRAPH_HOP_DECAY = 0.5


def _call_graph_neighbors(symbol_id: str, index: RepositoryIndex) -> list[str]:
    """Direct interprocedural neighbors (callees + callers) of a symbol."""
    return list(index.call_graph.get(symbol_id, [])) + list(
        index.call_graph_reverse.get(symbol_id, [])
    )


def _bfs_call_graph(
    seed_id: str,
    index: RepositoryIndex,
    max_hops: int,
) -> list[tuple[str, int]]:
    """BFS over the call graph from seed_id up to max_hops.

    Returns list of (neighbor_id, distance) for distance in 1..max_hops.
    """
    results: list[tuple[str, int]] = []
    visited: set[str] = {seed_id}
    queue: deque[tuple[str, int]] = deque([(seed_id, 0)])
    while queue:
        current, dist = queue.popleft()
        if dist >= max_hops:
            continue
        for nbr in _call_graph_neighbors(current, index):
            if nbr in visited:
                continue
            visited.add(nbr)
            ndist = dist + 1
            results.append((nbr, ndist))
            queue.append((nbr, ndist))
    return results


def score_structural_links(
    seed_symbol_ids: list[str],
    index: RepositoryIndex,
) -> list[tuple[str, float]]:
    """Score tests structurally linked to the given seed symbols.

    Symbols higher in the seed list contribute more structural weight.
    Tests linked to symbols reachable via the interprocedural call graph
    (1-2 hops) are also scored at a decayed weight.
    Returns ranked list of (test_id, score).
    """
    test_scores: dict[str, float] = {}

    for rank_idx, sym_id in enumerate(seed_symbol_ids):
        rank_weight = 1.0 / (rank_idx + 1)

        # Direct test<->symbol links.
        for t_id in index.symbol_to_test_links.get(sym_id, []):
            test_scores[t_id] = test_scores.get(t_id, 0.0) + rank_weight

        # Call-graph expansion: tests linked to caller/callee symbols.
        for nbr_id, dist in _bfs_call_graph(sym_id, index, CALL_GRAPH_MAX_HOPS):
            expansion_weight = rank_weight * (CALL_GRAPH_HOP_DECAY ** dist)
            for t_id in index.symbol_to_test_links.get(nbr_id, []):
                test_scores[t_id] = test_scores.get(t_id, 0.0) + expansion_weight

    return sorted(test_scores.items(), key=lambda x: x[1], reverse=True)


def score_symbols_from_tests(
    seed_test_ids: list[str],
    index: RepositoryIndex,
) -> list[tuple[str, float]]:
    """Score symbols structurally linked to the given seed tests.

    Tests higher in the seed list contribute more structural weight.
    Symbols linked to tests that are themselves reachable via the
    interprocedural call graph are scored at a decayed weight.
    Returns ranked list of (symbol_id, score).
    """
    symbol_scores: dict[str, float] = {}

    for rank_idx, t_id in enumerate(seed_test_ids):
        rank_weight = 1.0 / (rank_idx + 1)
        linked_symbols = index.test_to_symbol_links.get(t_id, [])
        for s_id in linked_symbols:
            symbol_scores[s_id] = symbol_scores.get(s_id, 0.0) + rank_weight

    return sorted(symbol_scores.items(), key=lambda x: x[1], reverse=True)
