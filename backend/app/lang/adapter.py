"""
backend/app/lang/adapter.py
===========================
Language adapter interface and registry.

Defines the contract for language-specific analyzers and provides a
registry for managing adapters. Future adapters (Java, JS/TS, C++) will
implement this interface.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from backend.app.lang.ir import RepositoryIR, ModuleIR

logger = logging.getLogger(__name__)


class LanguageInfo:
    """Information about a supported language."""
    
    def __init__(
        self,
        name: str,
        extensions: list[str],
        display_name: str,
        supports_semantics: bool = False,
    ):
        self.name = name
        self.extensions = extensions
        self.display_name = display_name
        self.supports_semantics = supports_semantics


class LanguageAdapter(ABC):
    """
    Abstract base class for language-specific code analyzers.
    
    Each adapter is responsible for:
    - Detecting if it can handle a file/language
    - Parsing source code (may use tree-sitter or native parsers)
    - Extracting symbols, imports, calls, tests, assertions
    - Building call graphs
    - Translating to language-independent IR
    
    Adapters should focus on parsing and extraction; shared logic
    (retrieval, verdicts, traceability) lives in the core engine.
    """
    
    @abstractmethod
    def get_language_info(self) -> LanguageInfo:
        """Get information about this language."""
        pass
    
    @abstractmethod
    def can_handle(self, file_path: Path) -> bool:
        """Check if this adapter can handle the given file."""
        pass
    
    @abstractmethod
    def analyze_file(self, file_path: Path, repo_root: Path) -> ModuleIR | None:
        """Analyze a single file and return ModuleIR."""
        pass
    
    @abstractmethod
    def analyze_repository(self, repo_root: Path) -> RepositoryIR:
        """Analyze entire repository and return RepositoryIR."""
        pass
    
    def get_dependencies(self) -> list[str]:
        """Get list of external dependencies required by this adapter."""
        return []
    
    def supports_incremental(self) -> bool:
        """Whether this adapter supports incremental analysis."""
        return True


class AdapterRegistry:
    """Registry for language adapters."""
    
    def __init__(self):
        self._adapters: list[LanguageAdapter] = []
        self._extension_map: dict[str, LanguageAdapter] = {}
    
    def register(self, adapter: LanguageAdapter) -> None:
        """Register a language adapter."""
        self._adapters.append(adapter)
        info = adapter.get_language_info()
        for ext in info.extensions:
            self._extension_map[ext.lower()] = adapter
        logger.debug(f"Registered adapter for {info.display_name}")
    
    def get_adapter_for_file(self, file_path: Path) -> LanguageAdapter | None:
        """Get adapter that can handle the given file."""
        ext = file_path.suffix.lower()
        if ext in self._extension_map:
            adapter = self._extension_map[ext]
            if adapter.can_handle(file_path):
                return adapter
        # Try each adapter
        for adapter in self._adapters:
            if adapter.can_handle(file_path):
                return adapter
        return None
    
    def get_adapter_for_language(self, language: str) -> LanguageAdapter | None:
        """Get adapter for a specific language."""
        for adapter in self._adapters:
            if adapter.get_language_info().name == language:
                return adapter
        return None

    def get_adapters_for_extensions(self, extensions: set[str]) -> list[LanguageAdapter]:
        """Return adapters that can handle at least one of the given extensions."""
        result: list[LanguageAdapter] = []
        for adapter in self._adapters:
            info = adapter.get_language_info()
            if any(ext in extensions for ext in info.extensions):
                result.append(adapter)
        return result
    
    def get_supported_languages(self) -> list[LanguageInfo]:
        """Get all supported languages."""
        return [adapter.get_language_info() for adapter in self._adapters]
    
    def get_supported_extensions(self) -> set[str]:
        """Get all supported file extensions."""
        return set(self._extension_map.keys())


# Global registry instance
_registry = AdapterRegistry()


def _register_default_adapters() -> None:
    """Register default adapters."""
    try:
        from backend.app.lang.adapters.python import PythonAdapter
        _registry.register(PythonAdapter())
    except Exception as e:
        logger.warning(f"Failed to register Python adapter: {e}")
    
    try:
        from backend.app.lang.adapters.java import JavaAdapter
        _registry.register(JavaAdapter())
    except Exception as e:
        logger.warning(f"Failed to register Java adapter: {e}")
    
    try:
        from backend.app.lang.adapters.javascript import JavaScriptAdapter
        _registry.register(JavaScriptAdapter())
    except Exception as e:
        logger.warning(f"Failed to register JavaScript adapter: {e}")
    
    try:
        from backend.app.lang.adapters.typescript import TypeScriptAdapter
        _registry.register(TypeScriptAdapter())
    except Exception as e:
        logger.warning(f"Failed to register TypeScript adapter: {e}")
    
    try:
        from backend.app.lang.adapters.cpp import CppAdapter
        _registry.register(CppAdapter())
    except Exception as e:
        logger.warning(f"Failed to register C++ adapter: {e}")


_register_default_adapters()


def get_adapter_registry() -> AdapterRegistry:
    """Get the global adapter registry."""
    return _registry
