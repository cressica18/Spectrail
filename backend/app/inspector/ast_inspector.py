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
    """Walk an AST subtree and collect all call edges with line numbers.

    Calls nested inside arguments (e.g. ``f(g())``) are collected too, but
    nested function definitions are *not* descended into: they produce their
    own edges when their own function item is built, so a call inside a nested
    function is never mis-attributed to the enclosing function.
    """
    edges: list[CallEdge] = []
    # Seed with the root's children so the root FunctionDef itself is not
    # mistaken for a nested function and skipped.
    stack: list[ast.AST] = list(ast.iter_child_nodes(node))
    while stack:
        current = stack.pop()
        if isinstance(current, ast.Call):
            callee = current.func
            line = getattr(current, "lineno", 0)
            if isinstance(callee, ast.Name):
                edges.append(CallEdge(callee.id, callee.id, line, is_attribute=False))
            elif isinstance(callee, ast.Attribute):
                edges.append(
                    CallEdge(callee.attr, _unparse_expr(callee), line, is_attribute=True)
                )
            # Descend into call arguments so nested calls (e.g. f(g())) are captured.
            stack.extend(ast.iter_child_nodes(current))
            continue
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Nested functions are visited separately by the node visitor.
            continue
        stack.extend(ast.iter_child_nodes(current))
    return edges


def _contains_assert(node: ast.AST) -> bool:
    """True if an assert statement appears directly in node (excluding nested functions)."""
    for child in _iter_function_body_generic(node):
        if isinstance(child, ast.Assert):
            return True
    return False


def _iter_function_body_generic(node: ast.AST):
    """Yield all descendants of node, skipping nested function bodies."""
    stack: list[ast.AST] = [node]
    while stack:
        current = stack.pop()
        for child in ast.iter_child_nodes(current):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            yield child
            stack.append(child)


def _is_assertion_helper(node: ast.FunctionDef | ast.AsyncFunctionDef, is_test_func: bool) -> bool:
    """Heuristic: is this function a custom assertion helper used by tests?"""
    if is_test_func:
        return False
    name = node.name
    if name.startswith(("assert_", "check_", "verify_")) or "assert" in name:
        return True
    return _contains_assert(node)


def _dotted_path(rel_path: str) -> str:
    """Convert a file rel_path like ``pkg/mod.py`` to ``pkg.mod`` (no .py)."""
    without_ext = rel_path[:-3] if rel_path.endswith(".py") else rel_path
    return without_ext.replace("/", ".")


def _module_file_candidates(mod: str, rel_path: str) -> list[str]:
    """Candidate rel_paths for an imported module name ``mod``.

    Walks up the directory tree from ``rel_path`` trying ``<dir>/mod.py`` at
    each level (handles both same-package and parent-package imports), then the
    bare module file.
    """
    cands: list[str] = []
    directory = rel_path.rsplit("/", 1)[0] if "/" in rel_path else ""
    level = directory
    for _ in range(5):  # bound the upward walk
        if level:
            cands.append(f"{level}/{mod}.py")
        else:
            cands.append(f"{mod}.py")
        if "/" in level:
            level = level.rsplit("/", 1)[0]
        else:
            break
    cands.append(f"{mod}.py")
    return cands


def _resolve_call_edge(
    edge: dict[str, Any],
    import_aliases: dict[str, tuple[str, str]],
    symbol_id_by_qualname: dict[str, str],
    symbols_by_path: dict[str, dict[str, str]],
    basename_to_symbol_ids: dict[str, list[str]],
    rel_path: str,
) -> str | None:
    """Resolve a raw call edge to a target symbol ID without executing code.

    Strategy:
    1. self./cls. attribute -> {enclosing_class}.{method} in this file
    2. module.attr via import alias -> cross-module or same-file symbol
    3. Plain name via import alias -> cross-module or same-file symbol
    4. Plain name matching a symbol qualname (prefer same file)
    5. Single same-basename candidate (prefer same file)
    6. Unresolved -> None (dynamic dispatch, stdlib, externals stay explicit)
    """
    callee_expr = edge.get("callee_expr", "")
    if edge.get("is_attribute"):
        if callee_expr.startswith(("self.", "cls.")):
            enclosing = edge.get("enclosing_class")
            if enclosing:
                return f"S:{rel_path}::{enclosing}.{edge.get('callee_name', '')}"
        parts = callee_expr.split(".")
        if len(parts) >= 2 and parts[0] in import_aliases:
            mod, imported = import_aliases[parts[0]]
            return _resolve_import_symbol(mod, imported, rel_path, symbols_by_path)
        return None

    callee_name = edge.get("callee_name", "")
    if callee_name in import_aliases:
        mod, imported = import_aliases[callee_name]
        target = _resolve_import_symbol(mod, imported, rel_path, symbols_by_path)
        if target:
            return target

    # Plain name matching a symbol qualname in this file first.
    same_file = symbols_by_path.get(rel_path, {})
    if callee_name in same_file:
        return same_file[callee_name]
    if callee_name in symbol_id_by_qualname:
        return symbol_id_by_qualname[callee_name]

    # Single same-basename candidate anywhere (prefer same file).
    candidates = basename_to_symbol_ids.get(callee_name, [])
    same_file_candidates = [c for c in candidates if c and c.startswith(f"S:{rel_path}::")]
    if len(same_file_candidates) == 1:
        return same_file_candidates[0]
    if len(candidates) == 1 and not same_file_candidates:
        return candidates[0]
    # Zero or multiple same-named symbols: ambiguous, leave unresolved.
    return None


def _resolve_import_symbol(
    mod: str,
    imported: str,
    rel_path: str,
    symbols_by_path: dict[str, dict[str, str]],
) -> str | None:
    """Resolve ``mod.imported`` to a symbol id via the module file map."""
    for cand in _module_file_candidates(mod, rel_path):
        qmap = symbols_by_path.get(cand)
        if qmap and imported in qmap:
            return qmap[imported]
    return None


def _finalize_all(index: RepositoryIndex) -> None:
    """Resolve all call edges and build the interprocedural call graph.

    Runs once after every file has been inspected so forward references,
    nested functions, methods defined before their callers, and cross-module
    imports all resolve against the complete symbol map. Unresolvable calls
    keep resolved_symbol_id=None. Also links tests to indirect assertions
    (calls to custom assertion helpers) and backfills call_graph_incoming.
    """
    symbols = index.get_symbols()
    tests = index.get_tests()

    symbol_id_by_qualname = {s.qualname: s.id for s in symbols if s.qualname}
    symbols_by_path: dict[str, dict[str, str]] = {}
    for s in symbols:
        if s.qualname:
            symbols_by_path.setdefault(s.path, {})[s.qualname] = s.id

    # Precompute basename -> symbol_ids for O(1) same-basename lookup
    # (replaces O(n) scan per unresolved call edge).
    basename_to_symbol_ids: dict[str, list[str]] = {}
    for s in symbols:
        if s.qualname:
            basename = s.qualname.rsplit(".", 1)[-1]
            basename_to_symbol_ids.setdefault(basename, []).append(s.id)

    # Resolve call edges for all items (symbols and tests) that carry them,
    # so test calls to cross-module helpers also resolve.
    for item in list(symbols) + list(tests):
        import_aliases = index.import_aliases_by_path.get(item.path, {})
        for edge in item.call_graph_edges:
            if edge.get("resolved_symbol_id") is not None:
                continue
            edge["resolved_symbol_id"] = _resolve_call_edge(
                edge,
                import_aliases,
                symbol_id_by_qualname,
                symbols_by_path,
                basename_to_symbol_ids,
                item.path,
            )

    # Link tests to indirect assertions (calls to custom assertion helpers).
    for t in tests:
        if t.kind != EvidenceKind.TEST:
            continue
        seen_helper_ids: set[str] = set()
        for edge in t.call_graph_edges:
            target = edge.get("resolved_symbol_id")
            if not target or target in seen_helper_ids:
                continue
            target_item = index.items.get(target)
            if target_item is not None and getattr(target_item, "is_assertion_helper", False):
                seen_helper_ids.add(target)
                t.indirect_assertions.append({
                    "helper_symbol_id": target,
                    "helper_name": edge.get("callee_name", ""),
                    "line": edge.get("line", 0),
                })
        t.indirect_assertions.sort(key=lambda a: a.get("line", 0))

    # --- Interprocedural call graph ---
    for s in symbols:
        outgoing: list[str] = []
        for edge in s.call_graph_edges:
            target = edge.get("resolved_symbol_id")
            if target and target in index.items:
                outgoing.append(target)
        index.call_graph[s.id] = sorted(set(outgoing))

    for caller_id, callee_ids in index.call_graph.items():
        for callee_id in callee_ids:
            index.call_graph_reverse.setdefault(callee_id, []).append(caller_id)

    for s in symbols:
        s.call_graph_incoming = sorted(set(index.call_graph_reverse.get(s.id, [])))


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
        self.class_stack: list[str] = []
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

        self.class_stack.append(node.name)
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()
        self.class_stack.pop()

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

        # --- Phase 6: call graph edges (raw; resolved in a post-pass with the
        # complete per-file symbol map so forward references and nested
        # functions resolve correctly) ---
        call_edges = _collect_call_edges(node)
        call_graph_edges = []
        enclosing_class = self.class_stack[-1] if self.class_stack else None
        for edge in call_edges:
            call_graph_edges.append({
                "callee_name": edge.callee_name,
                "callee_expr": edge.callee_expr,
                "line": edge.line,
                "is_attribute": edge.is_attribute,
                "enclosing_class": enclosing_class,
                "resolved_symbol_id": None,
            })

        # --- Phase 6: control-flow graph ---
        cfg_nodes, cfg_edges = self._build_cfg(node, qualname)

        # --- Phase 6: data-flow analysis ---
        data_flow = self._extract_data_flow(node)

        item = EvidenceItem(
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
            call_graph_edges=call_graph_edges,
            cfg_nodes=cfg_nodes,
            cfg_edges=cfg_edges,
            data_flow=data_flow,
        )
        # Phase 6: flag custom assertion helpers (non-test functions whose name
        # or body suggests they assert on behalf of tests).
        if _is_assertion_helper(node, is_test_func):
            item.is_assertion_helper = True
        self.items.append(item)

        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def _build_cfg(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, qualname: str
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Build a lightweight control-flow graph for a function.

        Returns (cfg_nodes, cfg_edges) as lists of plain dicts suitable for
        JSON serialisation in EvidenceItem fields.
        """
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        block_counter = [0]

        def fresh_block(kind: str = "block") -> str:
            block_counter[0] += 1
            return f"{qualname}::B{block_counter[0]}"

        entry_id = fresh_block("entry")
        nodes.append({
            "block_id": entry_id,
            "kind": "entry",
            "qualname": qualname,
            "statement_count": 0,
        })

        current_block = entry_id

        for stmt in node.body:
            if isinstance(stmt, ast.If):
                branch_id = fresh_block("branch")
                nodes.append({
                    "block_id": branch_id,
                    "kind": "branch",
                    "qualname": qualname,
                    "condition": _unparse_expr(stmt.test),
                    "statement_count": 1,
                })
                edges.append({
                    "source": current_block,
                    "target": branch_id,
                    "edge_type": "branch",
                    "condition": _unparse_expr(stmt.test),
                })

                true_block = fresh_block("block")
                nodes.append({
                    "block_id": true_block,
                    "kind": "block",
                    "qualname": qualname,
                    "statement_count": len(stmt.body),
                })
                edges.append({
                    "source": branch_id,
                    "target": true_block,
                    "edge_type": "true",
                    "condition": _unparse_expr(stmt.test),
                })
                current_block = true_block
                for child in stmt.body:
                    self._emit_cfg_stmt(child, nodes, edges, current_block, qualname, fresh_block)
                    current_block = nodes[-1]["block_id"] if nodes else current_block

                false_block = fresh_block("block")
                nodes.append({
                    "block_id": false_block,
                    "kind": "block",
                    "qualname": qualname,
                    "statement_count": len(stmt.orelse) if stmt.orelse else 0,
                })
                edges.append({
                    "source": branch_id,
                    "target": false_block,
                    "edge_type": "false",
                    "condition": _unparse_expr(stmt.test),
                })
                if stmt.orelse:
                    current_block = false_block
                    for child in stmt.orelse:
                        self._emit_cfg_stmt(child, nodes, edges, current_block, qualname, fresh_block)
                        current_block = nodes[-1]["block_id"] if nodes else current_block

                merge_id = fresh_block("block")
                nodes.append({
                    "block_id": merge_id,
                    "kind": "block",
                    "qualname": qualname,
                    "statement_count": 0,
                })
                edges.append({
                    "source": true_block,
                    "target": merge_id,
                    "edge_type": "fallthrough",
                })
                if stmt.orelse:
                    edges.append({
                        "source": false_block,
                        "target": merge_id,
                        "edge_type": "fallthrough",
                    })
                current_block = merge_id

            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                loop_id = fresh_block("loop")
                loop_cond = _unparse_expr(stmt.iter if isinstance(stmt, (ast.For, ast.AsyncFor)) else stmt.test)
                nodes.append({
                    "block_id": loop_id,
                    "kind": "loop",
                    "qualname": qualname,
                    "condition": loop_cond,
                    "statement_count": len(stmt.body),
                })
                edges.append({
                    "source": current_block,
                    "target": loop_id,
                    "edge_type": "loop_entry",
                })
                body_block = fresh_block("block")
                nodes.append({
                    "block_id": body_block,
                    "kind": "block",
                    "qualname": qualname,
                    "statement_count": len(stmt.body),
                })
                edges.append({
                    "source": loop_id,
                    "target": body_block,
                    "edge_type": "loop_body",
                })
                current_block = body_block
                for child in stmt.body:
                    self._emit_cfg_stmt(child, nodes, edges, current_block, qualname, fresh_block)
                    current_block = nodes[-1]["block_id"] if nodes else current_block
                edges.append({
                    "source": current_block,
                    "target": loop_id,
                    "edge_type": "loop_back",
                })
                after_block = fresh_block("block")
                nodes.append({
                    "block_id": after_block,
                    "kind": "block",
                    "qualname": qualname,
                    "statement_count": 0,
                })
                edges.append({
                    "source": loop_id,
                    "target": after_block,
                    "edge_type": "loop_exit",
                })
                current_block = after_block

            elif isinstance(stmt, ast.Try):
                try_id = fresh_block("try")
                nodes.append({
                    "block_id": try_id,
                    "kind": "try",
                    "qualname": qualname,
                    "statement_count": len(stmt.body),
                })
                edges.append({
                    "source": current_block,
                    "target": try_id,
                    "edge_type": "try_entry",
                })
                current_block = try_id
                for child in stmt.body:
                    self._emit_cfg_stmt(child, nodes, edges, current_block, qualname, fresh_block)
                    current_block = nodes[-1]["block_id"] if nodes else current_block
                for handler in stmt.handlers:
                    except_id = fresh_block("except")
                    nodes.append({
                        "block_id": except_id,
                        "kind": "except",
                        "qualname": qualname,
                        "exception": _unparse_expr(handler.type) if handler.type else None,
                        "statement_count": len(handler.body),
                    })
                    edges.append({
                        "source": try_id,
                        "target": except_id,
                        "edge_type": "exception",
                        "condition": _unparse_expr(handler.type) if handler.type else None,
                    })
                    current_block = except_id
                    for child in handler.body:
                        self._emit_cfg_stmt(child, nodes, edges, current_block, qualname, fresh_block)
                        current_block = nodes[-1]["block_id"] if nodes else current_block
                if stmt.orelse:
                    else_id = fresh_block("block")
                    nodes.append({
                        "block_id": else_id,
                        "kind": "block",
                        "qualname": qualname,
                        "statement_count": len(stmt.orelse),
                    })
                    edges.append({
                        "source": try_id,
                        "target": else_id,
                        "edge_type": "fallthrough",
                    })
                    current_block = else_id
                    for child in stmt.orelse:
                        self._emit_cfg_stmt(child, nodes, edges, current_block, qualname, fresh_block)
                        current_block = nodes[-1]["block_id"] if nodes else current_block
                if stmt.finalbody:
                    finally_id = fresh_block("finally")
                    nodes.append({
                        "block_id": finally_id,
                        "kind": "finally",
                        "qualname": qualname,
                        "statement_count": len(stmt.finalbody),
                    })
                    edges.append({
                        "source": current_block,
                        "target": finally_id,
                        "edge_type": "finally",
                    })
                    current_block = finally_id
                    for child in stmt.finalbody:
                        self._emit_cfg_stmt(child, nodes, edges, current_block, qualname, fresh_block)
                        current_block = nodes[-1]["block_id"] if nodes else current_block

            elif isinstance(stmt, ast.Return):
                ret_id = fresh_block("return")
                nodes.append({
                    "block_id": ret_id,
                    "kind": "return",
                    "qualname": qualname,
                    "value": _unparse_expr(stmt.value) if stmt.value else None,
                    "statement_count": 1,
                })
                edges.append({
                    "source": current_block,
                    "target": ret_id,
                    "edge_type": "exit",
                })
                break

            elif isinstance(stmt, ast.Raise):
                raise_id = fresh_block("raise")
                nodes.append({
                    "block_id": raise_id,
                    "kind": "raise",
                    "qualname": qualname,
                    "exception": _unparse_expr(stmt.exc) if stmt.exc else None,
                    "statement_count": 1,
                })
                edges.append({
                    "source": current_block,
                    "target": raise_id,
                    "edge_type": "exception",
                })

            else:
                self._emit_cfg_stmt(stmt, nodes, edges, current_block, qualname, fresh_block)
                current_block = nodes[-1]["block_id"] if nodes else current_block

        # Implicit exit if no explicit return/raise terminated the block chain
        exit_id = fresh_block("exit")
        nodes.append({
            "block_id": exit_id,
            "kind": "exit",
            "qualname": qualname,
            "statement_count": 0,
        })
        edges.append({
            "source": current_block,
            "target": exit_id,
            "edge_type": "fallthrough",
        })

        return nodes, edges

    def _emit_cfg_stmt(
        self,
        stmt: ast.AST,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        current_block: str,
        qualname: str,
        fresh_block,
    ) -> None:
        """Track a simple (non-branching) statement in the current CFG block."""
        for nd in reversed(nodes):
            if nd["block_id"] == current_block:
                nd["statement_count"] = nd.get("statement_count", 0) + 1
                break

    def _extract_data_flow(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> dict[str, Any]:
        """Extract a lightweight data-flow summary for a function.

        Captures: parameters (with defaults), variable assignments, return
        statements, raises, yields, and a rough parameter-to-return trace.
        No code execution is performed.
        """
        df: dict[str, Any] = {
            "parameters": [],
            "parameter_defaults": {},
            "assignments": [],
            "returns": [],
            "yields": [],
            "raises": [],
            "var_defs": {},
            "param_to_return": [],
        }

        args = node.args
        all_args = list(args.posonlyargs) + list(args.args)
        if args.vararg:
            all_args.append(args.vararg)
        all_args.extend(args.kwonlyargs)
        if args.kwarg:
            all_args.append(args.kwarg)

        defaults = args.defaults
        default_offset = len(all_args) - len(defaults)
        for i, arg in enumerate(all_args):
            arg_name = arg.arg
            df["parameters"].append(arg_name)
            if defaults and default_offset <= i:
                default_val = _unparse_expr(defaults[i - default_offset])
                df["parameter_defaults"][arg_name] = default_val

        for child in _iter_function_body_generic(node):
            if isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name):
                        var = target.id
                        df["assignments"].append({
                            "var": var,
                            "line": getattr(child, "lineno", 0),
                            "kind": "assign",
                            "value": _unparse_expr(child.value),
                        })
                        df.setdefault("var_defs", {}).setdefault(var, []).append(getattr(child, "lineno", 0))
            elif isinstance(child, ast.AnnAssign):
                if isinstance(child.target, ast.Name):
                    var = child.target.id
                    df["assignments"].append({
                        "var": var,
                        "line": getattr(child, "lineno", 0),
                        "kind": "annotated_assign",
                        "value": _unparse_expr(child.value) if child.value else None,
                    })
                    df.setdefault("var_defs", {}).setdefault(var, []).append(getattr(child, "lineno", 0))
            elif isinstance(child, ast.AugAssign):
                if isinstance(child.target, ast.Name):
                    var = child.target.id
                    df["assignments"].append({
                        "var": var,
                        "line": getattr(child, "lineno", 0),
                        "kind": "aug_assign",
                        "value": _unparse_expr(child.value),
                        "op": type(child.op).__name__,
                    })
                    df.setdefault("var_defs", {}).setdefault(var, []).append(getattr(child, "lineno", 0))
            elif isinstance(child, ast.Return):
                df["returns"].append({
                    "value": _unparse_expr(child.value) if child.value else None,
                    "line": getattr(child, "lineno", 0),
                    "is_none": child.value is None,
                })
                if isinstance(child.value, ast.Name):
                    df["param_to_return"].append({
                        "param": child.value.id,
                        "return_line": getattr(child, "lineno", 0),
                        "via_var": None,
                    })
                # Trace: if a variable was assigned earlier and is now returned,
                # record the var->return link (variable propagation).
                if isinstance(child.value, ast.Name):
                    ret_var = child.value.id
                    if ret_var in df["var_defs"]:
                        df.setdefault("var_to_return", []).append({
                            "var": ret_var,
                            "def_lines": list(df["var_defs"][ret_var]),
                            "return_line": getattr(child, "lineno", 0),
                        })
            elif isinstance(child, ast.Yield):
                df["yields"].append({
                    "value": _unparse_expr(child.value) if child.value else None,
                    "line": getattr(child, "lineno", 0),
                })
            elif isinstance(child, ast.Raise):
                df["raises"].append({
                    "exception": _unparse_expr(child.exc) if child.exc else None,
                    "line": getattr(child, "lineno", 0),
                })

        return df


class RepositoryIndex:
    """In-memory index of all extracted EvidenceItems and structural links."""

    def __init__(self) -> None:
        self.items: dict[str, EvidenceItem] = {}
        self.test_to_symbol_links: dict[str, list[str]] = {}
        self.symbol_to_test_links: dict[str, list[str]] = {}
        self.call_graph: dict[str, list[str]] = {}       # symbol_id -> list of callee symbol_ids
        self.call_graph_reverse: dict[str, list[str]] = {}  # symbol_id -> list of caller symbol_ids
        self.import_aliases_by_path: dict[str, dict[str, tuple[str, str]]] = {}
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

    def get_call_graph(self) -> dict[str, list[str]]:
        """Return the resolved interprocedural call graph: caller_id -> [callee_id, ...]."""
        return self.call_graph

    def get_callers(self, symbol_id: str) -> list[str]:
        """Return the set of symbol IDs that call the given symbol."""
        return self.call_graph_reverse.get(symbol_id, [])

    def get_callees(self, symbol_id: str) -> list[str]:
        """Return the set of symbol IDs called by the given symbol."""
        return self.call_graph.get(symbol_id, [])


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
                index.import_aliases_by_path[rel_path] = visitor.import_aliases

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

        # Build normalized-endpoint -> symbol_ids lookup (O(symbols) instead of O(tests*symbols))
        endpoint_to_symbols: dict[str, list[str]] = {}
        for s in symbols:
            for s_ep in s.http_endpoints:
                norm_ep = _norm(s_ep)
                endpoint_to_symbols.setdefault(norm_ep, []).append(s.id)

        for ep in t.http_endpoints:
            norm_ep = _norm(ep)
            for s_id in endpoint_to_symbols.get(norm_ep, []):
                if s_id not in t_links:
                    t_links.append(s_id)
                    index.symbol_to_test_links.setdefault(s_id, []).append(t.id)

        index.test_to_symbol_links[t.id] = sorted(set(t_links))

    # --- Phase 6: Resolve call edges + build interprocedural call graph ---
    _finalize_all(index)

    return index
