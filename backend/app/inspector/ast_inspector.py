"""
backend/app/inspector/ast_inspector.py
======================================
Static Python AST inspection and evidence extraction.
Builds traceable EvidenceItems (S: symbols, T: tests, D: docs, F: files)
with assertion statement locations, line ranges, and structural links.
Executes NO untrusted code.
"""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import Any

from backend.app.schemas import (
    AssertionStatement,
    EvidenceItem,
    EvidenceKind,
)


class InspectionWarning:
    def __init__(self, path: str, message: str) -> None:
        self.path = path
        self.message = message


def normalize_quote(s: str) -> str:
    """Normalize whitespace in a code quote for robust comparison."""
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------------------
# Call graph / CFG / data-flow helpers
# ---------------------------------------------------------------------------

def _unparse_expr(expr: ast.AST) -> str:
    """Best-effort source text for an AST expression."""
    try:
        return ast.unparse(expr)
    except Exception:
        return ""


def _is_self_or_cls_attr(func: ast.Attribute) -> bool:
    """True if an attribute access is on self/cls (e.g. self.method, cls.method)."""
    return isinstance(func.value, ast.Name) and func.value.id in ("self", "cls")


class CallEdge:
    """A single call edge from a caller to a callee within one function body."""

    def __init__(self, callee_name: str, callee_expr: str, line: int, is_attribute: bool = False) -> None:
        self.callee_name = callee_name
        self.callee_expr = callee_expr
        self.line = line
        self.is_attribute = is_attribute


def _collect_call_edges(node: ast.AST) -> list[CallEdge]:
    """Walk an AST subtree and collect all call edges with line numbers."""
    edges: list[CallEdge] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            callee = child.func
            line = getattr(child, "lineno", 0)
            if isinstance(callee, ast.Name):
                edges.append(CallEdge(callee.id, callee.id, line, is_attribute=False))
            elif isinstance(callee, ast.Attribute):
                name = callee.attr
                expr = _unparse_expr(callee)
                edges.append(CallEdge(name, expr, line, is_attribute=True))
    return edges


class CFGNode:
    """A basic block in a control-flow graph."""

    def __init__(self, block_id: str, statements: list[dict[str, Any]], kind: str = "block") -> None:
        self.block_id = block_id
        self.statements = statements
        self.kind = kind  # "entry", "exit", "branch", "loop", "try", "return", "block"


class CFGEdge:
    """A directed edge in a control-flow graph."""

    def __init__(self, source: str, target: str, edge_type: str, condition: str | None = None) -> None:
        self.source = source
        self.target = target
        self.edge_type = edge_type  # "fallthrough", "true", "false", "loop_back", "exit", "exception", "finally"
        self.condition = condition


class DataFlowInfo:
    """Data-flow summary for a single function/method."""

    def __init__(self) -> None:
        self.parameters: list[str] = []
        self.parameter_defaults: dict[str, str] = {}
        self.assignments: list[dict[str, Any]] = []  # {var, line, kind}
        self.returns: list[dict[str, Any]] = []  # {expr, line, is_none}
        self.yields: list[dict[str, Any]] = []
        self.raises: list[dict[str, Any]] = []
        self.var_defs: dict[str, list[int]] = {}  # var -> lines where defined
        self.param_to_return: list[dict[str, Any]] = []  # {param, return_line, via_var}


class CodeVisitor(ast.NodeVisitor):
    """AST Visitor that extracts functions, classes, and assertion statements."""

    def __init__(self, rel_path: str, lines: list[str], is_test_file: bool) -> None:
        self.rel_path = rel_path
        self.lines = lines
        self.is_test_file = is_test_file
        self.scope: list[str] = []
        self.items: list[EvidenceItem] = []
        self.module_imports: list[str] = []
        # Import alias resolution: local_name -> (module, imported_name)
        self.import_aliases: dict[str, tuple[str, str]] = {}
        # Per-function call edges collected during traversal
        self._current_call_edges: list[CallEdge] = []
        # Per-function CFG / data-flow
        self._current_cfg_nodes: list[dict[str, Any]] = []
        self._current_cfg_edges: list[dict[str, Any]] = []
        self._current_data_flow: DataFlowInfo | None = None

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.module_imports.append(alias.name)
            if alias.asname:
                self.import_aliases[alias.asname] = (alias.name, alias.name)
                self.module_imports.append(alias.asname)
            else:
                # Record top-level module name as alias too (e.g. `import app` -> app)
                top = alias.name.split(".")[0]
                self.import_aliases[top] = (alias.name, top)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        for alias in node.names:
            self.module_imports.append(alias.name)
            if mod:
                self.module_imports.append(f"{mod}.{alias.name}")
            local = alias.asname or alias.name
            self.import_aliases[local] = (mod, alias.name)
            if alias.asname:
                self.module_imports.append(alias.asname)
        self.generic_visit(node)

    def _extract_routes(self, decorator_list: list[ast.expr]) -> tuple[list[dict[str, Any]], list[str]]:
        routes: list[dict[str, Any]] = []
        endpoints: list[str] = []
        http_methods = {"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"}

        for d in decorator_list:
            if isinstance(d, ast.Call):
                func = d.func
                method_name = ""
                if isinstance(func, ast.Attribute):
                    attr_upper = func.attr.upper()
                    if attr_upper in http_methods:
                        method_name = attr_upper
                    elif func.attr.lower() in ("route", "api_route"):
                        for kw in d.keywords:
                            if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple, ast.Set)):
                                for elt in kw.value.elts:
                                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                        method_name = elt.value.upper()
                                        break
                if method_name:
                    route_path = None
                    if d.args and isinstance(d.args[0], ast.Constant) and isinstance(d.args[0].value, str):
                        route_path = d.args[0].value
                    else:
                        for kw in d.keywords:
                            if kw.arg in ("path", "rule", "url") and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                                route_path = kw.value.value
                                break
                    if route_path:
                        routes.append({"method": method_name, "path": route_path})
                        endpoints.append(route_path)

        return routes, endpoints

    def _get_snippet(self, start_line: int, end_line: int, max_lines: int) -> str:
        # lines are 1-based
        raw_slice = self.lines[start_line - 1 : min(end_line, start_line - 1 + max_lines)]
        snippet = "\n".join(raw_slice)
        if end_line - start_line + 1 > max_lines:
            snippet += f"\n... [{end_line - start_line + 1 - max_lines} more lines]"
        return snippet

    def _extract_decorators(self, decorator_list: list[ast.expr]) -> list[str]:
        decs: list[str] = []
        for d in decorator_list:
            try:
                decs.append(ast.unparse(d))
            except Exception:
                pass
        return decs


    def _extract_literals_and_calls(self, node: ast.AST) -> tuple[list[str], list[str], list[str], list[int]]:
        called_names: list[str] = []
        string_literals: list[str] = []
        http_endpoints: list[str] = []
        http_status_codes: list[int] = []

        endpoint_regex = re.compile(r"^/[a-zA-Z0-9_\-\/{}]*")

        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                if isinstance(child.func, ast.Name):
                    called_names.append(child.func.id)
                elif isinstance(child.func, ast.Attribute):
                    called_names.append(child.func.attr)
            elif isinstance(child, ast.JoinedStr):
                parts = []
                for val_part in child.values:
                    if isinstance(val_part, ast.Constant) and isinstance(val_part.value, str):
                        parts.append(val_part.value)
                    elif isinstance(val_part, ast.FormattedValue):
                        parts.append("{param}")
                joined_str = "".join(parts)
                string_literals.append(joined_str)
                if endpoint_regex.match(joined_str):
                    http_endpoints.append(joined_str)
            elif isinstance(child, ast.Constant):
                val = child.value
                if isinstance(val, str):
                    string_literals.append(val)
                    if endpoint_regex.match(val):
                        http_endpoints.append(val)
                elif isinstance(val, int) and (100 <= val <= 599):
                    http_status_codes.append(val)

        return (
            sorted(set(called_names)),
            sorted(set(string_literals))[:20],
            sorted(set(http_endpoints)),
            sorted(set(http_status_codes)),
        )

    def _extract_assertions(self, node: ast.AST) -> list[AssertionStatement]:
        assertions: list[AssertionStatement] = []
        for child in ast.walk(node):
            # Regular assert statement
            if isinstance(child, ast.Assert):
                start = getattr(child, "lineno", 1)
                end = getattr(child, "end_lineno", start)
                raw_lines = self.lines[start - 1 : end]
                source_code = "\n".join(raw_lines).strip()
                assertions.append(
                    AssertionStatement(
                        line=start,
                        end_line=end,
                        source=source_code,
                        quote=normalize_quote(source_code),
                    )
                )
            # pytest.raises(...) or self.assertRaises(...) context block
            elif isinstance(child, ast.With):
                for item in child.items:
                    expr_str = ""
                    try:
                        expr_str = ast.unparse(item.context_expr)
                    except Exception:
                        pass
                    if "pytest.raises" in expr_str or "assertRaises" in expr_str:
                        start = getattr(child, "lineno", 1)
                        end = getattr(child, "end_lineno", start)
                        raw_lines = self.lines[start - 1 : end]
                        source_code = "\n".join(raw_lines).strip()
                        assertions.append(
                            AssertionStatement(
                                line=start,
                                end_line=end,
                                source=source_code,
                                quote=normalize_quote(source_code),
                            )
                        )
            # Unittest assertion method calls (self.assertEqual, self.assertTrue, etc.)
            elif isinstance(child, ast.Call):
                func_name = ""
                if isinstance(child.func, ast.Attribute):
                    func_name = child.func.attr
                elif isinstance(child.func, ast.Name):
                    func_name = child.func.id
                if func_name.startswith("assert") and func_name not in (
                    "assert_called", "assert_called_once", "assert_called_with", "assert_any_call"
                ):
                    start = getattr(child, "lineno", 1)
                    end = getattr(child, "end_lineno", start)
                    raw_lines = self.lines[start - 1 : end]
                    source_code = "\n".join(raw_lines).strip()
                    assertions.append(
                        AssertionStatement(
                            line=start,
                            end_line=end,
                            source=source_code,
                            quote=normalize_quote(source_code),
                        )
                    )
        assertions.sort(key=lambda a: a.line)
        return assertions

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        qualname = ".".join(self.scope + [node.name])
        start_line = getattr(node, "lineno", 1)
        end_line = getattr(node, "end_lineno", start_line)
        docstring = ast.get_docstring(node)

        is_test_class = self.is_test_file and node.name.startswith("Test")
        kind = EvidenceKind.TEST if is_test_class else EvidenceKind.SYMBOL
        prefix = "T:" if kind == EvidenceKind.TEST else "S:"
        ev_id = f"{prefix}{self.rel_path}::{qualname}"

        content = self._get_snippet(start_line, end_line, max_lines=40)
        decorators = self._extract_decorators(node.decorator_list)
        called, strings, endpoints, statuses = self._extract_literals_and_calls(node)
        routes, route_endpoints = self._extract_routes(node.decorator_list)
        all_endpoints = sorted(set(endpoints + route_endpoints))

        self.items.append(
            EvidenceItem(
                id=ev_id,
                kind=kind,
                path=self.rel_path,
                qualname=qualname,
                start_line=start_line,
                end_line=end_line,
                content=content,
                docstring=docstring,
                decorators=decorators,
                called_names=called,
                string_literals=strings,
                http_endpoints=all_endpoints,
                http_status_codes=statuses,
                imports=list(sorted(set(self.module_imports))),
                routes=routes,
            )
        )

        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._handle_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._handle_function(node)

    def _handle_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        qualname = ".".join(self.scope + [node.name])
        start_line = getattr(node, "lineno", 1)
        end_line = getattr(node, "end_lineno", start_line)
        docstring = ast.get_docstring(node)

        is_test_func = self.is_test_file and (
            node.name.startswith("test_") or node.name.endswith("_test")
        )
        kind = EvidenceKind.TEST if is_test_func else EvidenceKind.SYMBOL
        prefix = "T:" if kind == EvidenceKind.TEST else "S:"
        ev_id = f"{prefix}{self.rel_path}::{qualname}"

        max_lines = 60 if is_test_func else 40
        content = self._get_snippet(start_line, end_line, max_lines=max_lines)
        decorators = self._extract_decorators(node.decorator_list)
        called, strings, endpoints, statuses = self._extract_literals_and_calls(node)
        routes, route_endpoints = self._extract_routes(node.decorator_list)
        all_endpoints = sorted(set(endpoints + route_endpoints))
        assertions = self._extract_assertions(node) if is_test_func else []

        self.items.append(
            EvidenceItem(
                id=ev_id,
                kind=kind,
                path=self.rel_path,
                qualname=qualname,
                start_line=start_line,
                end_line=end_line,
                content=content,
                assertions=assertions,
                docstring=docstring,
                decorators=decorators,
                called_names=called,
                string_literals=strings,
                http_endpoints=all_endpoints,
                http_status_codes=statuses,
                imports=list(sorted(set(self.module_imports))),
                routes=routes,
            )
        )


        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()


class RepositoryIndex:
    """In-memory index of all extracted EvidenceItems and structural links."""

    def __init__(self) -> None:
        self.items: dict[str, EvidenceItem] = {}
        self.test_to_symbol_links: dict[str, list[str]] = {}
        self.symbol_to_test_links: dict[str, list[str]] = {}
        self.manifests: list[str] = []
        self.warnings: list[InspectionWarning] = []

    def add_item(self, item: EvidenceItem) -> None:
        self.items[item.id] = item

    def get_tests(self) -> list[EvidenceItem]:
        return [it for it in self.items.values() if it.kind == EvidenceKind.TEST]

    def get_symbols(self) -> list[EvidenceItem]:
        return [it for it in self.items.values() if it.kind == EvidenceKind.SYMBOL]

    def get_docs(self) -> list[EvidenceItem]:
        return [it for it in self.items.values() if it.kind == EvidenceKind.DOC]

    def get_manifests(self) -> list[str]:
        return self.manifests


def inspect_repository(repo_dir: Path) -> RepositoryIndex:
    """Statically inspect all Python code and docs in repo_dir without executing code."""
    repo_dir = repo_dir.resolve()
    index = RepositoryIndex()

    for dirpath, dirnames, filenames in os.walk(repo_dir):
        # Exclude hidden/build directories
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "__pycache__" and not d.endswith(".egg-info")]

        for fn in filenames:
            full_path = Path(dirpath) / fn
            rel_path = full_path.relative_to(repo_dir).as_posix()

            # Record file evidence item
            index.add_item(
                EvidenceItem(
                    id=f"F:{rel_path}",
                    kind=EvidenceKind.FILE,
                    path=rel_path,
                    content=f"File: {rel_path}",
                )
            )

            # Record dependency and configuration manifests
            if fn.lower() in {"requirements.txt", "pyproject.toml", "setup.py", "setup.cfg", "pipfile"}:
                index.manifests.append(rel_path)


            # Python files
            if fn.endswith(".py"):
                try:
                    content = full_path.read_text(encoding="utf-8", errors="replace")
                except Exception as exc:
                    index.warnings.append(InspectionWarning(rel_path, f"Failed to read file: {exc}"))
                    continue

                lines = content.splitlines()
                try:
                    tree = ast.parse(content, filename=rel_path)
                except SyntaxError as exc:
                    index.warnings.append(
                        InspectionWarning(rel_path, f"Syntax error at line {exc.lineno}: {exc.msg}")
                    )
                    continue

                is_test_file = (
                    "tests" in rel_path.split("/")
                    or fn.startswith("test_")
                    or fn.endswith("_test.py")
                )

                visitor = CodeVisitor(rel_path, lines, is_test_file=is_test_file)
                visitor.visit(tree)
                for item in visitor.items:
                    index.add_item(item)

            # Markdown documentation
            elif fn.lower().endswith(".md") and fn.lower() not in {"license.md", "expected.md"}:
                try:
                    doc_content = full_path.read_text(encoding="utf-8", errors="replace")
                    doc_lines = doc_content.splitlines()
                    chunks = [c.strip() for c in doc_content.split("\n\n") if c.strip()]
                    cur_line = 1
                    for c_idx, chunk in enumerate(chunks[:20], start=1):
                        first_line = chunk.splitlines()[0] if chunk.splitlines() else ""
                        for l_idx in range(cur_line - 1, len(doc_lines)):
                            if first_line and first_line in doc_lines[l_idx]:
                                cur_line = l_idx + 1
                                break
                        chunk_line_count = len(chunk.splitlines())
                        end_line = cur_line + max(1, chunk_line_count) - 1
                        index.add_item(
                            EvidenceItem(
                                id=f"D:{rel_path}#{c_idx}",
                                kind=EvidenceKind.DOC,
                                path=rel_path,
                                start_line=cur_line,
                                end_line=end_line,
                                content=chunk[:400],
                            )
                        )
                        cur_line = end_line + 1
                except Exception as exc:
                    index.warnings.append(InspectionWarning(rel_path, f"Failed to read doc: {exc}"))

    # Establish structural links between tests and symbols
    tests = index.get_tests()
    symbols = index.get_symbols()
    symbol_map = {s.qualname: s.id for s in symbols if s.qualname}

    for t in tests:
        t_links: list[str] = []
        for called in t.called_names:
            if called in symbol_map:
                s_id = symbol_map[called]
                t_links.append(s_id)
                index.symbol_to_test_links.setdefault(s_id, []).append(t.id)

        # Also link by imported symbols referenced in test content
        for imp in t.imports:
            short_name = imp.split(".")[-1]
            if short_name in symbol_map and symbol_map[short_name] not in t_links:
                if short_name in t.called_names or short_name in t.content:
                    s_id = symbol_map[short_name]
                    t_links.append(s_id)
                    index.symbol_to_test_links.setdefault(s_id, []).append(t.id)


        # Also link by common endpoints (normalizing path parameters like {id} and numeric segments like /9999)
        def _norm(endpoint: str) -> str:
            s = re.sub(r"\{[^}]*\}", "{}", endpoint)
            s = re.sub(r"/\d+(?=/|$)", "/{}", s)
            return s.rstrip("/")

        for ep in t.http_endpoints:
            norm_ep = _norm(ep)
            for s in symbols:
                if any(_norm(s_ep) == norm_ep for s_ep in s.http_endpoints) and s.id not in t_links:
                    t_links.append(s.id)
                    index.symbol_to_test_links.setdefault(s.id, []).append(t.id)

        index.test_to_symbol_links[t.id] = sorted(set(t_links))

    return index
