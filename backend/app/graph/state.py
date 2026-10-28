"""
backend/app/graph/state.py
==========================
Typed state schema for the SpecTrail LangGraph verification graph.

All graph nodes read from and write partial updates to ``GraphState``.
References to on-disk structures (repo_dir, job_dir, index) are passed
through the state; large payloads stay on disk, only paths are in state.

Invariants:
  - Only the deterministic status engine may write final statuses.
  - The LLM may never set ``validated_links`` directly; it proposes claims
    that are validated by ``validate_evidence`` before being promoted.
  - ``errors`` is append-only: later nodes add to it, never clear it.
  - ``partial_report`` is written to disk after every node completes.
"""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any, Annotated, Optional

from typing_extensions import TypedDict

from backend.app.inspector.ast_inspector import RepositoryIndex
from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.sandbox.modes import ExecutionMode
from backend.app.schemas import (
    CandidateSet,
    JobSource,
    RejectedClaim,
    Report,
    Requirement,
    RequirementVerification,
    TestResults,
    ValidatedLink,
)


# ---------------------------------------------------------------------------
# Helper: list merge reducer for LangGraph parallel fan-in
# ---------------------------------------------------------------------------

def _merge_errors(left: list[dict], right: list[dict]) -> list[dict]:
    """Merge error lists from parallel branches (LangGraph reducer)."""
    return left + right


def _merge_trace(left: list[dict], right: list[dict]) -> list[dict]:
    """Merge trace event lists from parallel branches (LangGraph reducer)."""
    return left + right


# ---------------------------------------------------------------------------
# Graph State
# ---------------------------------------------------------------------------

class GraphState(TypedDict, total=False):
    """
    Typed state dictionary for the SpecTrail verification StateGraph.

    Fields are optional (``total=False``) so nodes can return partial updates.
    Reducers handle merge semantics for parallel branches.
    """

    # --- Job identity and configuration ---
    job_id: str
    job_dir: Path                       # Base directory for all on-disk job artefacts
    job_source: JobSource               # Server-determined source (bundled example vs upload)
    exec_mode: ExecutionMode
    limits: JobLimits
    max_investigations: int             # 0 = baseline (no investigation loop)

    # --- Ingestion outputs ---
    requirements_text: str              # Raw requirements text (before parsing)
    requirements: list[Requirement]     # Parsed and LLM-extracted requirements
    has_pre_extracted_requirements: Optional[bool]  # True if caller supplied pre-extracted requirements
    trusted_hashes: Optional[set[str]]  # Allowed tree hashes for trusted_only execution
    zip_bytes: Optional[bytes]          # If uploaded; set to None after extraction
    repo_dir: Optional[Path]            # Extracted / pre-existing repo directory

    # --- Index (built by index_repo) ---
    index: Optional[RepositoryIndex]

    # --- Parallel branch outputs (extract_requirements + run_tests) ---
    # Using Annotated reducers for parallel fan-in
    test_results: Optional[TestResults]

    # --- Retrieval outputs ---
    candidate_sets: dict[str, CandidateSet]  # condition_id -> CandidateSet

    # --- Proposed LLM claims (from link_evidence node) ---
    proposed_claims: list[dict[str, Any]]
    # Injected pre-computed claims (adversarial evaluation / pre-computed).
    # Immutable and preserved across investigation iterations; never wiped by
    # the investigate node. link_evidence keys off this field for the injection
    # path so injected adversarial claims are re-validated (not re-derived by
    # the deterministic linker) on every loop iteration.
    injected_proposed_claims: Optional[list[dict[str, Any]]] = None

    # --- Validated linking outputs ---
    validated_links: list[ValidatedLink]
    rejected_claims: list[RejectedClaim]

    # --- Status computation outputs ---
    requirement_verifications: list[RequirementVerification]

    # --- Final artefacts ---
    report: Optional[Report]
    partial_report_path: Optional[Path]

    # --- Pipeline-wide bookkeeping ---
    failed_stage: Optional[str]         # Name of the first stage that raised an error
    errors: Annotated[list[dict], _merge_errors]  # All stage errors (append-only)
    trace_events: Annotated[list[dict], _merge_trace]  # Structured trace events
    completed_stages: list[str]         # Ordered list of successfully completed nodes

    # --- Investigation loop state (Phase 9) ---
    # max_investigations=0 means baseline (no loop); >0 enables bounded investigation.
    investigation_iteration: int            # Current investigation iteration (0-based)
    investigation_termination_reason: Optional[str]  # Why the loop stopped (None = continue)
    seen_request_hashes: list[str]          # Deduplicated request hashes
    seen_evidence_ids: list[str]            # Evidence IDs already seen / proposed
    investigation_requests: list[dict]      # All requests made (for trace/report)
    investigation_fulfilled: list[dict]     # Fulfilment results (for trace/report)
