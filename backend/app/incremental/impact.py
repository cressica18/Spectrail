"""
backend/app/incremental/impact.py
=================================
Dependency impact analysis using AST call graphs and traceability.

Identifies directly and indirectly affected requirements, tests, and evidence
using bounded dependency traversal. If impact is uncertain, expands scope.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from backend.app.incremental.schemas import ChangeSet, ImpactAnalysis
from backend.app.inspector.ast_inspector import RepositoryIndex

logger = logging.getLogger(__name__)


class ImpactAnalyzer:
    """
    Analyzes dependency impact of changes using AST index and call graphs.
    
    Uses bounded traversal (max depth 3 by default) to find all components
    affected by changes. Falls back to broader analysis if uncertain.
    """

    def __init__(self, index: RepositoryIndex, max_depth: int = 3):
        self.index = index
        self.max_depth = max_depth

    def analyze_impact(self, change_set: ChangeSet, requirements: list[Any] | None = None) -> ImpactAnalysis:
        """
        Analyze impact of changes on requirements, tests, and evidence.
        
        Args:
            change_set: Detected changes
            requirements: Parsed requirements (optional)
        
        Returns:
            ImpactAnalysis with affected components and selection reasoning
        """
        if change_set.requires_full_analysis:
            return ImpactAnalysis(
                all_affected_files=[],
                affected_requirements=[r.id for r in requirements] if requirements else [],
                affected_tests=[],
                affected_symbols=[],
                selection_reason=f"Full analysis required: {change_set.reason}",
                confidence=0.0,
            )

        directly_affected_files = []
        affected_symbols_set = set()
        changed_symbol_qualnames = set()
        
        # Find directly affected symbols from changed files
        for change in change_set.changes:
            directly_affected_files.append(change.path)
            # Find symbols in changed files
            for item in self.index.get_symbols():
                if item.path == change.path:
                    affected_symbols_set.add(item.id)
                    if item.qualname:
                        changed_symbol_qualnames.add(item.qualname)
            for item in self.index.get_tests():
                if item.path == change.path:
                    affected_symbols_set.add(item.id)
        
        # Find indirectly affected via call graph (bounded traversal)
        indirectly_affected_files = set()
        visited_symbols = set(affected_symbols_set)
        current_level = set(affected_symbols_set)
        
        for depth in range(self.max_depth):
            next_level = set()
            for sym_id in current_level:
                # Find callers of this symbol
                item = self.index.items.get(sym_id)
                if item and hasattr(item, 'call_graph_incoming'):
                    for caller_id in item.call_graph_incoming:
                        if caller_id not in visited_symbols:
                            visited_symbols.add(caller_id)
                            next_level.add(caller_id)
                            # Add file
                            caller_item = self.index.items.get(caller_id)
                            if caller_item and hasattr(caller_item, 'path'):
                                indirectly_affected_files.add(caller_item.path)
                # Also check reverse edges
                for other_id, other_item in self.index.items.items():
                    if other_id in visited_symbols:
                        continue
                    if hasattr(other_item, 'call_graph_edges'):
                        for edge in other_item.call_graph_edges:
                            if edge.get('resolved_symbol_id') in current_level:
                                visited_symbols.add(other_id)
                                next_level.add(other_id)
                                if hasattr(other_item, 'path'):
                                    indirectly_affected_files.add(other_item.path)
                                break
            current_level = next_level
            if not current_level:
                break
        
        # Add symbols affected indirectly
        affected_symbols_set.update(visited_symbols)
        
        # Find affected tests
        affected_tests = []
        for test in self.index.get_tests():
            # Directly changed
            if test.id in affected_symbols_set:
                affected_tests.append(test.id)
                continue
            # Calls affected symbols
            if hasattr(test, 'call_graph_edges'):
                for edge in test.call_graph_edges:
                    if edge.get('resolved_symbol_id') in affected_symbols_set:
                        affected_tests.append(test.id)
                        break
            # References affected symbols in content
            if test.qualname and test.qualname in changed_symbol_qualnames:
                affected_tests.append(test.id)
        
        # Find affected requirements (will be refined by linking)
        affected_requirements = []
        if requirements:
            # Conservative: mark all as potentially affected if uncertain
            # Will be filtered by retrieval/linking
            affected_requirements = [r.id for r in requirements]
        
        all_affected_files = sorted(set(directly_affected_files) | indirectly_affected_files)
        
        # Build selection reasoning
        reasoning_parts = []
        reasoning_parts.append(f"Directly affected: {len(directly_affected_files)} files")
        reasoning_parts.append(f"Indirectly affected (depth {self.max_depth}): {len(indirectly_affected_files)} files")
        reasoning_parts.append(f"Affected symbols: {len(affected_symbols_set)}")
        reasoning_parts.append(f"Affected tests: {len(set(affected_tests))}")
        reasoning_parts.append("Using AST call graph and reverse dependencies")
        
        confidence = 1.0
        if len(indirectly_affected_files) == 0 and len(directly_affected_files) > 0:
            confidence = 0.9  # Lower confidence if no indirect deps found
        
        return ImpactAnalysis(
            directly_affected_files=sorted(set(directly_affected_files)),
            indirectly_affected_files=sorted(indirectly_affected_files),
            all_affected_files=all_affected_files,
            affected_requirements=affected_requirements,
            affected_conditions=[],
            affected_tests=sorted(set(affected_tests)),
            affected_symbols=sorted(list(affected_symbols_set)),
            invalidated_evidence=[],
            traversal_depth=self.max_depth,
            bounded_traversal=True,
            selection_reason="; ".join(reasoning_parts),
            confidence=confidence,
        )


def analyze_impact(change_set: ChangeSet, index: RepositoryIndex, requirements: list[Any] | None = None) -> ImpactAnalysis:
    """Convenience function to analyze impact."""
    analyzer = ImpactAnalyzer(index)
    return analyzer.analyze_impact(change_set, requirements)
