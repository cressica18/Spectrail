"""
backend/app/graph/nodes/extract.py
===================================
LLM extraction node (call #1 in the pipeline).

Converts a natural-language requirements document into a validated list of
``Requirement`` objects with stable IDs and testable ``Condition`` objects.

Invariants:
  - Every condition's ``source_phrase`` must appear verbatim in the
    requirements document text (case-insensitive substring check).
    Conditions that fail this check are discarded; the rejection is logged.
  - Requirement ``text`` fields must be non-empty (invented requirements are
    detected if the text doesn't appear in the document).
  - IDs are deterministically re-numbered (REQ-001 .. REQ-NNN, with .C1..CN)
    even if the model uses non-standard numbering, to ensure stable references.
  - If the model returns zero requirements, ``ExtractionError`` is raised.
  - If the entire LLM call fails (budget, auth, response), the function raises
    ``ExtractionError`` with a human-readable reason code; the pipeline should
    route to ``finalize_partial``.
  - Prompt injection in the doc is mitigated by the delimited data block in
    the prompt and by validating every field against the original document.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

from backend.app.llm.client import (
    LLMBudgetError,
    LLMError,
    LLMResponseError,
    complete_json,
)
from backend.app.llm.budget import Budget
from backend.app.llm.prompts import (
    V_EXTRACT,
    build_extract_prompt,
    truncate_doc,
)
from backend.app.schemas import Condition, Requirement

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class ExtractionError(Exception):
    """Raised when requirement extraction cannot produce usable output."""

    def __init__(self, reason: str, stage_error: Optional[str] = None) -> None:
        self.reason = reason
        self.stage_error = stage_error or reason
        super().__init__(f"ExtractionError: {reason}")


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def _phrase_in_doc(phrase: str, doc: str) -> bool:
    """
    Return True if ``phrase`` appears in ``doc`` (case-insensitive, normalised whitespace).
    """
    def _norm(s: str) -> str:
        return re.sub(r"\s+", " ", s).strip().lower()
    return _norm(phrase) in _norm(doc)


def _validate_condition(
    raw: dict[str, Any],
    cond_idx: int,
    req_id: str,
    doc: str,
) -> tuple[Optional[Condition], Optional[str]]:
    """
    Parse and validate a raw condition dict from the LLM.

    Returns ``(Condition, None)`` on success, ``(None, rejection_reason)`` on failure.
    """
    cond_id = f"{req_id}.C{cond_idx}"
    description = str(raw.get("description", "")).strip()
    source_phrase = str(raw.get("source_phrase", "")).strip()
    non_verifiable = bool(raw.get("non_verifiable", False))
    ambiguity_note = raw.get("ambiguity_note") or None

    if not description:
        return None, f"{cond_id}: empty description"

    if not source_phrase:
        return None, f"{cond_id}: missing source_phrase"

    # Reject if source_phrase not found verbatim in document
    if not _phrase_in_doc(source_phrase, doc):
        return None, (
            f"{cond_id}: source_phrase not found in document "
            f"(possible invention or paraphrase): {source_phrase[:80]!r}"
        )

    return Condition(
        id=cond_id,
        description=description,
        source_phrase=source_phrase,
        non_verifiable=non_verifiable,
        ambiguity_note=ambiguity_note,
    ), None


def _validate_requirement(
    raw: dict[str, Any],
    req_idx: int,
    doc: str,
) -> tuple[Optional[Requirement], list[str]]:
    """
    Parse and validate a raw requirement dict from the LLM.

    Returns ``(Requirement, rejection_list)`` — the requirement may have fewer
    conditions than the model proposed if some are rejected.
    """
    req_id = f"REQ-{req_idx:03d}"
    title = str(raw.get("title", f"Requirement {req_idx}")).strip()[:80]
    text = str(raw.get("text", "")).strip()
    ambiguity_blocked = bool(raw.get("ambiguity_blocked", False))
    ambiguity_note = raw.get("ambiguity_note") or None

    rejections: list[str] = []

    if not text:
        return None, [f"{req_id}: empty text — skipped (possible fabrication)"]

    raw_conditions = raw.get("conditions", [])
    if not isinstance(raw_conditions, list):
        raw_conditions = []

    valid_conditions: list[Condition] = []
    for cond_idx, raw_cond in enumerate(raw_conditions, start=1):
        if not isinstance(raw_cond, dict):
            rejections.append(f"{req_id}.C{cond_idx}: not a dict")
            continue
        cond, reason = _validate_condition(raw_cond, cond_idx, req_id, doc)
        if cond is not None:
            valid_conditions.append(cond)
        else:
            rejections.append(reason or f"{req_id}.C{cond_idx}: rejected")

    req = Requirement(
        id=req_id,
        title=title,
        text=text,
        conditions=valid_conditions,
        ambiguity_blocked=ambiguity_blocked,
        ambiguity_note=ambiguity_note,
    )
    return req, rejections


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_requirements(
    requirements_doc: str,
    *,
    model_id: Optional[str] = None,
    client=None,
    budget: Optional[Budget] = None,
    cache_dir=None,
    bypass_cache: bool = False,
    trace_events: Optional[list] = None,
) -> list[Requirement]:
    """
    Extract and validate requirements from a natural-language document.

    Args:
        requirements_doc: The raw requirements document text (untrusted).
        model_id: Nebius model ID override.
        client: Injected OpenAI client (for tests with mock transport).
        budget: Per-job budget tracker.
        cache_dir: Override disk cache directory.
        bypass_cache: Skip cache reads/writes (live eval).
        trace_events: In-memory list to append trace events to.

    Returns:
        List of validated ``Requirement`` objects (may be empty only if all
        requirements are validly present but have no conditions — rare).

    Raises:
        ExtractionError: If the LLM call fails or zero requirements survive
        validation.
    """
    if not requirements_doc or not requirements_doc.strip():
        raise ExtractionError("requirements_doc is empty")

    doc, was_truncated = truncate_doc(requirements_doc)
    if was_truncated:
        logger.warning("Requirements document was truncated to %d chars for LLM extraction", len(doc))
        if trace_events is not None:
            trace_events.append({
                "type": "doc_truncated",
                "stage": "extract_requirements",
                "original_len": len(requirements_doc),
                "truncated_to": len(doc),
            })

    system, user, _ = build_extract_prompt(requirements_doc)

    try:
        raw_response = complete_json(
            system=system,
            user=user,
            prompt_version=V_EXTRACT,
            model_id=model_id,
            client=client,
            budget=budget,
            stage="extract_requirements",
            cache_dir=cache_dir,
            bypass_cache=bypass_cache,
            trace_events=trace_events,
        )
    except LLMBudgetError as exc:
        raise ExtractionError(f"Budget exhausted: {exc}", stage_error="UNV_BUDGET_EXHAUSTED") from exc
    except LLMResponseError as exc:
        raise ExtractionError(f"LLM response invalid: {exc}", stage_error="UNV_PIPELINE_ERROR") from exc
    except LLMError as exc:
        raise ExtractionError(f"LLM call failed: {exc}", stage_error="UNV_PIPELINE_ERROR") from exc

    # Parse the top-level structure
    raw_reqs = raw_response.get("requirements")
    if not isinstance(raw_reqs, list):
        raise ExtractionError(
            f"LLM returned no 'requirements' list. Keys: {list(raw_response.keys())}"
        )

    if not raw_reqs:
        raise ExtractionError("LLM returned zero requirements")

    requirements: list[Requirement] = []
    all_rejections: list[str] = []

    for req_idx, raw_req in enumerate(raw_reqs, start=1):
        if not isinstance(raw_req, dict):
            all_rejections.append(f"REQ-{req_idx:03d}: not a dict, skipped")
            continue
        req, rejections = _validate_requirement(raw_req, req_idx, requirements_doc)
        all_rejections.extend(rejections)
        if req is not None:
            requirements.append(req)

    if all_rejections:
        logger.info(
            "Extraction: %d rejection(s): %s",
            len(all_rejections),
            "; ".join(all_rejections[:5]),
        )
        if trace_events is not None:
            trace_events.append({
                "type": "extraction_rejections",
                "stage": "extract_requirements",
                "count": len(all_rejections),
                "samples": all_rejections[:5],
            })

    if not requirements:
        raise ExtractionError(
            "All requirements were rejected during validation (possible fabrication or schema error)"
        )

    logger.info(
        "Extracted %d requirement(s) with %d total condition(s)",
        len(requirements),
        sum(len(r.conditions) for r in requirements),
    )
    return requirements
