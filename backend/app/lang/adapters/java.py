"""
backend/app/lang/adapters/java.py
==================================
Java language adapter using javalang for parsing.

Supports Java source files, packages, imports, classes/interfaces/enums,
methods/constructors/fields, method calls, inheritance, qualified names,
JUnit 4/5 and TestNG test discovery, and assertion extraction.
Translates to language-independent IR.
"""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from typing import Any

try:
    import javalang
    from javalang import tree
    JAVALANG_AVAILABLE = True
except ImportError:
    javalang = None
    tree = None
    JAVALANG_AVAILABLE = False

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
)

logger = logging.getLogger(__name__)


class JavaAdapter(LanguageAdapter):
    """Java language adapter using javalang parser."""
    
    def get_language_info(self) -> LanguageInfo:
        return LanguageInfo(
            name="java",
            extensions=[".java"],
            display_name="Java",
            supports_semantics=False,  # javalang is syntax-focused
        )
    
    def can_handle(self, file_path: Path) -> bool:
        return file_path.suffix.lower() == ".java"
    
    def get_dependencies(self) -> list[str]:
        return ["javalang"]
    
    def analyze_file(self, file_path: Path, repo_root: Path) -> ModuleIR | None:
        if not JAVALANG_AVAILABLE:
            logger.warning("javalang not available, cannot parse Java files")
            return None
        
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning(f"Failed to read {file_path}: {e}")
            return None
        
        try:
            ast_tree = javalang.parse.parse(content)
        except Exception as e:
            logger.warning(f"Failed to parse {file_path}: {e}")
            return None
        
        rel_path = file_path.relative_to(repo_root).as_posix()
        module = ModuleIR(
            path=rel_path,
            language="java",
            content_hash=hashlib.sha256(content.encode()).hexdigest(),
        )
        
        # Package
        package_name = ""
        if ast_tree.package:
            package_name = ast_tree.package.name
        
        # Imports
        for imp in ast_tree.imports:
            module.imports.append(ImportIR(
                module=imp.path,
                imported_symbols=[imp.path.split('.')[-1]] if imp.path else [],
                alias=None,
                is_relative=False,
            ))
        
        # Classes, interfaces, enums
        for path, node in ast_tree.filter(tree.TypeDeclaration):
            qualified_name = f"{package_name}.{node.name}" if package_name else node.name
            kind = SymbolKind.CLASS
            if isinstance(node, tree.InterfaceDeclaration):
                kind = SymbolKind.INTERFACE
            elif isinstance(node, tree.EnumDeclaration):
                kind = SymbolKind.CLASS
            
            base_classes = []
            if hasattr(node, 'extends') and node.extends:
                if isinstance(node.extends, list):
                    base_classes = [e.name for e in node.extends]
                else:
                    base_classes = [node.extends.name]
            
            interfaces = []
            if hasattr(node, 'implements') and node.implements:
                if isinstance(node.implements, list):
                    interfaces = [i.name for i in node.implements]
                else:
                    interfaces = [node.implements.name]
            
            cls = ClassIR(
                name=node.name,
                qualified_name=qualified_name,
                kind=kind,
                file_path=rel_path,
                location=Range(
                    start=Location(file_path=rel_path, line=node.position.line if node.position else 1, column=node.position.column if node.position else 0),
                    end=Location(file_path=rel_path, line=node.position.line if node.position else 1, column=node.position.column if node.position else 0),
                ),
                base_classes=base_classes,
                interfaces=interfaces,
            )
            module.classes.append(cls)
            
            # Methods
            for method in node.methods:
                method_qualified = f"{qualified_name}.{method.name}"
                is_test = self._is_test_method(method)
                
                func = FunctionIR(
                    name=method.name,
                    qualified_name=method_qualified,
                    kind=SymbolKind.METHOD,
                    file_path=rel_path,
                    location=Range(
                        start=Location(file_path=rel_path, line=method.position.line if method.position else 1, column=method.position.column if method.position else 0),
                        end=Location(file_path=rel_path, line=method.position.line if method.position else 1, column=method.position.column if method.position else 0),
                    ),
                    is_test=is_test,
                    is_static=method.modifiers and 'static' in method.modifiers,
                    decorators=[(a.name if hasattr(a, 'name') else str(a)) for a in (method.annotations or [])],
                )
                
                # Extract calls and assertions
                if method.body:
                    for node_call in self._walk_java_nodes(method.body):
                        if isinstance(node_call, tree.MethodInvocation):
                            func.calls.append(CallIR(
                                callee_name=node_call.member,
                                location=Location(file_path=rel_path, line=node_call.position.line if node_call.position else 1, column=node_call.position.column if node_call.position else 0),
                            ))
                            if node_call.member in ('assertEquals', 'assertTrue', 'assertFalse', 'assertNull', 'assertNotNull', 'assertThrows', 'assertArrayEquals'):
                                func.assertions.append(AssertionIR(
                                    assertion_type=node_call.member,
                                    expression=node_call.member,
                                    quote=f"{node_call.member}(... )",
                                    location=Location(file_path=rel_path, line=node_call.position.line if node_call.position else 1, column=node_call.position.column if node_call.position else 0),
                                ))
                
                if is_test:
                    test_case = TestCaseIR(
                        name=method.name,
                        qualified_name=method_qualified,
                        file_path=rel_path,
                        location=Location(file_path=rel_path, line=method.position.line if method.position else 1, column=method.position.column if method.position else 0),
                        assertions=func.assertions,
                        calls=func.calls,
                    )
                    module.test_cases.append(test_case)
                
                module.functions.append(func)
                cls.methods.append(method_qualified)
        
        return module
    
    def analyze_repository(self, repo_root: Path) -> RepositoryIR:
        repo_root = repo_root.resolve()
        repo_ir = RepositoryIR(
            repo_path=str(repo_root),
            languages=["java"],
        )
        
        for dirpath, dirnames, filenames in os.walk(repo_root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for fn in filenames:
                if not fn.endswith(".java"):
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
    
    def _is_test_method(self, method) -> bool:
        if method.annotations:
            for ann in method.annotations:
                ann_name = ann.name if hasattr(ann, 'name') else str(ann)
                if ann_name in ('Test', 'org.junit.Test', 'org.junit.jupiter.api.Test'):
                    return True
        return method.name.startswith('test') or method.name.startswith('Test')

    def _walk_java_nodes(self, node):
        """Recursively yield all javalang AST nodes under node (handles tuples/lists)."""
        if node is None:
            return
        if isinstance(node, list):
            for item in node:
                yield from self._walk_java_nodes(item)
        elif isinstance(node, tuple):
            for item in node:
                yield from self._walk_java_nodes(item)
        else:
            yield node
            children = getattr(node, 'children', None)
            if children:
                for child in children:
                    yield from self._walk_java_nodes(child)


def create_java_adapter() -> JavaAdapter:
    return JavaAdapter()
