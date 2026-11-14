"""
backend/app/retrieval/bm25.py
=============================
Pure Python Okapi BM25 implementation with sub-token splitting and field weighting.
Maintains separate indices for tests and symbols to prevent symbol docstrings from
drowning out test assertion evidence.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from backend.app.schemas import EvidenceItem, EvidenceKind


def tokenize(text: str) -> list[str]:
    """Tokenize code identifiers and text with snake_case and camelCase splitting."""
    if not text:
        return []

    # 1. Split camelCase: "createOrder" -> "create Order"
    s1 = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    # 2. Split consecutive capitals: "OrdersAPI" -> "Orders API"
    s2 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s1)
    # 3. Replace non-alphanumeric with spaces
    s3 = re.sub(r"[^a-zA-Z0-9_]+", " ", s2)

    tokens: list[str] = []
    for token in s3.split():
        token_lower = token.lower()
        if "_" in token_lower:
            parts = [p for p in token_lower.split("_") if p]
            tokens.extend(parts)
            tokens.append(token_lower)  # also keep full snake_case identifier
        else:
            tokens.append(token_lower)

    # Filter very short tokens except numbers
    return [t for t in tokens if len(t) >= 2 or t.isdigit()]


class BM25Index:
    """Okapi BM25 ranking index over a collection of documents."""

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.doc_ids: list[str] = []
        self.doc_lengths: list[int] = []
        self.avg_doc_len: float = 0.0
        self.doc_term_freqs: list[Counter[str]] = []
        self.doc_freqs: Counter[str] = Counter()
        self.term_to_doc_indices: dict[str, list[int]] = {}
        self.num_docs: int = 0
        self.idf: dict[str, float] = {}

    def index_documents(self, documents: list[tuple[str, list[str]]]) -> None:
        """Index a list of (doc_id, token_list) tuples."""
        self.doc_ids = []
        self.doc_lengths = []
        self.doc_term_freqs = []
        self.doc_freqs = Counter()
        self.term_to_doc_indices = {}
        self.num_docs = len(documents)

        if self.num_docs == 0:
            self.avg_doc_len = 0.0
            return

        total_len = 0
        for doc_id, tokens in documents:
            idx = len(self.doc_ids)
            self.doc_ids.append(doc_id)
            doc_len = len(tokens)
            self.doc_lengths.append(doc_len)
            total_len += doc_len

            tf = Counter(tokens)
            self.doc_term_freqs.append(tf)
            for term in tf:
                self.doc_freqs[term] += 1
                self.term_to_doc_indices.setdefault(term, []).append(idx)

        self.avg_doc_len = total_len / self.num_docs

        # Precompute IDF for all terms
        # Formula: ln(1 + (N - df + 0.5) / (df + 0.5))
        self.idf = {}
        for term, df in self.doc_freqs.items():
            self.idf[term] = math.log(1.0 + (self.num_docs - df + 0.5) / (df + 0.5))

    def query(self, query_text: str, top_k: int = 10) -> list[tuple[str, float]]:
        """Score all documents against query_text and return top_k (doc_id, score) pairs."""
        if self.num_docs == 0:
            return []

        q_tokens = tokenize(query_text)
        if not q_tokens:
            return []

        scores: list[float] = [0.0] * self.num_docs

        for term in q_tokens:
            if term not in self.idf:
                continue
            term_idf = self.idf[term]

            # Only iterate over documents that contain this term (inverted index)
            for i in self.term_to_doc_indices.get(term, []):
                tf = self.doc_term_freqs[i].get(term, 0)
                if tf == 0:
                    continue
                doc_len = self.doc_lengths[i]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (doc_len / self.avg_doc_len))
                scores[i] += term_idf * ((tf * (self.k1 + 1.0)) / denom)

        ranked = sorted(
            [(self.doc_ids[i], scores[i]) for i in range(self.num_docs) if scores[i] > 0.0],
            key=lambda x: x[1],
            reverse=True,
        )
        return ranked[:top_k]


def build_field_weighted_tokens(item: EvidenceItem) -> list[str]:
    """Construct token stream with field weighting for an EvidenceItem."""
    tokens: list[str] = []

    # 1. Identifier / Qualname (Highest weight: 3x)
    name_tokens = tokenize(item.qualname or "")
    tokens.extend(name_tokens * 3)

    # 2. Path (weight: 1x)
    path_tokens = tokenize(item.path)
    tokens.extend(path_tokens)

    # 3. HTTP Endpoints & Status Codes (weight: 3x)
    for ep in item.http_endpoints:
        tokens.extend(tokenize(ep) * 3)
    for sc in item.http_status_codes:
        tokens.extend([str(sc)] * 3)

    # 4. String Literals & Called Names (weight: 2x)
    for s in item.string_literals:
        tokens.extend(tokenize(s) * 2)
    for c in item.called_names:
        tokens.extend(tokenize(c) * 2)

    # 5. Assertions for tests (weight: 3x)
    for a in item.assertions:
        tokens.extend(tokenize(a.quote) * 3)

    # 6. Docstring (weight: 1x)
    if item.docstring:
        tokens.extend(tokenize(item.docstring))

    # 7. Content snippet (weight: 1x)
    tokens.extend(tokenize(item.content[:500]))

    return tokens
