"""
backend/tests/test_phase2_ingest_and_ast.py
============================================
Focused tests for Phase 2:
- PDF requirements ingestion and validation
- AST route discovery and import extraction
- Archive extraction hardening (sensitive files, zip bombs, yaml support)
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
import pytest
from pypdf import PdfWriter

from backend.app.ingest.extractor import safe_extract_zip, ExtractionError
from backend.app.ingest.requirements_parser import (
    parse_requirements,
    extract_text_from_pdf,
    RequirementsParseError,
)
from backend.app.inspector.ast_inspector import inspect_repository
from backend.app.limits import DEFAULT_LIMITS, JobLimits
from backend.app.schemas import EvidenceKind


def _create_test_pdf_bytes(text: str) -> bytes:
    """Generate a valid, in-memory PDF byte stream containing multi-line text."""
    lines = [l.replace("(", "\\(").replace(")", "\\)") for l in text.splitlines()]
    stream = "BT /F1 12 Tf 16 TL 72 712 Td (" + ") ' (".join(lines) + ") ' ET\n"
    stream_bytes = stream.encode("utf-8")
    pdf_content = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
        b"4 0 obj << /Length " + str(len(stream_bytes)).encode("ascii") + b" >> stream\n" + stream_bytes + b"endstream\nendobj\n"
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
        b"xref\n0 6\n0000000000 65535 f \n0000000010 00000 n \n0000000060 00000 n \n0000000117 00000 n \n0000000244 00000 n \n0000000344 00000 n \n"
        b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n430\n%%EOF\n"
    )
    return pdf_content



def test_pdf_requirements_extraction() -> None:
    spec_text = "## REQ-001: Payment Gateway Integration\n- REQ-001.C1: Process credit card transactions"
    pdf_bytes = _create_test_pdf_bytes(spec_text)

    # Test extract_text_from_pdf
    extracted = extract_text_from_pdf(pdf_bytes)
    assert "REQ-001" in extracted
    assert "Payment Gateway" in extracted

    # Test parse_requirements with PDF bytes
    reqs = parse_requirements(pdf_bytes)
    assert len(reqs) == 1
    assert reqs[0].id == "REQ-001"
    assert "Payment Gateway" in reqs[0].title
    assert len(reqs[0].conditions) >= 1
    assert reqs[0].conditions[0].id == "REQ-001.C1"


def test_pdf_invalid_header_rejected() -> None:
    with pytest.raises(RequirementsParseError, match="valid PDF magic header"):
        extract_text_from_pdf(b"Not a PDF file at all")


def test_pdf_corrupt_rejected() -> None:
    with pytest.raises(RequirementsParseError):
        extract_text_from_pdf(b"%PDF-1.4\nCorrupt trailer and broken stream")


def test_ast_route_and_import_discovery(tmp_path: Path) -> None:
    app_py = tmp_path / "app.py"
    app_py.write_text(
        "from fastapi import FastAPI, APIRouter\n"
        "import logging as log\n"
        "\n"
        "app = FastAPI()\n"
        "router = APIRouter()\n"
        "\n"
        "@app.get('/health')\n"
        "def health_check():\n"
        "    return {'status': 'ok'}\n"
        "\n"
        "@router.post('/orders/{order_id}/checkout')\n"
        "def checkout(order_id: int):\n"
        "    return {'order_id': order_id, 'status': 'checked_out'}\n"
    )

    test_py = tmp_path / "tests" / "test_api.py"
    test_py.parent.mkdir(parents=True, exist_ok=True)
    test_py.write_text(
        "import pytest\n"
        "from app import app, checkout\n"
        "\n"
        "def test_checkout():\n"
        "    res = checkout(42)\n"
        "    assert res['status'] == 'checked_out'\n"
    )

    index = inspect_repository(tmp_path)
    symbols = index.get_symbols()
    tests = index.get_tests()

    # Verify routes on health_check
    health_sym = next(s for s in symbols if "health_check" in (s.qualname or ""))
    assert len(health_sym.routes) == 1
    assert health_sym.routes[0]["method"] == "GET"
    assert health_sym.routes[0]["path"] == "/health"
    assert "/health" in health_sym.http_endpoints

    # Verify routes on checkout
    checkout_sym = next(s for s in symbols if "checkout" in (s.qualname or ""))
    assert len(checkout_sym.routes) == 1
    assert checkout_sym.routes[0]["method"] == "POST"
    assert checkout_sym.routes[0]["path"] == "/orders/{order_id}/checkout"

    # Verify imports
    assert "fastapi.FastAPI" in health_sym.imports or "FastAPI" in health_sym.imports
    assert "log" in health_sym.imports or "logging" in health_sym.imports

    # Verify structural link via imported symbol
    test_item = next(t for t in tests if "test_checkout" in (t.qualname or ""))
    assert "checkout" in test_item.imports or "app.checkout" in test_item.imports
    assert test_item.id in index.test_to_symbol_links
    assert any("checkout" in s for s in index.test_to_symbol_links[test_item.id])


def test_zip_extraction_blocks_sensitive_files(tmp_path: Path) -> None:
    # Build archive containing .env file
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr(".env", "SECRET_KEY=supersecret\n")
        zf.writestr("main.py", "print('hello')\n")
    zip_buf.seek(0)

    target_dir = tmp_path / "extracted"
    with pytest.raises(ExtractionError, match="Prohibited sensitive configuration"):
        safe_extract_zip(zip_buf.getvalue(), target_dir)


def test_zip_extraction_allows_yaml_config(tmp_path: Path) -> None:
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("config.yaml", "environment: local\n")
        zf.writestr("settings.yml", "debug: true\n")
        zf.writestr("app.py", "x = 1\n")
    zip_buf.seek(0)

    target_dir = tmp_path / "extracted"
    files = safe_extract_zip(zip_buf.getvalue(), target_dir)
    assert "config.yaml" in files
    assert "settings.yml" in files
    assert "app.py" in files


def test_api_jobs_accepts_pdf_upload() -> None:
    from starlette.testclient import TestClient
    from backend.app.main import app

    client = TestClient(app)
    spec_text = "## REQ-001: Payment API\n- REQ-001.C1: Process payment successfully"
    pdf_bytes = _create_test_pdf_bytes(spec_text)

    # Valid zip bytes with a minimal py file
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("app.py", "def process(): pass\n")
    zip_buf.seek(0)

    files = {
        "requirements": ("spec.pdf", pdf_bytes, "application/pdf"),
        "repo_zip": ("repo.zip", zip_buf.getvalue(), "application/zip"),
    }

    resp = client.post("/api/jobs", files=files)
    assert resp.status_code == 201
    data = resp.json()
    assert "job_id" in data
    assert data["stage"] in ("uploaded", "indexing", "running_tests", "completed", "failed")

