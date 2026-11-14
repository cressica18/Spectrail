"""
backend/app/lang/ir_to_index.py
===============================
Bridge converting language-independent RepositoryIR (produced by any
LanguageAdapter) into the RepositoryIndex / EvidenceItem model consumed by
the existing retrieval, evidence-linking and verdict pipeline.

This lets Java, JavaScript, TypeScript and C++ repositories be indexed
alongside Python without changing deterministic verdict semantics. Python
files continue to be indexed by the existing inspect_repository() path so
Python results remain byte-for-byte identical.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.app.inspector.ast_inspector import (
    InspectionWarning,
    RepositoryIndex,
    normalize_quote,
)
from backend.app.lang.ir import (
    AssertionIR,
    CallIR,
    ClassIR,
    FunctionIR,
    ImportIR,
    ModuleIR,
    RepositoryIR,
    SymbolKind,
    TestCaseIR,
)
from backend.app.schemas import (
    AssertionStatement,
    EvidenceItem,
    EvidenceKind,
)

# Evidence id prefixes keep the same convention as inspect_repository:
# S:  production symbol, T: test, D: doc, F: file.
SYMBOL_PREFIX = "S:"
TEST_PREFIX = "T:"
FILE_PREFIX = "F:"


def _evidence_id(prefix: str, path: str, qualname: str) -> str:
    return f"{prefix}{path}::{qualname}"


def _snippet(lines: list[str], start: int, end: int, max_lines: int = 40) -> str:
    if start < 1:
        start = 1
    if end < start:
        end = start
    slice_lines = lines[start - 1 : end]
    if len(slice_lines) > max_lines:
        slice_lines = slice_lines[:max_lines] + [f"... ({len(slice_lines) - max_lines} more lines)"]
    return "\n".join(slice_lines).strip()


def _assertion_from_ir(ai: AssertionIR) -> AssertionStatement:
    line = ai.location.line if ai.location and ai.location.line else 1
    end_line = line
    return AssertionStatement(
        line=line,
        end_line=end_line,
        source=ai.quote or ai.expression or "",
        quote=normalize_quote(ai.quote or ai.expression or ""),
    )


def _kind_for_symbol(kind: SymbolKind) -> EvidenceKind:
    return EvidenceKind.TEST if kind == SymbolKind.TEST else EvidenceKind.SYMBOL


def module_to_index_items(module: ModuleIR, content: str | None = None) -> list[EvidenceItem]:
    """Convert a single ModuleIR into a list of EvidenceItems."""
    lines = content.splitlines() if content else []
    items: list[EvidenceItem] = []

    # File-level evidence item
    items.append(
        EvidenceItem(
            id=f"{FILE_PREFIX}{module.path}",
            kind=EvidenceKind.FILE,
            path=module.path,
            start_line=1,
            end_line=len(lines) if lines else 1,
            content=f"File: {module.path}",
            imports=[imp.module for imp in module.imports],
        )
    )

    # Classes
    for cls in module.classes:
        start = cls.location.start.line if cls.location and cls.location.start else 1
        end = cls.location.end.line if cls.location and cls.location.end else start
        qualname = cls.qualified_name or cls.name
        items.append(
            EvidenceItem(
                id=_evidence_id(SYMBOL_PREFIX, module.path, qualname),
                kind=EvidenceKind.SYMBOL,
                path=module.path,
                qualname=qualname,
                start_line=start,
                end_line=end,
                content=_snippet(lines, start, end, 40),
                docstring=cls.docstring,
                decorators=cls.decorators or [],
                called_names=[m for m in (cls.methods or [])],
                string_literals=list(cls.interfaces or []),
                imports=[imp.module for imp in module.imports],
                call_graph_edges=[
                    {
                        "callee_name": m,
                        "callee_expr": m,
                        "line": start,
                        "is_attribute": False,
                        "enclosing_class": cls.name,
                        "resolved_symbol_id": None,
                    }
                    for m in (cls.methods or [])
                ],
                base_classes=cls.base_classes or [],
            )
        )

    # Functions / methods
    for func in module.functions:
        start = func.location.start.line if func.location and func.location.start else 1
        end = func.location.end.line if func.location and func.location.end else start
        qualname = func.qualified_name or func.name
        is_test = bool(func.is_test)
        kind = EvidenceKind.TEST if is_test else EvidenceKind.SYMBOL
        prefix = TEST_PREFIX if is_test else SYMBOL_PREFIX

        assertions = [_assertion_from_ir(a) for a in (func.assertions or [])]
        called_names = [c.callee_name for c in (func.calls or [])]

        items.append(
            EvidenceItem(
                id=_evidence_id(prefix, module.path, qualname),
                kind=kind,
                path=module.path,
                qualname=qualname,
                start_line=start,
                end_line=end,
                content=_snippet(lines, start, end, 60 if is_test else 40),
                assertions=assertions,
                docstring=func.docstring,
                decorators=func.decorators or [],
                called_names=called_names,
                imports=[imp.module for imp in module.imports],
                call_graph_edges=[
                    {
                        "callee_name": c.callee_name,
                        "callee_expr": c.callee_name,
                        "line": c.location.line if c.location else start,
                        "is_attribute": False,
                        "enclosing_class": None,
                        "resolved_symbol_id": None,
                    }
                    for c in (func.calls or [])
                ],
                is_async=func.is_async,
                is_static=func.is_static,
            )
        )

    # Test cases captured separately (e.g. JS describe/it/test, C++ TEST macros)
    for tc in (module.test_cases or []):
        start = tc.location.line if tc.location else 1
        qualname = tc.qualified_name or tc.name
        test_id = _evidence_id(TEST_PREFIX, module.path, qualname)
        if test_id in {it.id for it in items}:
            continue  # already covered by a FunctionIR test entry
        assertions = [_assertion_from_ir(a) for a in (tc.assertions or [])]
        called_names = [c.callee_name for c in (tc.calls or [])]
        items.append(
            EvidenceItem(
                id=test_id,
                kind=EvidenceKind.TEST,
                path=module.path,
                qualname=qualname,
                start_line=start,
                end_line=start,
                content=_snippet(lines, start, start, 60),
                assertions=assertions,
                called_names=called_names,
                imports=[imp.module for imp in module.imports],
            )
        )

    return items


def repository_ir_to_index(repo_ir: RepositoryIR, contents: dict[str, str] | None = None) -> tuple[RepositoryIR, RepositoryIR, RepositoryIR, RepositoryIR, RepositoryIR, RepositoryIR, RepositoryIR, RepositoryIR, RepositoryIR]:
    """Placeholder retained for API compatibility; use merge_ir_into_index."""
    raise NotImplementedError("Use merge_ir_into_index")


def merge_ir_into_index(
    index: RepositoryIndex,
    repo_ir: RepositoryIR,
    contents: dict[str, str] | None = None,
) -> list[InspectionWarning]:
    """Merge a RepositoryIR into an existing RepositoryIndex.

    Returns a list of InspectionWarning for unsupported / partially parsed
    modules so callers can report them explicitly.
    """
    contents = contents or {}
    warnings: list[InspectionWarning] = []

    for path, module in repo_ir.modules.items():
        content = contents.get(path)
        items = module_to_index_items(module, content)
        for item in items:
            # Dedup by id: keep first occurrence (Python inspect path wins for
            # shared ids so Python results are unchanged).
            if item.id not in index.items:
                index.add_item(item)

    # Build cross-language call graph + test<->symbol links from IR.
    _build_call_graph(index, repo_ir)
    _build_test_links(index, repo_ir)

    return warnings


def _build_call_graph(index: RepositoryIndex, repo_ir: RepositoryIR) -> None:
    call_graph: dict[str, list[str]] = {}
    call_graph_reverse: dict[str, list[str]] = {}

    for path, module in repo_ir.modules.items():
        for func in module.functions:
            caller_id = _evidence_id(
                TEST_PREFIX if func.is_test else SYMBOL_PREFIX,
                path,
                func.qualified_name or func.name,
            )
            callees: list[str] = []
            for c in (func.calls or []):
                callee_name = c.callee_name or ""
                # Try to resolve to a symbol id in the same module.
                resolved = _resolve_symbol_id(repo_ir, path, callee_name)
                callee_id = resolved or _evidence_id(SYMBOL_PREFIX, path, callee_name)
                callees.append(callee_id)
            call_graph[caller_id] = callees
            for callee_id in callees:
                call_graph_reverse.setdefault(callee_id, []).append(caller_id)

    # Merge with any existing call graph (Python path may already have one).
    existing = index.get_call_graph()
    for k, v in existing.items():
        call_graph.setdefault(k, v)
    existing_rev = index.call_graph_reverse
    for k, v in existing_rev.items():
        call_graph_reverse.setdefault(k, v)

    index.call_graph = call_graph
    index.call_graph_reverse = call_graph_reverse


def _resolve_symbol_id(repo_ir: RepositoryIR, path: str, callee_name: str) -> str | None:
    """Best-effort resolution of a callee name to a symbol id."""
    module = repo_ir.modules.get(path)
    if not module:
        return None
    for cls in module.classes:
        if cls.name == callee_name:
            return _evidence_id(SYMBOL_PREFIX, path, cls.qualified_name or cls.name)
        for m in (cls.methods or []):
            if m.endswith("." + callee_name) or m == callee_name:
                return _evidence_id(SYMBOL_PREFIX, path, m)
    for func in module.functions:
        if func.name == callee_name or (func.qualified_name and func.qualified_name.endswith("." + callee_name)):
            prefix = TEST_PREFIX if func.is_test else SYMBOL_PREFIX
            return _evidence_id(prefix, path, func.qualified_name or func.name)
    return None


def _build_test_links(index: RepositoryIndex, repo_ir: RepositoryIR) -> None:
    test_to_symbol: dict[str, list[str]] = {}
    symbol_to_test: dict[str, list[str]] = {}

    for path, module in repo_ir.modules.items():
        for tc in (module.test_cases or []):
            test_id = _evidence_id(TEST_PREFIX, path, tc.qualified_name or tc.name)
            linked: list[str] = []
            for c in (tc.calls or []):
                resolved = _resolve_symbol_id(repo_ir, path, c.callee_name or "")
                if resolved:
                    linked.append(resolved)
            test_to_symbol[test_id] = linked
            for sym_id in linked:
                symbol_to_test.setdefault(sym_id, []).append(test_id)

    # Merge with existing links from Python path.
    for k, v in index.test_to_symbol_links.items():
        test_to_symbol.setdefault(k, v)
    for k, v in index.symbol_to_test_links.items():
        symbol_to_test.setdefault(k, v)

    index.test_to_symbol_links = test_to_symbol
    index.symbol_to_test_links = symbol_to_test


def build_file_warnings(repo_ir: RepositoryIR, supported_extensions: set[str], repo_root: Path) -> list[InspectionWarning]:
    """Report unsupported files and files the adapter could not parse.

    Python (.py) and Markdown (.md) are intentionally excluded: Python is
    handled by inspect_repository() and Markdown by its doc path, so they
    are not expected to appear in the adapter-parsed repo_ir.
    """
    warnings: list[InspectionWarning] = []
    parsed_paths = set(repo_ir.modules.keys())
    skip_extensions = {
        ".py", ".md",
        # Build / config / lock files are not source and should not be warned as unsupported.
        ".xml", ".json", ".lock", ".yaml", ".yml", ".toml", ".cfg", ".txt",
        ".gradle", ".gradle.kts", ".properties", ".lockfile",
    }

    for dirpath, dirnames, filenames in _walk(repo_root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for fn in filenames:
            full_path = Path(dirpath) / fn
            rel = full_path.relative_to(repo_root).as_posix()
            ext = full_path.suffix.lower()
            if ext in skip_extensions:
                continue
            if ext not in supported_extensions:
                warnings.append(
                    InspectionWarning(rel, f"Unsupported file extension '{ext}' — not indexed")
                )
            elif rel not in parsed_paths:
                warnings.append(
                    InspectionWarning(rel, "File present but no adapter produced a module (parse failure or empty)")
                )
    return warnings


def _walk(root: Path):
    import os

    for dirpath, dirnames, filenames in os.walk(root):
        yield dirpath, dirnames, filenames
