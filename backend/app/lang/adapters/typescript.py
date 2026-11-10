"""
backend/app/lang/adapters/typescript.py
========================================
TypeScript language adapter using TypeScript Compiler API for semantic analysis.
"""

from __future__ import annotations

import logging
from pathlib import Path

from backend.app.lang.adapter import LanguageAdapter, LanguageInfo
from backend.app.lang.ir import RepositoryIR
from backend.app.lang.adapters.typescript_compiler import TypeScriptCompilerAdapter

logger = logging.getLogger(__name__)


class TypeScriptAdapter(LanguageAdapter):
    def __init__(self):
        self._compiler = TypeScriptCompilerAdapter()
    
    def get_language_info(self) -> LanguageInfo:
        return LanguageInfo(
            name="typescript",
            extensions=[".ts", ".tsx"],
            display_name="TypeScript",
            supports_semantics=True,
        )
    
    def can_handle(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in [".ts", ".tsx"]
    
    def get_dependencies(self) -> list[str]:
        return ["typescript"]
    
    def analyze_file(self, file_path: Path, repo_root: Path) -> None:
        # Use repository-level analysis for better semantic resolution
        return None
    
    def analyze_repository(self, repo_root: Path) -> RepositoryIR:
        return self._compiler.analyze_repository(repo_root)


def create_typescript_adapter() -> TypeScriptAdapter:
    return TypeScriptAdapter()
