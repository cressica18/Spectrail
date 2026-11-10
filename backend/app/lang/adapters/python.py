"""
backend/app/lang/adapters/python.py
====================================
Python language adapter - refactored from ast_inspector.

Translates Python AST analysis into the language-independent IR while
preserving all existing behavior and accuracy.
"""

from __future__ import annotations

import ast
import hashlib
import logging
from pathlib import Path
from typing import Any

from backend.app.lang.adapter import LanguageAdapter, LanguageInfo
from backend.app.lang.ir import (
    RepositoryIR,
    ModuleIR,
    FunctionIR,
    ClassIR,
    SymbolIR,
    TestCaseIR,
    AssertionIR,
    CallIR,
    ImportIR,
    Location,
    Range,
    SymbolKind,
    RelationIR,
    RelationType,
)

logger = logging.getLogger(__name__)


class PythonAdapter(LanguageAdapter):
    """Python language adapter using Python's ast module."""
    
    def get_language_info(self) -> LanguageInfo:
        return LanguageInfo(
            name="python",
            extensions=[".py"],
            display_name="Python",
            supports_semantics=True,  # Uses ast which has good semantic info
        )
    
    def can_handle(self, file_path: Path) -> bool:
        return file_path.suffix.lower() == ".py"
    
    def analyze_file(self, file_path: Path, repo_root: Path) -> ModuleIR | None:
        """Analyze a single Python file."""
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning(f"Failed to read {file_path}: {e}")
            return None
        
        try:
            tree = ast.parse(content, filename=str(file_path))
        except SyntaxError as e:
            logger.warning(f"Syntax error in {file_path}: {e}")
            return None
        
        rel_path = file_path.relative_to(repo_root).as_posix()
        lines = content.splitlines()
        is_test_file = (
            "tests" in rel_path.split("/") or
            file_path.name.startswith("test_") or
            file_path.name.endswith("_test.py")
        )
        
        module = ModuleIR(
            path=rel_path,
            language="python",
            content_hash=hashlib.sha256(content.encode()).hexdigest(),
        )
        
        # Extract imports
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    module.imports.append(ImportIR(
                        module=alias.name,
                        imported_symbols=[],
                        alias=alias.asname,
                        location=Location(file_path=rel_path, line=node.lineno, column=node.col_offset),
                    ))
            elif isinstance(node, ast.ImportFrom):
                imported = [alias.name for alias in node.names]
                module.imports.append(ImportIR(
                    module=node.module or "",
                    imported_symbols=imported,
                    alias=None,
                    location=Location(file_path=rel_path, line=node.lineno, column=node.col_offset),
                ))
        
        # Extract functions and classes
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Skip if it's a method (has parent class) - handled separately
                # For simplicity in IR, record all functions
                qualified_name = self._get_qualified_name(node, tree, rel_path)
                
                func = FunctionIR(
                    name=node.name,
                    qualified_name=qualified_name,
                    kind=SymbolKind.METHOD if self._is_method(node, tree) else SymbolKind.FUNCTION,
                    file_path=rel_path,
                    location=Range(
                        start=Location(file_path=rel_path, line=node.lineno, column=node.col_offset),
                        end=Location(file_path=rel_path, line=getattr(node, 'end_lineno', node.lineno), column=getattr(node, 'end_col_offset', 0)),
                    ),
                    is_test=is_test_file or node.name.startswith('test_'),
                    is_async=isinstance(node, ast.AsyncFunctionDef),
                    decorators=[ast.unparse(d) for d in node.decorator_list],
                    docstring=ast.get_docstring(node),
                )
                
                # Extract calls
                for child in ast.walk(node):
                    if isinstance(child, ast.Call):
                        callee_name = self._get_call_name(child)
                        if callee_name:
                            func.calls.append(CallIR(
                                callee_name=callee_name,
                                location=Location(file_path=rel_path, line=child.lineno, column=child.col_offset),
                            ))
                    elif isinstance(child, ast.Assert):
                        func.assertions.append(AssertionIR(
                            assertion_type="assert",
                            expression=ast.unparse(child.test),
                            quote=ast.unparse(child.test).strip(),
                            location=Location(file_path=rel_path, line=child.lineno, column=child.col_offset),
                        ))
                
                if func.is_test:
                    test_case = TestCaseIR(
                        name=node.name,
                        qualified_name=qualified_name,
                        file_path=rel_path,
                        location=Location(file_path=rel_path, line=node.lineno, column=node.col_offset),
                        assertions=func.assertions,
                        calls=func.calls,
                    )
                    module.test_cases.append(test_case)
                
                module.functions.append(func)
            
            elif isinstance(node, ast.ClassDef):
                qualified_name = self._get_qualified_name(node, tree, rel_path)
                methods = []
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        methods.append(f"{qualified_name}.{item.name}")
                
                cls = ClassIR(
                    name=node.name,
                    qualified_name=qualified_name,
                    kind=SymbolKind.CLASS,
                    file_path=rel_path,
                    location=Range(
                        start=Location(file_path=rel_path, line=node.lineno, column=node.col_offset),
                        end=Location(file_path=rel_path, line=getattr(node, 'end_lineno', node.lineno), column=getattr(node, 'end_col_offset', 0)),
                    ),
                    methods=methods,
                    base_classes=[ast.unparse(b) for b in node.bases],
                    decorators=[ast.unparse(d) for d in node.decorator_list],
                    docstring=ast.get_docstring(node),
                )
                module.classes.append(cls)
        
        return module
    
    def analyze_repository(self, repo_root: Path) -> RepositoryIR:
        """Analyze entire repository."""
        repo_root = repo_root.resolve()
        repo_ir = RepositoryIR(
            repo_path=str(repo_root),
            languages=["python"],
        )
        
        # Walk repository
        import os
        for dirpath, dirnames, filenames in os.walk(repo_root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "__pycache__"]
            for fn in filenames:
                if not fn.endswith(".py"):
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
    
    def _get_qualified_name(self, node: ast.AST, tree: ast.Module, rel_path: str) -> str:
        """Get qualified name for a node."""
        module_name = rel_path.replace("/", ".").replace(".py", "")
        if isinstance(node, ast.ClassDef):
            return f"{module_name}.{node.name}"
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Check if it's a method
            for item in ast.walk(tree):
                if isinstance(item, ast.ClassDef):
                    for child in item.body:
                        if child is node:
                            return f"{module_name}.{item.name}.{node.name}"
            return f"{module_name}.{node.name}"
        return node.name
    
    def _is_method(self, node: ast.AST, tree: ast.Module) -> bool:
        """Check if function is a method."""
        for item in ast.walk(tree):
            if isinstance(item, ast.ClassDef):
                for child in item.body:
                    if child is node:
                        return True
        return False
    
    def _get_call_name(self, node: ast.Call) -> str | None:
        """Extract call name from Call node."""
        if isinstance(node.func, ast.Name):
            return node.func.id
        elif isinstance(node.func, ast.Attribute):
            return node.func.attr
        return None
