"""
backend/app/lang/__init__.py
============================
Language adapter architecture for multi-language support.

Provides language-independent IR and adapter interfaces for code analysis.
Python is the first adapter; Java, JavaScript/TypeScript, and C++ are
planned for future parts.
"""

from __future__ import annotations

from backend.app.lang.ir import (
    Location,
    Range,
    ModuleIR,
    SymbolIR,
    FunctionIR,
    ClassIR,
    ImportIR,
    CallIR,
    TestCaseIR,
    AssertionIR,
    EvidenceIR,
    RelationIR,
    RepositoryIR,
)
from backend.app.lang.adapter import (
    LanguageAdapter,
    AdapterRegistry,
    LanguageInfo,
    get_adapter_registry,
)

__all__ = [
    "Location",
    "Range",
    "ModuleIR",
    "SymbolIR",
    "FunctionIR",
    "ClassIR",
    "ImportIR",
    "CallIR",
    "TestCaseIR",
    "AssertionIR",
    "EvidenceIR",
    "RelationIR",
    "RepositoryIR",
    "LanguageAdapter",
    "AdapterRegistry",
    "LanguageInfo",
    "get_adapter_registry",
]
