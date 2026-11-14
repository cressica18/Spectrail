"""
backend/app/lang/adapters/javascript.py
========================================
JavaScript and TypeScript language adapter.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from pathlib import Path

try:
    import esprima
    ESPRIMA_AVAILABLE = True
except ImportError:
    esprima = None
    ESPRIMA_AVAILABLE = False

from backend.app.lang.adapter import LanguageAdapter, LanguageInfo
from backend.app.lang.ir import (
    RepositoryIR, ModuleIR, FunctionIR, ClassIR, TestCaseIR, AssertionIR,
    CallIR, ImportIR, Location, Range, SymbolKind
)

logger = logging.getLogger(__name__)


class JavaScriptAdapter(LanguageAdapter):
    def get_language_info(self) -> LanguageInfo:
        return LanguageInfo(
            name="javascript",
            extensions=[".js", ".jsx"],
            display_name="JavaScript",
            supports_semantics=False,
        )
    
    def can_handle(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in [".js", ".jsx"]
    
    def get_dependencies(self) -> list[str]:
        return ["esprima"]
    
    def analyze_file(self, file_path: Path, repo_root: Path) -> ModuleIR | None:
        if not ESPRIMA_AVAILABLE:
            return None
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning(f"Failed to read {file_path}: {e}")
            return None
        
        try:
            ast_tree = esprima.parseModule(content, {'loc': True, 'range': True})
        except Exception:
            try:
                ast_tree = esprima.parseScript(content, {'loc': True, 'range': True})
            except Exception as e:
                logger.warning(f"Failed to parse {file_path}: {e}")
                return None
        
        rel_path = file_path.relative_to(repo_root).as_posix()
        is_test_file = ('test' in rel_path or 'spec' in rel_path or 
                       file_path.name.endswith('.test.js') or file_path.name.endswith('.spec.js') or
                       file_path.name.endswith('.test.jsx') or file_path.name.endswith('.spec.jsx'))
        
        module = ModuleIR(path=rel_path, language="javascript", content_hash=hashlib.sha256(content.encode()).hexdigest())
        body = getattr(ast_tree, 'body', []) if hasattr(ast_tree, 'body') else ast_tree.get('body', [])
        for item in body:
            self._walk_node(item, module, rel_path, is_test_file)
        return module
    
    def _walk_node(self, node, module, rel_path, is_test_file, parent_class=None):
        if node is None: return
        node_type = getattr(node, 'type', None) or (node.get('type') if isinstance(node, dict) else None)
        if not node_type: return
        
        if node_type == 'ImportDeclaration':
            source = getattr(node, 'source', None)
            if source:
                src_val = getattr(source, 'value', None) or (source.get('value') if isinstance(source, dict) else '')
            else:
                src_val = ''
            module.imports.append(ImportIR(module=src_val or '', imported_symbols=[]))
        
        elif node_type == 'VariableDeclaration':
            for decl in getattr(node, 'declarations', []) or []:
                init = getattr(decl, 'init', None)
                if init:
                    init_type = getattr(init, 'type', None)
                    if init_type in ('FunctionExpression', 'ArrowFunctionExpression'):
                        id_node = getattr(decl, 'id', None)
                        name = getattr(id_node, 'name', None) or 'anonymous'
                        self._add_function(module, rel_path, is_test_file, name, init, parent_class)
        
        elif node_type == 'FunctionDeclaration':
            id_node = getattr(node, 'id', None)
            name = getattr(id_node, 'name', None) or 'anonymous'
            self._add_function(module, rel_path, is_test_file, name, node, parent_class)
        
        elif node_type == 'ClassDeclaration':
            id_node = getattr(node, 'id', None)
            name = getattr(id_node, 'name', None) or 'Anonymous'
            loc_node = getattr(node, 'loc', None)
            loc = getattr(loc_node, 'start', None) if loc_node else {}
            line = getattr(loc, 'line', 1) if loc else 1
            col = getattr(loc, 'column', 0) if loc else 0
            base = rel_path.replace('.js','').replace('.jsx','').replace('/','.')
            qualified_name = f"{base}:{name}"
            cls = ClassIR(name=name, qualified_name=qualified_name, kind=SymbolKind.CLASS, file_path=rel_path,
                          location=Range(start=Location(file_path=rel_path, line=line, column=col), end=Location(file_path=rel_path, line=line, column=col)),
                          methods=[])
            module.classes.append(cls)
            body_node = getattr(node, 'body', None)
            if body_node:
                for m in getattr(body_node, 'body', []) or []:
                    self._walk_node(m, module, rel_path, is_test_file, parent_class=name)
        
        elif node_type == 'MethodDefinition':
            key = getattr(node, 'key', None)
            name = getattr(key, 'name', None) or 'anonymous'
            value = getattr(node, 'value', None)
            self._add_function(module, rel_path, is_test_file, name, value, parent_class)
        
        elif node_type == 'ExpressionStatement':
            expr = getattr(node, 'expression', None)
            if expr: self._walk_node(expr, module, rel_path, is_test_file, parent_class)
        
        elif node_type == 'CallExpression':
            callee = getattr(node, 'callee', None)
            if callee and getattr(callee, 'type', None) == 'Identifier':
                cname = getattr(callee, 'name', None) or ''
                # Only actual test cases (it/test), not describe suites.
                if cname in ('it', 'test') and is_test_file:
                    loc_node = getattr(node, 'loc', None)
                    loc = getattr(loc_node, 'start', None) if loc_node else {}
                    line = getattr(loc, 'line', 1) if loc else 1
                    col = getattr(loc, 'column', 0) if loc else 0
                    args = getattr(node, 'arguments', []) or []
                    test_name = 'anonymous'
                    if args and getattr(args[0], 'type', None) == 'Literal':
                        test_name = getattr(args[0], 'value', None) or 'anonymous'
                    base = rel_path.replace('.js','').replace('.jsx','').replace('/','.')
                    qualified_name = f"{base}:{test_name}"
                    test_case = TestCaseIR(name=test_name, qualified_name=qualified_name, file_path=rel_path,
                                           location=Location(file_path=rel_path, line=line, column=col))
                    if len(args) >= 2:
                        self._extract_calls_assertions(args[1], test_case, rel_path)
                    module.test_cases.append(test_case)
            self._extract_calls_assertions(node, module, rel_path)
        
        for key in dir(node):
            if key.startswith('_') or key in ('loc', 'range', 'type', 'sourceType'): continue
            try:
                val = getattr(node, key)
            except: continue
            if val is None or isinstance(val, (str, int, float, bool)): continue
            if hasattr(val, 'type'):
                self._walk_node(val, module, rel_path, is_test_file, parent_class)
            elif isinstance(val, list):
                for item in val:
                    if item is None: continue
                    if hasattr(item, 'type'):
                        self._walk_node(item, module, rel_path, is_test_file, parent_class)
    
    def _add_function(self, module, rel_path, is_test_file, name, func_node, parent_class=None):
        if not func_node: return
        loc_node = getattr(func_node, 'loc', None)
        loc = getattr(loc_node, 'start', None) if loc_node else {}
        line = getattr(loc, 'line', 1) if loc else 1
        col = getattr(loc, 'column', 0) if loc else 0
        base = rel_path.replace('.js','').replace('.jsx','').replace('/','.')
        if parent_class:
            qualified_name = f"{base}:{parent_class}.{name}"
            kind = SymbolKind.METHOD
        else:
            qualified_name = f"{base}:{name}"
            kind = SymbolKind.FUNCTION
        func = FunctionIR(name=name, qualified_name=qualified_name, kind=kind, file_path=rel_path,
                          location=Range(start=Location(file_path=rel_path, line=line, column=col), end=Location(file_path=rel_path, line=line, column=col)),
                          is_test=is_test_file or name.startswith('test'))
        self._extract_calls_assertions(func_node, func, rel_path)
        module.functions.append(func)
    
    def _extract_calls_assertions(self, node, func_or_test_or_module, rel_path):
        if node is None: return
        node_type = getattr(node, 'type', None)
        if node_type == 'CallExpression':
            callee = getattr(node, 'callee', None)
            if callee:
                ctype = getattr(callee, 'type', None)
                loc_node = getattr(node, 'loc', None)
                loc = getattr(loc_node, 'start', None) if loc_node else {}
                line = getattr(loc, 'line', 1) if loc else 1
                col = getattr(loc, 'column', 0) if loc else 0
                if ctype == 'Identifier':
                    cname = getattr(callee, 'name', None) or ''
                    try: func_or_test_or_module.calls.append(CallIR(callee_name=cname, location=Location(file_path=rel_path, line=line, column=col)))
                    except: pass
                    if cname in ('expect', 'assert'):
                        try: func_or_test_or_module.assertions.append(AssertionIR(assertion_type=cname, expression=cname, quote=f"{cname}(...)", location=Location(file_path=rel_path, line=line, column=col)))
                        except: pass
                elif ctype == 'MemberExpression':
                    prop = getattr(callee, 'property', None)
                    pname = getattr(prop, 'name', None) or ''
                    try: func_or_test_or_module.calls.append(CallIR(callee_name=pname, location=Location(file_path=rel_path, line=line, column=col)))
                    except: pass
                    if pname.startswith('to') or pname in ('toBe', 'toEqual', 'toThrow', 'toHaveBeenCalled'):
                        try: func_or_test_or_module.assertions.append(AssertionIR(assertion_type=pname, expression=pname, quote=f"expect().{pname}", location=Location(file_path=rel_path, line=line, column=col)))
                        except: pass
        for key in dir(node):
            if key.startswith('_') or key in ('loc', 'range', 'type'): continue
            try: val = getattr(node, key)
            except: continue
            if val is None or isinstance(val, (str, int, float, bool)): continue
            if hasattr(val, 'type'):
                self._extract_calls_assertions(val, func_or_test_or_module, rel_path)
            elif isinstance(val, list):
                for item in val:
                    if item is None: continue
                    if hasattr(item, 'type'):
                        self._extract_calls_assertions(item, func_or_test_or_module, rel_path)
    
    def analyze_repository(self, repo_root: Path) -> RepositoryIR:
        repo_root = repo_root.resolve()
        repo_ir = RepositoryIR(repo_path=str(repo_root), languages=["javascript"])
        for dirpath, dirnames, filenames in os.walk(repo_root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "node_modules"]
            for fn in filenames:
                if not fn.endswith(('.js', '.jsx')):
                    continue
                file_path = Path(dirpath) / fn
                module_ir = self.analyze_file(file_path, repo_root)
                if module_ir:
                    repo_ir.modules[module_ir.path] = module_ir
                    for func in module_ir.functions:
                        repo_ir.functions[func.qualified_name] = func
                    for cls in module_ir.classes:
                        repo_ir.classes[cls.qualified_name] = cls
                    repo_ir.test_cases.extend(module_ir.test_cases)
        return repo_ir


def create_javascript_adapter() -> JavaScriptAdapter:
    return JavaScriptAdapter()
