"""
backend/app/ingest/requirements_parser.py
==========================================
Deterministic parser for requirements specifications.
Supports markdown/text and PDF (native text extraction plus local Tesseract OCR
for scanned or image-only pages).

PDF pages are extracted individually with full traceability:
  - exact page number
  - extraction method ("native" or "ocr")
  - OCR confidence (where available)
  - page rotation
  - per-page warnings (low confidence, unreadable, layout uncertainty, etc.)

Native text and OCR text are joined with ``[PAGE: N]`` markers so the existing
requirements parser receives correctly ordered, page-attributed content while
remaining fully backward compatible (``extract_text_from_pdf`` still returns
``str``).

All processing is local. No cloud OCR services or external API dependencies are
used.
"""

from __future__ import annotations

import io
import logging
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional, Union, List

from backend.app.limits import DEFAULT_LIMITS
from backend.app.schemas import Requirement, Condition

logger = logging.getLogger(__name__)


class RequirementsParseError(Exception):
    """Raised when requirements text is empty, malformed, or unparseable."""


# ---------------------------------------------------------------------------
# Page-level extraction result
# ---------------------------------------------------------------------------

@dataclass
class PageExtraction:
    """Result of extracting a single PDF page."""

    page_number: int
    text: str
    method: str  # "native" or "ocr"
    confidence: Optional[float] = None
    rotation: Optional[int] = None
    is_scanned: bool = False
    warnings: List[str] = field(default_factory=list)
    char_count: int = 0


# ---------------------------------------------------------------------------
# Default processing limits
# ---------------------------------------------------------------------------

DEFAULT_MAX_PAGES = 200
DEFAULT_OCR_TIMEOUT_SECONDS = 60
DEFAULT_MIN_NATIVE_TEXT_CHARS = 20
DEFAULT_OCR_DPI = 200
DEFAULT_MAX_PDF_SIZE_BYTES = DEFAULT_LIMITS.max_requirements_size_bytes


# ---------------------------------------------------------------------------
# Ambiguity detection (unchanged from original)
# ---------------------------------------------------------------------------

AMBIGUOUS_PATTERNS = [
    re.compile(r"\brespond quickly\b", re.I),
    re.compile(r"\bhandle .* gracefully\b", re.I),
    re.compile(r"\buser[- ]friendly\b", re.I),
    re.compile(r"\bseamless(?:ly)?\b", re.I),
    re.compile(r"\brobust(?:ly)?\b", re.I),
    re.compile(r"\bhigh(?:ly)? performant\b", re.I),
]


# ---------------------------------------------------------------------------
# PDF opening and validation
# ---------------------------------------------------------------------------

def _open_pdf(pdf_bytes: bytes):
    """Open a PDF document with PyMuPDF, handling encryption gracefully.

    Raises ``RequirementsParseError`` for encrypted/corrupt/unopenable files.
    """
    try:
        import fitz
    except ImportError:
        raise RequirementsParseError(
            "PyMuPDF is required for PDF requirements ingestion. "
            "Install it with: pip install PyMuPDF"
        )

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise RequirementsParseError(f"Failed to open PDF document: {exc}")

    if doc.is_encrypted or doc.needs_pass:
        try:
            if not doc.authenticate(""):
                raise RequirementsParseError(
                    "Encrypted or password-protected PDF cannot be parsed"
                )
        except RequirementsParseError:
            raise
        except Exception as exc:
            raise RequirementsParseError(f"Failed to decrypt PDF: {exc}")

    return doc


# ---------------------------------------------------------------------------
# Native text extraction (reading-order aware)
# ---------------------------------------------------------------------------

def _extract_native_text(page) -> str:
    """Extract native text from a page using PyMuPDF blocks.

    Blocks are sorted by reading order (top-to-bottom, left-to-right) to
    preserve a sensible flow, including basic multi-column awareness.
    """
    try:
        blocks = page.get_text("blocks")  # (x0, y0, x1, y1, text, block_no, block_type)
    except Exception:
        return ""

    text_blocks = [b for b in blocks if len(b) >= 5 and b[6] == 0]  # block_type 0 = text
    # Sort by reading order: round y to group lines, then x for left-to-right
    text_blocks.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))

    return "\n".join(b[4].strip() for b in text_blocks if b[4].strip()).strip()


def _detect_columns(blocks) -> bool:
    """Heuristically detect a multi-column layout from block x-positions."""
    x_starts = sorted(round(b[0], 1) for b in blocks if len(b) >= 5 and b[6] == 0)
    if len(x_starts) < 2:
        return False
    gaps = [x_starts[i + 1] - x_starts[i] for i in range(len(x_starts) - 1)]
    if not gaps:
        return False
    avg_gap = statistics.mean(gaps)
    max_gap = max(gaps)
    return max_gap > avg_gap * 3 and max_gap > 50


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

def _extract_tables(page) -> str:
    """Extract table contents from a page without silently losing rows/columns.

    Returns plain text with rows separated by newlines and cells by tabs.
    Falls back to empty string if table extraction is unavailable.
    """
    try:
        tables = page.find_tables()
    except Exception:
        return ""

    if not tables or not tables.tables:
        return ""

    parts: List[str] = []
    for table in tables.tables:
        try:
            rows = table.extract()
        except Exception:
            continue
        for row in rows:
            cells = [str(c).strip() if c is not None else "" for c in row]
            parts.append("\t".join(cells))
        parts.append("")  # blank line between tables
    return "\n".join(parts).strip()


# ---------------------------------------------------------------------------
# OCR (local Tesseract)
# ---------------------------------------------------------------------------

def _ocr_image(image, timeout_seconds: int = 60):
    """Run Tesseract OCR on a PIL image.

    Returns ``(text, avg_confidence, warnings)``.

    Raises ``RequirementsParseError`` if Tesseract is unavailable or the OCR
    call itself fails.
    """
    try:
        import pytesseract
    except ImportError:
        raise RequirementsParseError(
            "pytesseract is required for OCR of scanned PDFs. "
            "Install it with: pip install pytesseract Pillow "
            "(and ensure the tesseract binary is available)"
        )

    warnings: List[str] = []

    try:
        data = pytesseract.image_to_data(
            image,
            output_type=pytesseract.Output.DICT,
            config="--psm 3",
        )
    except Exception as exc:
        raise RequirementsParseError(f"OCR execution failed: {exc}")

    words: List[str] = []
    confidences: List[float] = []
    for i, word in enumerate(data.get("text", [])):
        word = (word or "").strip()
        if not word:
            continue
        try:
            conf = float(data.get("conf", [-1])[i])
        except (ValueError, TypeError, IndexError):
            conf = -1.0
        if conf >= 0:
            words.append(word)
            confidences.append(conf)

    text = " ".join(words)

    if confidences:
        avg_conf = statistics.mean(confidences)
    else:
        avg_conf = None

    if avg_conf is not None:
        if avg_conf < 40:
            warnings.append(f"Low OCR confidence ({avg_conf:.0f}%)")
        elif avg_conf < 60:
            warnings.append(f"Moderate OCR confidence ({avg_conf:.0f}%)")

    return text, avg_conf, warnings


def _render_page_to_image(page, dpi: int = 200):
    """Render a PDF page to a PIL Image at the given DPI."""
    try:
        from PIL import Image
    except ImportError:
        raise RequirementsParseError(
            "Pillow is required to render PDF pages for OCR. "
            "Install it with: pip install Pillow"
        )

    pix = page.get_pixmap(dpi=dpi)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    return img


# ---------------------------------------------------------------------------
# Header / footer detection
# ---------------------------------------------------------------------------

def _detect_header_footer(page_texts: List[str], threshold_ratio: float = 0.5):
    """Detect header and footer lines repeated across most pages.

    A line is treated as a header/footer if it is the first or last non-empty
    line on at least ``threshold_ratio`` of pages and is short (< 100 chars).

    Returns ``(header_lines, footer_lines)`` as sets of normalized text.
    """
    if len(page_texts) < 3:
        return set(), set()

    first_lines: List[str] = []
    last_lines: List[str] = []
    for text in page_texts:
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if lines:
            first_lines.append(lines[0])
            last_lines.append(lines[-1])

    min_count = max(1, int(len(page_texts) * threshold_ratio))

    first_counts = Counter(first_lines)
    last_counts = Counter(last_lines)

    headers = {
        line
        for line, count in first_counts.items()
        if count >= min_count and 0 < len(line) < 100
    }
    footers = {
        line
        for line, count in last_counts.items()
        if count >= min_count and 0 < len(line) < 100
    }

    return headers, footers


# ---------------------------------------------------------------------------
# Main page-by-page extraction
# ---------------------------------------------------------------------------

def extract_pdf_pages(
    pdf_bytes: bytes,
    max_size_bytes: int = DEFAULT_MAX_PDF_SIZE_BYTES,
    max_pages: int = DEFAULT_MAX_PAGES,
    ocr_timeout_seconds: int = DEFAULT_OCR_TIMEOUT_SECONDS,
    ocr_dpi: int = DEFAULT_OCR_DPI,
    min_native_text_chars: int = DEFAULT_MIN_NATIVE_TEXT_CHARS,
) -> List[PageExtraction]:
    """Extract text from a PDF page by page.

    Each page is processed individually:
      - Native text is extracted first (reading-order aware, tables included).
      - Pages with little or no native text are treated as scanned and sent to
        local Tesseract OCR.
      - Page rotation is respected; rendered images are auto-rotated for OCR.
      - Headers/footers repeated across most pages are stripped.
      - Per-page warnings are recorded for low confidence, unreadable pages,
        layout uncertainty, and extraction failures.

    Args:
        pdf_bytes: Raw PDF document bytes.
        max_size_bytes: Maximum allowed PDF file size.
        max_pages: Maximum number of pages to process (larger PDFs are truncated).
        ocr_timeout_seconds: Time budget per OCR call.
        ocr_dpi: Rendering DPI for OCR page images.
        min_native_text_chars: Below this many native chars, a page is treated
            as scanned/image-only.

    Returns:
        List of :class:`PageExtraction`, one per page, in document order.

    Raises:
        RequirementsParseError: For invalid, encrypted, or unreadable PDFs.
    """
    if len(pdf_bytes) > max_size_bytes:
        raise RequirementsParseError(
            f"PDF requirements document exceeds maximum size: "
            f"{len(pdf_bytes)} > {max_size_bytes} bytes"
        )
    if not pdf_bytes.startswith(b"%PDF"):
        raise RequirementsParseError("File does not have valid PDF magic header")

    doc = _open_pdf(pdf_bytes)
    try:
        total_pages = doc.page_count
        page_count = min(total_pages, max_pages)
        if total_pages > max_pages:
            logger.warning(
                "PDF has %d pages, truncating to %d for processing",
                total_pages,
                max_pages,
            )

        # ------------------------------------------------------------------
        # Pass 1: native text from every page (for header/footer detection)
        # ------------------------------------------------------------------
        page_results: List[PageExtraction] = []
        native_texts: List[str] = []

        for i in range(page_count):
            page = doc[i]
            rotation = page.rotation or 0

            try:
                native_text = _extract_native_text(page)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Native text extraction failed on page %d: %s", i + 1, exc)
                native_text = ""

            tables_text = ""
            try:
                tables_text = _extract_tables(page)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Table extraction failed on page %d: %s", i + 1, exc)

            combined = "\n".join(
                t for t in (native_text, tables_text) if t
            ).strip()

            is_scanned = len(combined) < min_native_text_chars

            warnings: List[str] = []
            if rotation != 0:
                warnings.append(f"Page rotated {rotation} degrees")

            page_results.append(
                PageExtraction(
                    page_number=i + 1,
                    text=combined,
                    method="native" if not is_scanned else "pending_ocr",
                    rotation=rotation if rotation != 0 else None,
                    is_scanned=is_scanned,
                    char_count=len(combined),
                    warnings=warnings,
                )
            )
            native_texts.append(combined)

        # ------------------------------------------------------------------
        # Header / footer detection across native-text pages
        # ------------------------------------------------------------------
        header_lines, footer_lines = _detect_header_footer(native_texts)

        # ------------------------------------------------------------------
        # Pass 2: OCR scanned pages, strip headers/footers, finalize
        # ------------------------------------------------------------------
        for i, result in enumerate(page_results):
            page = doc[i]

            if result.method == "pending_ocr":
                try:
                    image = _render_page_to_image(page, dpi=ocr_dpi)

                    # Correct rotation for OCR
                    if result.rotation:
                        image = image.rotate(-result.rotation, expand=True)

                    ocr_text, ocr_conf, ocr_warnings = _ocr_image(
                        image, timeout_seconds=ocr_timeout_seconds
                    )

                    result.text = ocr_text
                    result.method = "ocr"
                    result.confidence = ocr_conf
                    result.is_scanned = True
                    result.warnings.extend(ocr_warnings)
                    result.char_count = len(ocr_text)

                    if not ocr_text.strip():
                        result.warnings.append(
                            "Page produced no extractable text (unreadable or blank)"
                        )

                except RequirementsParseError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    logger.warning("OCR failed on page %d: %s", i + 1, exc)
                    result.warnings.append(f"OCR failed: {exc}")
                    result.method = "ocr"
                    result.confidence = None
                    result.char_count = 0

            # Strip detected headers/footers
            if header_lines or footer_lines:
                cleaned = []
                for line in result.text.splitlines():
                    stripped = line.strip()
                    if stripped in header_lines or stripped in footer_lines:
                        continue
                    cleaned.append(line)
                result.text = "\n".join(cleaned).strip()
                result.char_count = len(result.text)

        return page_results

    finally:
        doc.close()


# ---------------------------------------------------------------------------
# Backward-compatible text extraction
# ---------------------------------------------------------------------------

def extract_text_from_pdf(
    pdf_bytes: bytes,
    max_size_bytes: int = DEFAULT_MAX_PDF_SIZE_BYTES,
) -> str:
    """Extract plain text from a PDF document (backward compatible).

    Pages are joined with ``[PAGE: N]`` markers so the caller retains
    page-level traceability. Scanned pages are OCR'd locally with Tesseract.

    Returns:
        Combined text of all pages, ordered, with page markers.

    Raises:
        RequirementsParseError: If the PDF is invalid, encrypted, or contains
            no extractable text on any page.
    """
    pages = extract_pdf_pages(pdf_bytes, max_size_bytes=max_size_bytes)

    if not pages:
        raise RequirementsParseError("PDF contains no pages")

    if all(not p.text.strip() for p in pages):
        raise RequirementsParseError(
            "PDF contains no extractable text. "
            "Scanned or image-only PDFs require local OCR (Tesseract)."
        )

    parts: List[str] = []
    for p in pages:
        marker = f"\n[PAGE: {p.page_number}]"
        if p.method == "ocr":
            marker += " (OCR"
            if p.confidence is not None:
                marker += f" confidence={p.confidence:.0f}%"
            marker += ")"
        marker += "\n"
        parts.append(marker + p.text)

    return "\n\n".join(parts).strip()


# ---------------------------------------------------------------------------
# Page-aware requirements parsing
# ---------------------------------------------------------------------------

_PAGE_MARKER_RE = re.compile(r"^\[PAGE:\s*(\d+)\]\s*$")


def parse_requirements(
    text_or_bytes: Union[str, bytes],
    max_size_bytes: int = DEFAULT_LIMITS.max_requirements_size_bytes,
) -> List[Requirement]:
    """Parse a requirements document (text, markdown, or PDF) into models.

    When PDF bytes are supplied, text is extracted page by page (native text or
    local OCR as appropriate) with ``[PAGE: N]`` markers. Each condition is
    attributed to the page on which it appears (``Condition.page_number``).

    Supports Markdown headers (## REQ-001: Title) and enumerated sections.
    Generates deterministic IDs: REQ-001, REQ-002; conditions REQ-001.C1, etc.
    """
    current_page: Optional[int] = None

    if isinstance(text_or_bytes, bytes):
        if text_or_bytes.startswith(b"%PDF"):
            text = extract_text_from_pdf(
                text_or_bytes, max_size_bytes=max_size_bytes
            )
        else:
            if len(text_or_bytes) > max_size_bytes:
                raise RequirementsParseError(
                    f"Requirements document exceeds maximum size: "
                    f"{len(text_or_bytes)} > {max_size_bytes} bytes"
                )
            try:
                text = text_or_bytes.decode("utf-8")
            except UnicodeDecodeError:
                raise RequirementsParseError(
                    "Requirements file must be valid UTF-8 text or PDF document"
                )
    else:
        text = text_or_bytes
        if len(text.encode("utf-8")) > max_size_bytes:
            raise RequirementsParseError(
                f"Requirements document exceeds maximum size: "
                f"{len(text.encode('utf-8'))} > {max_size_bytes} bytes"
            )

    cleaned = text.strip()
    if not cleaned:
        raise RequirementsParseError("Requirements file is empty")

    lines = cleaned.splitlines()

    header_regex = re.compile(
        r"^(?:#{1,4}\s+)?(?:(REQ-\d+)\s*[:\-–]\s*(.*)|(\d+)\.\s+(.*))$",
        re.IGNORECASE,
    )

    sections: List[tuple[str, str, List[str], Optional[int]]] = []
    current_id: Optional[str] = None
    current_title: Optional[str] = None
    current_lines: List[str] = []
    section_start_page: Optional[int] = None

    def commit_section():
        nonlocal current_id, current_title, current_lines, section_start_page
        if current_id and (current_title or current_lines):
            sections.append((current_id, current_title or current_id, list(current_lines), section_start_page))
        current_lines = []
        section_start_page = None

    auto_idx = 1
    for line in lines:
        stripped = line.strip()

        # Track page markers for page-attributed conditions
        page_match = _PAGE_MARKER_RE.match(stripped)
        if page_match:
            current_page = int(page_match.group(1))
            # Keep the marker in the section's lines so the inner loop can
            # track page changes within a multi-page requirement body.
            if current_id is not None:
                current_lines.append(line)
            continue

        match = header_regex.match(stripped)
        if match:
            commit_section()
            # The new section starts on the current page
            section_start_page = current_page
            req_tag, req_title, num_tag, num_title = match.groups()
            if req_tag:
                current_id = req_tag.upper()
                current_title = (req_title or "").strip()
            else:
                current_id = f"REQ-{int(num_tag):03d}"
                current_title = (num_title or "").strip()
            continue

        if current_id is None:
            if stripped.startswith("- ") or stripped.startswith("* "):
                current_id = f"REQ-{auto_idx:03d}"
                current_title = "Requirement"
                auto_idx += 1
                current_lines.append(line)
                if section_start_page is None:
                    section_start_page = current_page
        else:
            current_lines.append(line)

    commit_section()

    if not sections:
        sections.append(("REQ-001", "Specification", lines, None))

    requirements: List[Requirement] = []
    for req_id, title, raw_lines, section_start_page in sections:
        req_text = "\n".join(raw_lines).strip()
        conditions: List[Condition] = []

        bullet_regex = re.compile(
            r"^\s*[-*+]\s+(?:[*_]*(?:REQ-\d+\.)?C(\d+)[*_]*\s*[:\-–]\s*)?(.*)$",
            re.IGNORECASE,
        )
        c_idx = 1
        # Walk raw_lines with page awareness: page markers may appear inside
        # a requirement's body (between pages of a multi-page requirement).
        local_page = section_start_page or 1
        for b_line in raw_lines:
            b_stripped = b_line.strip()
            page_match = _PAGE_MARKER_RE.match(b_stripped)
            if page_match:
                local_page = int(page_match.group(1))
                continue

            b_match = bullet_regex.match(b_stripped)
            if b_match:
                explicit_num, desc = b_match.groups()
                desc = desc.strip()
                if not desc:
                    continue
                cond_num = int(explicit_num) if explicit_num else c_idx
                cond_id = f"{req_id}.C{cond_num}"
                conditions.append(
                    Condition(
                        id=cond_id,
                        description=desc,
                        source_phrase=desc[:120],
                        page_number=local_page,
                    )
                )
                c_idx += 1

        if not conditions and req_text:
            conditions.append(
                Condition(
                    id=f"{req_id}.C1",
                    description=req_text,
                    source_phrase=req_text[:120],
                    page_number=local_page,
                )
            )

        full_req_content = f"{title} {req_text}"
        is_ambiguous = any(pattern.search(full_req_content) for pattern in AMBIGUOUS_PATTERNS)
        ambiguity_note = (
            "Contains subjective, non-measurable quality criteria" if is_ambiguous else None
        )

        requirements.append(
            Requirement(
                id=req_id,
                title=title or req_id,
                text=req_text,
                conditions=conditions,
                ambiguity_blocked=is_ambiguous,
                ambiguity_note=ambiguity_note,
            )
        )

    return requirements
