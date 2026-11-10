"""
backend/app/lang/adapters/__init__.py
======================================
Language adapters for SpecTrail.
"""

from backend.app.lang.adapters.python import PythonAdapter
from backend.app.lang.adapters.java import JavaAdapter

__all__ = ["PythonAdapter", "JavaAdapter"]
