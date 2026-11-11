from pathlib import Path

from backend.app.lang.adapters.cpp import CppAdapter
from backend.app.lang import get_adapter_registry


def test_cpp_adapter_registered():
    r = get_adapter_registry()
    langs = [l.name for l in r.get_supported_languages()]
    assert "cpp" in langs


def test_cpp_adapter_parses_fixture():
    adapter = CppAdapter()
    repo = adapter.analyze_repository(Path("/Users/dell/Documents/Spectrail/examples/orders_api_cpp"))
    assert len(repo.modules) >= 6
    assert len(repo.classes) >= 3
    assert len(repo.functions) >= 10
    assert len(repo.test_cases) >= 4


def test_cpp_classes_and_inheritance():
    adapter = CppAdapter()
    repo = adapter.analyze_repository(Path("/Users/dell/Documents/Spectrail/examples/orders_api_cpp"))
    names = {c.name for c in repo.classes.values()}
    assert "OrderService" in names
    assert "Order" in names
    assert "OrderItem" in names


def test_cpp_includes_and_headers():
    adapter = CppAdapter()
    repo = adapter.analyze_repository(Path("/Users/dell/Documents/Spectrail/examples/orders_api_cpp"))
    # Check headers are parsed
    header_modules = [m for m in repo.modules.values() if m.path.endswith('.h')]
    assert len(header_modules) >= 3


def test_cpp_tests_and_assertions():
    adapter = CppAdapter()
    repo = adapter.analyze_repository(Path("/Users/dell/Documents/Spectrail/examples/orders_api_cpp"))
    assert len(repo.test_cases) >= 4
    # At least some assertions
    total_assertions = sum(len(t.assertions) for t in repo.test_cases)
    assert total_assertions >= 4


def test_cpp_malformed_handling():
    adapter = CppAdapter()
    import tempfile
    import os
    with tempfile.TemporaryDirectory() as td:
        bad_file = os.path.join(td, "bad.cpp")
        with open(bad_file, 'w') as f:
            f.write("this is not valid c++ code {{{{")
        try:
            repo = adapter.analyze_repository(Path(td))
            # Should not crash
            assert repo is not None
        except Exception:
            assert False, "Adapter should handle malformed files gracefully"
