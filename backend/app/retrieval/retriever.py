"""
backend/app/retrieval/retriever.py
=================================
Hybrid code retriever combining separate BM25 indices, AST structural link
expansion, and Reciprocal Rank Fusion.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from backend.app.inspector.ast_inspector import RepositoryIndex
from backend.app.retrieval.bm25 import BM25Index, build_field_weighted_tokens
from backend.app.retrieval.fusion import filter_and_cap_candidates, reciprocal_rank_fusion
from backend.app.retrieval.structural import (
    score_structural_links,
    score_symbols_from_tests,
)
from backend.app.schemas import Condition, EvidenceItem, EvidenceKind, Requirement

CAP_TESTS = 6
CAP_SYMBOLS = 5
CAP_DOCS = 3


class CandidateSet(BaseModel):
    condition_id: str
    test_ids: list[str] = Field(default_factory=list)
    symbol_ids: list[str] = Field(default_factory=list)
    doc_ids: list[str] = Field(default_factory=list)
    scores: dict[str, float] = Field(default_factory=dict)
    all_candidate_ids: list[str] = Field(default_factory=list)


class HybridRetriever:
    """Orchestrates multi-index lexical search, AST structural expansion, and fusion."""

    def __init__(self, index: RepositoryIndex) -> None:
        self.index = index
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

        # 4. Filter and cap
        capped_tests = filter_and_cap_candidates(fused_tests, cap=CAP_TESTS)
        capped_symbols = filter_and_cap_candidates(fused_symbols, cap=CAP_SYMBOLS)
        capped_docs = filter_and_cap_candidates(lexical_docs, cap=CAP_DOCS)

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

        # Interleave candidates (test, symbol, doc) so both tests and symbols surface in top ranks
        all_ids: list[str] = []
        max_len = max(len(test_ids), len(symbol_ids), len(doc_ids)) if (test_ids or symbol_ids or doc_ids) else 0
        for i in range(max_len):
            if i < len(test_ids):
                all_ids.append(test_ids[i])
            if i < len(symbol_ids):
                all_ids.append(symbol_ids[i])
            if i < len(doc_ids):
                all_ids.append(doc_ids[i])

        return CandidateSet(
            condition_id=condition.id,
            test_ids=test_ids,
            symbol_ids=symbol_ids,
            doc_ids=doc_ids,
            scores=scores_map,
            all_candidate_ids=all_ids,
        )
