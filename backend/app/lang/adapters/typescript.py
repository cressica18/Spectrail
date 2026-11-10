"""
backend/app/lang/adapters/typescript.py
========================================
TypeScript language adapter using esprima with limited TS support.
Falls back gracefully; uses JavaScriptAdapter logic where possible.
"""

from __future__ import annotations

import hashlib
import logging
import os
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
from backend.app.lang.adapters.javascript import JavaScriptAdapter

logger = logging.getLogger(__name__)


class TypeScriptAdapter(JavaScriptAdapter):
    def get_language_info(self) -> LanguageInfo:
        return LanguageInfo(
            name="typescript",
            extensions=[".ts", ".tsx"],
            display_name="TypeScript",
            supports_semantics=False,
        )
    
    def can_handle(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in [".ts", ".tsx"]
    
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
        
        # Strip common TS syntax for basic parsing
        stripped = content
        # Remove type annotations in function params/returns (simple)
        import re
        # Remove interface declarations
        stripped = re.sub(r'^\s*interface\s+\w+[^\{]+\{[^\}]*\}\s*', '', stripped, flags=re.M)
        # Remove type aliases
        stripped = re.sub(r'^\s*type\s+\w+\s*=.*?;\s*', '', stripped, flags=re.M | re.S)
        # Remove : Type annotations
        stripped = re.sub(r':\s*[A-Za-z][A-Za-z0-9<>\[\]\|\.]*(\s*\|\s*[A-Za-z][A-Za-z0-9<>\[\]\|\.]*)*', '', stripped)
        # Remove access modifiers
        stripped = re.sub(r'\b(public|private|protected|readonly)\s+', '', stripped)
        # Remove implements
        stripped = re.sub(r'\bimplements\s+[A-Za-z][A-Za-z0-9, ]+', '', stripped)
        # Remove export type
        stripped = re.sub(r'\bexport\s+type\b', 'export', stripped)
        
        try:
            ast_tree = esprima.parseModule(stripped, {'loc': True, 'range': True})
        except Exception:
            try:
                ast_tree = esprima.parseScript(stripped, {'loc': True, 'range': True})
            except Exception as e:
                logger.warning(f"Failed to parse TS {file_path}: {e}")
                return None
        
        rel_path = file_path.relative_to(repo_root).as_posix()
        is_test_file = ('test' in rel_path or 'spec' in rel_path or 
                       file_path.name.endswith('.test.ts') or file_path.name.endswith('.spec.ts') or
                       file_path.name.endswith('.test.tsx') or file_path.name.endswith('.spec.tsx'))
        
        module = ModuleIR(path=rel_path, language="typescript", content_hash=hashlib.sha256(content.encode()).hexdigest())
        body = getattr(ast_tree, 'body', []) if hasattr(ast_tree, 'body') else ast_tree.get('body', [])
        for item in body:
            self._walk_node(item, module, rel_path, is_test_file)
        return module
    
    def analyze_repository(self, repo_root: Path) -> RepositoryIR:
        repo_root = repo_root.resolve()
        repo_ir = RepositoryIR(repo_path=str(repo_root), languages=["typescript"])
        for dirpath, dirnames, filenames in os.walk(repo_root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "node_modules"]
            for fn in filenames:
                if not fn.endswith(('.ts', '.tsx')):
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


def create_typescript_adapter() -> TypeScriptAdapter:
    return TypeScriptAdapter()
