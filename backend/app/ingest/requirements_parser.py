"""
backend/app/ingest/requirements_parser.py
=========================================
Deterministic parser for requirements specifications.
Extracts structured requirements and acceptance conditions from markdown/text.
"""

from __future__ import annotations

import re
from backend.app.limits import DEFAULT_LIMITS
from backend.app.schemas import Requirement, Condition


class RequirementsParseError(Exception):
    """Raised when requirements text is empty, malformed, or unparseable."""
    pass


AMBIGUOUS_PATTERNS = [
    re.compile(r"\brespond quickly\b", re.I),
    re.compile(r"\bhandle .* gracefully\b", re.I),
    re.compile(r"\buser[- ]friendly\b", re.I),
    re.compile(r"\bseamless(?:ly)?\b", re.I),
    re.compile(r"\brobust(?:ly)?\b", re.I),
    re.compile(r"\bhigh(?:ly)? performant\b", re.I),
]


def parse_requirements(
    text: str,
    max_size_bytes: int = DEFAULT_LIMITS.max_requirements_size_bytes,
) -> list[Requirement]:
    """Parse requirements document into structured Requirement and Condition models.

    Supports Markdown headers (## REQ-001: Title) as well as enumerated sections.
    Generates deterministic IDs: REQ-001, REQ-002; conditions REQ-001.C1, REQ-001.C2.
    """
    if len(text.encode("utf-8")) > max_size_bytes:
        raise RequirementsParseError(
            f"Requirements document exceeds maximum size: {len(text.encode('utf-8'))} > {max_size_bytes} bytes"
        )

    cleaned = text.strip()
    if not cleaned:
        raise RequirementsParseError("Requirements file is empty")

    lines = cleaned.splitlines()

    # Pattern for requirement headers, e.g.:
    # ## REQ-001: Title
    # ### REQ-002 - Title
    # # 1. Title
    header_regex = re.compile(
        r"^(?:#{1,4}\s+)?(?:(REQ-\d+)\s*[:\-–]\s*(.*)|(\d+)\.\s+(.*))$",
        re.IGNORECASE,
    )

    sections: list[tuple[str, str, list[str]]] = []
    current_id: str | None = None
    current_title: str | None = None
    current_lines: list[str] = []

    def commit_section():
        nonlocal current_id, current_title, current_lines
        if current_id and (current_title or current_lines):
            sections.append((current_id, current_title or current_id, list(current_lines)))
        current_lines = []

    auto_idx = 1
    for line in lines:
        stripped = line.strip()
        match = header_regex.match(stripped)
        if match:
            commit_section()
            req_tag, req_title, num_tag, num_title = match.groups()
            if req_tag:
                current_id = req_tag.upper()
                current_title = (req_title or "").strip()
            else:
                current_id = f"REQ-{int(num_tag):03d}"
                current_title = (num_title or "").strip()
            continue

        if current_id is None:
            # Preamble or non-header start: check if this is the start of first requirement
            if stripped.startswith("- ") or stripped.startswith("* "):
                current_id = f"REQ-{auto_idx:03d}"
                current_title = "Requirement"
                auto_idx += 1
                current_lines.append(line)
        else:
            current_lines.append(line)

    commit_section()

    if not sections:
        # Fallback: Treat the whole document as a single requirement
        sections.append(("REQ-001", "Specification", lines))

    requirements: list[Requirement] = []
    for req_id, title, raw_lines in sections:
        req_text = "\n".join(raw_lines).strip()
        conditions: list[Condition] = []

        # Find condition bullet points
        bullet_regex = re.compile(r"^\s*[-*+]\s+(?:[*_]*(?:REQ-\d+\.)?C(\d+)[*_]*\s*[:\-–]\s*)?(.*)$", re.IGNORECASE)
        c_idx = 1
        for b_line in raw_lines:
            b_match = bullet_regex.match(b_line)
            if b_match:
                explicit_num, desc = b_match.groups()
                desc = desc.strip()
                if not desc:
                    continue
                cond_num = int(explicit_num) if explicit_num else c_idx
                cond_id = f"{req_id}.C{cond_num}"
                conditions.append(Condition(
                    id=cond_id,
                    description=desc,
                    source_phrase=desc[:120],
                ))
                c_idx += 1

        # If no bullet points found, create one condition covering the full text
        if not conditions and req_text:
            conditions.append(Condition(
                id=f"{req_id}.C1",
                description=req_text,
                source_phrase=req_text[:120],
            ))

        # Check for ambiguity
        full_req_content = f"{title} {req_text}"
        is_ambiguous = any(pattern.search(full_req_content) for pattern in AMBIGUOUS_PATTERNS)
        ambiguity_note = "Contains subjective, non-measurable quality criteria" if is_ambiguous else None

        requirements.append(Requirement(
            id=req_id,
            title=title or req_id,
            text=req_text,
            conditions=conditions,
            ambiguity_blocked=is_ambiguous,
            ambiguity_note=ambiguity_note,
        ))

    return requirements
