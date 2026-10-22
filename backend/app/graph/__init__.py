"""
backend/app/graph/__init__.py
==============================
SpecTrail LangGraph pipeline package.
"""

from backend.app.graph.build import build_graph
from backend.app.graph.state import GraphState

__all__ = ["build_graph", "GraphState"]
