"""
backend/app/retrieval/vector.py
==============================
Vector index interface for optional embedding-based semantic retrieval.
Per Section 2 & 5 of the Implementation Plan:
- Embedding-based retrieval is deferred for the MVP until evaluation demonstrates
  that it fixes at least 2 labelled misses without degrading precision.
- This module provides the standard VectorIndex interface with a no-op baseline.
"""

from __future__ import annotations

from typing import Protocol
from backend.app.schemas import EvidenceItem


class VectorIndex(Protocol):
    """Interface for vector-based semantic retrieval."""

    def index_items(self, items: list[EvidenceItem]) -> None:
        """Index evidence items with embeddings."""
        ...

    def query(self, query_text: str, top_k: int = 5) -> list[tuple[str, float]]:
        """Query vector index and return (evidence_id, cosine_similarity) pairs."""
        ...


class DeferredVectorIndex:
    """No-op vector index implementing the VectorIndex interface.

    Documents the explicit deferral of vector embeddings per architectural guidelines.
    """

    def __init__(self, reason: str = "Deferred per plan evaluation gate (Section 2 & 5)") -> None:
        self.reason = reason
        self.is_active = False

    def index_items(self, items: list[EvidenceItem]) -> None:
        pass

    def query(self, query_text: str, top_k: int = 5) -> list[tuple[str, float]]:
        return []
