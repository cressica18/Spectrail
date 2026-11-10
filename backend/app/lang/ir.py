"""
backend/app/lang/ir.py
======================
Language-independent Intermediate Representation (IR).

Provides a common schema for representing code across languages. All adapters
translate language-specific ASTs into this IR. The verification engine works
with IR, not language-specific constructs.
"""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class SymbolKind(str, Enum):
    """Kind of symbol in the IR."""
    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    INTERFACE = "interface"
    MODULE = "module"
    VARIABLE = "variable"
    CONSTANT = "constant"
    TYPE = "type"
    UNKNOWN = "unknown"


class RelationType(str, Enum):
    """Type of relationship between symbols."""
    CALLS = "calls"
    CALLED_BY = "called_by"
    IMPORTS = "imports"
    IMPORTED_BY = "imported_by"
    INHERITS = "inherits"
    IMPLEMENTS = "implements"
    CONTAINS = "contains"
    REFERENCES = "references"
    TESTS = "tests"
    TESTED_BY = "tested_by"


class Location(BaseModel):
    """Source location with file path and line/column."""
    file_path: str = Field(..., description="Relative path from repository root")
    line: int = Field(..., ge=1, description="1-based line number")
    column: int = Field(default=0, ge=0, description="0-based column number")
    end_line: int | None = Field(default=None, ge=1)
    end_column: int | None = Field(default=None, ge=0)


class Range(BaseModel):
    """Source range."""
    start: Location
    end: Location


class ImportIR(BaseModel):
    """Import/dependency representation."""
    module: str = Field(..., description="Imported module/name")
    imported_symbols: list[str] = Field(default_factory=list)
    alias: str | None = None
    is_relative: bool = False
    location: Location | None = None


class CallIR(BaseModel):
    """Function/method call representation."""
    callee_name: str = Field(..., description="Name of called function/method")
    callee_qualified_name: str | None = None
    caller_qualified_name: str | None = None
    is_method_call: bool = False
    is_static_call: bool = False
    receiver: str | None = None
    location: Location
    resolved: bool = False
    resolved_symbol_id: str | None = None


class AssertionIR(BaseModel):
    """Test assertion representation."""
    assertion_type: str = Field(default="assert", description="Type of assertion")
    expression: str = Field(..., description="Assertion expression text")
    quote: str = Field(..., description="Normalized quote for matching")
    location: Location
    expected_value: str | None = None
    actual_value: str | None = None


class TestCaseIR(BaseModel):
    """Test case representation."""
    name: str = Field(..., description="Test function/method name")
    qualified_name: str = Field(..., description="Fully qualified name")
    file_path: str
    location: Location
    assertions: list[AssertionIR] = Field(default_factory=list)
    calls: list[CallIR] = Field(default_factory=list)
    is_helper: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class FunctionIR(BaseModel):
    """Function/method representation."""
    name: str
    qualified_name: str
    kind: SymbolKind = SymbolKind.FUNCTION
    file_path: str
    location: Range
    parameters: list[dict[str, Any]] = Field(default_factory=list)
    return_type: str | None = None
    is_test: bool = False
    is_async: bool = False
    is_static: bool = False
    calls: list[CallIR] = Field(default_factory=list)
    assertions: list[AssertionIR] = Field(default_factory=list)
    decorators: list[str] = Field(default_factory=list)
    docstring: str | None = None
    body_hash: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ClassIR(BaseModel):
    """Class/interface representation."""
    name: str
    qualified_name: str
    kind: SymbolKind = SymbolKind.CLASS
    file_path: str
    location: Range
    methods: list[str] = Field(default_factory=list, description="Qualified names of methods")
    base_classes: list[str] = Field(default_factory=list)
    interfaces: list[str] = Field(default_factory=list)
    decorators: list[str] = Field(default_factory=list)
    docstring: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SymbolIR(BaseModel):
    """Generic symbol representation."""
    id: str = Field(..., description="Stable symbol ID")
    name: str
    qualified_name: str | None = None
    kind: SymbolKind
    file_path: str
    location: Location
    language: str = Field(..., description="Source language")
    metadata: dict[str, Any] = Field(default_factory=dict)


class ModuleIR(BaseModel):
    """Module/file representation."""
    path: str = Field(..., description="Relative path from repo root")
    language: str
    imports: list[ImportIR] = Field(default_factory=list)
    functions: list[FunctionIR] = Field(default_factory=list)
    classes: list[ClassIR] = Field(default_factory=list)
    test_cases: list[TestCaseIR] = Field(default_factory=list)
    symbols: list[SymbolIR] = Field(default_factory=list)
    content_hash: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RelationIR(BaseModel):
    """Relationship between symbols."""
    source_id: str
    target_id: str
    relation_type: RelationType
    location: Location | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceIR(BaseModel):
    """Evidence representation in IR."""
    id: str
    kind: str = Field(..., description="symbol|test|doc|file")
    file_path: str
    symbol_id: str | None = None
    location: Range | None = None
    content: str
    assertions: list[AssertionIR] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    language: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class RepositoryIR(BaseModel):
    """Complete repository representation in language-independent IR."""
    repo_path: str
    languages: list[str] = Field(default_factory=list)
    modules: dict[str, ModuleIR] = Field(default_factory=dict, description="path -> ModuleIR")
    symbols: dict[str, SymbolIR] = Field(default_factory=dict, description="id -> SymbolIR")
    functions: dict[str, FunctionIR] = Field(default_factory=dict, description="qualified_name -> FunctionIR")
    classes: dict[str, ClassIR] = Field(default_factory=dict, description="qualified_name -> ClassIR")
    test_cases: list[TestCaseIR] = Field(default_factory=list)
    relations: list[RelationIR] = Field(default_factory=list)
    call_graph: dict[str, list[str]] = Field(default_factory=dict)
    call_graph_reverse: dict[str, list[str]] = Field(default_factory=dict)
    evidence: dict[str, EvidenceIR] = Field(default_factory=dict)
    content_hash: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
