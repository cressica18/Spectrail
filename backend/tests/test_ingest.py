"""
backend/tests/test_ingest.py
============================
Unit tests for archive validation, safe extraction, security defenses, and canonical hashing.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from backend.app.ingest.extractor import (
    ExtractionError,
    canonical_tree_hash,
    safe_extract_zip,
)
from backend.app.limits import JobLimits


def _make_zip(files: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            if isinstance(data, str):
                data = data.encode("utf-8")
            zf.writestr(name, data)
    return buf.getvalue()


def test_safe_extract_valid_archive(tmp_path: Path) -> None:
    data = _make_zip({
        "app.py": "print('hello')",
        "tests/test_sample.py": "def test_ok(): assert True",
        "README.md": "# Readme",
    })
    target = tmp_path / "extracted"
    extracted = safe_extract_zip(data, target)

    assert "app.py" in extracted
    assert "tests/test_sample.py" in extracted
    assert "README.md" in extracted
    assert (target / "app.py").read_text() == "print('hello')"


def test_safe_extract_rejects_zip_slip(tmp_path: Path) -> None:
    data = _make_zip({
        "../../evil.py": "print('evil')",
        "app.py": "print('ok')",
    })
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError) as exc_info:
        safe_extract_zip(data, target)
    assert "traversal" in str(exc_info.value).lower()


def test_safe_extract_rejects_absolute_path(tmp_path: Path) -> None:
    data = _make_zip({
        "/etc/passwd": "root:x:0:0",
    })
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError) as exc_info:
        safe_extract_zip(data, target)
    assert "absolute path" in str(exc_info.value).lower()


def test_safe_extract_rejects_disallowed_extension(tmp_path: Path) -> None:
    data = _make_zip({
        "malware.exe": b"\x4d\x5a\x90\x00",
    })
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError) as exc_info:
        safe_extract_zip(data, target)
    assert "disallowed extension" in str(exc_info.value).lower()


def test_safe_extract_rejects_max_files_exceeded(tmp_path: Path) -> None:
    custom_limits = JobLimits(max_files=3)
    data = _make_zip({
        "f1.py": "1",
        "f2.py": "2",
        "f3.py": "3",
        "f4.py": "4",
    })
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError) as exc_info:
        safe_extract_zip(data, target, limits=custom_limits)
    assert "too many entries" in str(exc_info.value).lower()


def test_safe_extract_rejects_single_file_oversize(tmp_path: Path) -> None:
    custom_limits = JobLimits(max_file_size_bytes=10)
    data = _make_zip({
        "large.py": "x" * 20,
    })
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError) as exc_info:
        safe_extract_zip(data, target, limits=custom_limits)
    assert "exceeds single file limit" in str(exc_info.value).lower()


def test_safe_extract_rejects_uncompressed_bomb(tmp_path: Path) -> None:
    custom_limits = JobLimits(max_extracted_size_bytes=50)
    data = _make_zip({
        "f1.py": "a" * 30,
        "f2.py": "b" * 30,
    })
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError) as exc_info:
        safe_extract_zip(data, target, limits=custom_limits)
    assert "uncompressed size exceeds limit" in str(exc_info.value).lower()


def test_safe_extract_rejects_compressed_oversize(tmp_path: Path) -> None:
    custom_limits = JobLimits(max_upload_size_bytes=10)
    data = _make_zip({"a.py": "hello world from python"})
    target = tmp_path / "extracted"
    with pytest.raises(ExtractionError) as exc_info:
        safe_extract_zip(data, target, limits=custom_limits)
    assert "maximum compressed size" in str(exc_info.value).lower()


def test_canonical_tree_hash_deterministic(tmp_path: Path) -> None:
    dir1 = tmp_path / "d1"
    dir2 = tmp_path / "d2"
    dir1.mkdir()
    dir2.mkdir()

    (dir1 / "b.py").write_text("content B")
    (dir1 / "a.py").write_text("content A")

    # Write in different order
    (dir2 / "a.py").write_text("content A")
    (dir2 / "b.py").write_text("content B")

    h1 = canonical_tree_hash(dir1)
    h2 = canonical_tree_hash(dir2)
    assert h1 == h2

    # Change content
    (dir2 / "b.py").write_text("modified B")
    assert canonical_tree_hash(dir1) != canonical_tree_hash(dir2)
