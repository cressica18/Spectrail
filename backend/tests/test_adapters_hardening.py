import os
import tempfile
from pathlib import Path

from backend.app.lang import get_adapter_registry
from backend.app.lang.adapters.java import JavaAdapter
from backend.app.lang.adapters.javascript import JavaScriptAdapter
from backend.app.lang.adapters.typescript import TypeScriptAdapter


def test_java_adapter_parses_fixture():
    adapter = JavaAdapter()
    repo = adapter.analyze_repository(Path("/Users/dell/Documents/Spectrail/backend/tests/fixtures/java_simple"))
    assert len(repo.modules) >= 1
    assert len(repo.functions) >= 4
    assert len(repo.test_cases) >= 4


def test_js_adapter_parses_fixture():
    adapter = JavaScriptAdapter()
    repo = adapter.analyze_repository(Path("/Users/dell/Documents/Spectrail/examples/orders_api_js"))
    assert len(repo.modules) >= 4
    assert len(repo.functions) >= 4
    assert len(repo.test_cases) >= 10


def test_ts_adapter_parses_fixture_with_compiler():
    adapter = TypeScriptAdapter()
    repo = adapter.analyze_repository(Path("/Users/dell/Documents/Spectrail/examples/orders_api_ts"))
    assert len(repo.modules) >= 3
    assert len(repo.functions) >= 4
    assert len(repo.classes) >= 1
    assert len(repo.test_cases) >= 4


def test_registry_has_all_adapters():
    r = get_adapter_registry()
    langs = [l.name for l in r.get_supported_languages()]
    assert "java" in langs
    assert "javascript" in langs
    assert "typescript" in langs
