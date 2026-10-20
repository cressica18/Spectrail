"""
backend/app/retrieval/retriever.py
=================================
Hybrid code retriever combining separate BM25 indices, AST structural link
expansion, and Reciprocal Rank Fusion.
"""

from __future__ import annotations

from backend.app.inspector.ast_inspector import RepositoryIndex
from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.retrieval.bm25 import BM25Index, build_field_weighted_tokens
from backend.app.retrieval.fusion import filter_and_cap_candidates, reciprocal_rank_fusion
from backend.app.retrieval.structural import (
    score_structural_links,
    score_symbols_from_tests,
)
from backend.app.schemas import (
    CandidateSet,
    Condition,
    EvidenceItem,
    EvidenceKind,
    Requirement,
)

CAP_TESTS = 6
CAP_SYMBOLS = 5
CAP_DOCS = 3


class HybridRetriever:
    """Orchestrates multi-index lexical search, AST structural expansion, and fusion."""

    def __init__(self, index: RepositoryIndex, limits: JobLimits | None = None) -> None:
        self.index = index
        self.limits = limits or DEFAULT_LIMITS
        self.test_index = BM25Index()
        self.symbol_index = BM25Index()
        self.doc_index = BM25Index()
        self._build_indices()

    def _build_indices(self) -> None:
        tests = self.index.get_tests()
        symbols = self.index.get_symbols()
        docs = self.index.get_docs()

        self.test_index.index_documents(
            [(t.id, build_field_weighted_tokens(t)) for t in tests]
        )
        self.symbol_index.index_documents(
            [(s.id, build_field_weighted_tokens(s)) for s in symbols]
        )
        self.doc_index.index_documents(
            [(d.id, build_field_weighted_tokens(d)) for d in docs]
        )

    def retrieve_candidates_for_condition(
        self,
        condition: Condition,
        requirement: Requirement | None = None,
    ) -> CandidateSet:
        """Retrieve bounded, ranked candidates for an individual acceptance condition."""
        # Formulate query: combine requirement context and condition description
        query_parts = []
        if requirement:
            query_parts.append(requirement.title)
        query_parts.append(condition.description)
        if condition.source_phrase:
            query_parts.append(condition.source_phrase)
        query_text = " ".join(query_parts)

        # 1. Lexical retrieval
        lexical_tests = self.test_index.query(query_text, top_k=15)
        lexical_symbols = self.symbol_index.query(query_text, top_k=15)
        lexical_docs = self.doc_index.query(query_text, top_k=5)

        # 2. Structural expansion
        top_symbol_seeds = [s[0] for s in lexical_symbols[:3]]
        structural_tests = score_structural_links(top_symbol_seeds, self.index)

        top_test_seeds = [t[0] for t in lexical_tests[:3]]
        structural_symbols = score_symbols_from_tests(top_test_seeds, self.index)

        # 3. Reciprocal Rank Fusion
        fused_tests = reciprocal_rank_fusion(
            [lexical_tests, structural_tests],
            weights=[1.0, 0.4],
        )
        fused_symbols = reciprocal_rank_fusion(
            [lexical_symbols, structural_symbols],
            weights=[1.0, 0.4],
        )

        # 4. Filter and cap using configured job limits
        cap_tests = getattr(self.limits, "max_candidates_tests", CAP_TESTS)
        cap_symbols = getattr(self.limits, "max_candidates_symbols", CAP_SYMBOLS)
        cap_docs = getattr(self.limits, "max_candidates_docs", CAP_DOCS)

        capped_tests = filter_and_cap_candidates(fused_tests, cap=cap_tests)
        capped_symbols = filter_and_cap_candidates(fused_symbols, cap=cap_symbols)
        capped_docs = filter_and_cap_candidates(lexical_docs, cap=cap_docs)

        scores_map: dict[str, float] = {}
        for ev_id, score in capped_tests:
            scores_map[ev_id] = round(score, 4)
        for ev_id, score in capped_symbols:
            scores_map[ev_id] = round(score, 4)
        for ev_id, score in capped_docs:
            scores_map[ev_id] = round(score, 4)

        test_ids = [t[0] for t in capped_tests]
        symbol_ids = [s[0] for s in capped_symbols]
        doc_ids = [d[0] for d in capped_docs]

        # Prioritize test and symbol candidates, then contextual docs, with deduplication
        all_ids: list[str] = []
        seen: set[str] = set()

        max_code_len = max(len(test_ids), len(symbol_ids)) if (test_ids or symbol_ids) else 0
        for i in range(max_code_len):
            if i < len(test_ids) and test_ids[i] not in seen:
                all_ids.append(test_ids[i])
                seen.add(test_ids[i])
            if i < len(symbol_ids) and symbol_ids[i] not in seen:
                all_ids.append(symbol_ids[i])
                seen.add(symbol_ids[i])

        for doc_id in doc_ids:
            if doc_id not in seen:
                all_ids.append(doc_id)
                seen.add(doc_id)

        return CandidateSet(
            condition_id=condition.id,
            test_ids=test_ids,
            symbol_ids=symbol_ids,
            doc_ids=doc_ids,
            scores=scores_map,
            all_candidate_ids=all_ids,
        )

    def format_candidate_snippets(
        self,
        candidate_set: CandidateSet,
        max_lines: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return structured, bounded evidence snippets for candidate IDs."""
        max_lines = max_lines or getattr(self.limits, "max_snippet_lines", 80)
        results: list[dict[str, Any]] = []
        for ev_id in candidate_set.all_candidate_ids:
            item = self.index.items.get(ev_id)
            if not item:
                continue
            content = item.content
            lines = content.splitlines()
            if len(lines) > max_lines:
                content = "\n".join(lines[:max_lines]) + f"\n... [{len(lines) - max_lines} more lines]"
            results.append({
                "evidence_id": item.id,
                "kind": item.kind.value,
                "path": item.path,
                "line_range": (item.start_line, item.end_line) if item.start_line and item.end_line else None,
                "score": candidate_set.scores.get(item.id, 0.0),
                "content": content,
            })
        return results

