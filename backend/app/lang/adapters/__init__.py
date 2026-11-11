"""
backend/app/lang/adapters/__init__.py
======================================
Language adapters for SpecTrail.
"""

from backend.app.lang.adapters.python import PythonAdapter
from backend.app.lang.adapters.java import JavaAdapter
from backend.app.lang.adapters.javascript import JavaScriptAdapter
from backend.app.lang.adapters.typescript import TypeScriptAdapter
from backend.app.lang.adapters.cpp import CppAdapter

__all__ = ["PythonAdapter", "JavaAdapter", "JavaScriptAdapter", "TypeScriptAdapter", "CppAdapter"]
