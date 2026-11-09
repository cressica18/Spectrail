"""
backend/app/schemas.py
======================
Pydantic v2 schemas for the entire SpecTrail verification pipeline.
Includes models for requirements, AST evidence items, test execution results,
deterministic statuses, reports, and API responses.
"""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field

from backend.app.limits import JobLimits, DEFAULT_LIMITS


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class JobSource(str, Enum):
    BUNDLED_EXAMPLE = "bundled_example"
    USER_UPLOAD = "user_upload"


class ExecutionSummary(BaseModel):
    mode: str = "trusted_only"
    source: str = "bundled_example"
    uploaded_code_executed: bool = False
    reason: str | None = None


class AIUsageSummary(BaseModel):
    llm_configured: bool = False
    provider: str = "Google Gemini + Groq"
    model_id: str | None = None
    live_calls: int = 0
    cache_hits: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    extraction_source: str = "parser_fallback"  # "llm_live" | "llm_cache" | "parser_fallback"
    fallback_used: bool = False
    fallback_reasons: list[str] = Field(default_factory=list)
    investigation_enabled: bool = False
    investigation_iterations: int = 0


class EvidenceKind(str, Enum):
    SYMBOL = "symbol"
    TEST = "test"
    DOC = "doc"
    FILE = "file"


class TestOutcome(str, Enum):
    __test__ = False
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"
    TIMEOUT = "timeout"


class ConditionStatus(str, Enum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    CONFLICT = "CONFLICT"
    UNRESOLVED = "UNRESOLVED"


class RequirementStatus(str, Enum):
    VERIFIED = "Verified"
    FAILED = "Failed"
    UNVERIFIED = "Unverified"


class ReasonCode(str, Enum):
    UNV_NO_COVERING_TEST = "UNV_NO_COVERING_TEST"
    UNV_CONFLICTING_EVIDENCE = "UNV_CONFLICTING_EVIDENCE"
    UNV_FAILURE_AT_OTHER_ASSERTION = "UNV_FAILURE_AT_OTHER_ASSERTION"
    UNV_NON_ASSERTION_FAILURE = "UNV_NON_ASSERTION_FAILURE"
    UNV_TEST_SKIPPED = "UNV_TEST_SKIPPED"
    UNV_TEST_ERROR = "UNV_TEST_ERROR"
    UNV_TEST_TIMEOUT = "UNV_TEST_TIMEOUT"
    UNV_EXECUTION_UNAVAILABLE = "UNV_EXECUTION_UNAVAILABLE"
    UNV_EXECUTION_DISABLED = "UNV_EXECUTION_DISABLED"
    UNV_NOT_TESTABLE = "UNV_NOT_TESTABLE"
    UNV_PARTIAL_COVERAGE = "UNV_PARTIAL_COVERAGE"
    UNV_BUDGET_EXHAUSTED = "UNV_BUDGET_EXHAUSTED"
    UNV_PIPELINE_ERROR = "UNV_PIPELINE_ERROR"


class JobStage(str, Enum):
    UPLOADED = "uploaded"
    INDEXING = "indexing"
    RUNNING_TESTS = "running_tests"
    LINKING_EVIDENCE = "linking_evidence"
    COMPUTING_STATUS = "computing_status"
    COMPLETED = "completed"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Requirements and Acceptance Conditions
# ---------------------------------------------------------------------------

class Condition(BaseModel):
    id: str = Field(..., description="Deterministic ID, e.g. REQ-001.C1")
    description: str = Field(..., description="Condition description text")
    source_phrase: str | None = Field(default=None, description="Verbatim phrase from requirement")
    page_number: int | None = Field(default=None, description="PDF page number where the condition was found")
    non_verifiable: bool = Field(default=False, description="Whether the condition is ambiguous/non-testable")
    ambiguity_note: str | None = Field(default=None, description="Explanation when non_verifiable is true")


class Requirement(BaseModel):
    id: str = Field(..., description="Requirement ID, e.g. REQ-001")
    title: str = Field(..., description="Short title")
    text: str = Field(..., description="Full requirement text")
    conditions: list[Condition] = Field(default_factory=list)
    ambiguity_blocked: bool = Field(default=False, description="Whether marked ambiguous/non-testable")
    ambiguity_note: str | None = None


# ---------------------------------------------------------------------------
# AST Evidence Records
# ---------------------------------------------------------------------------

class AssertionStatement(BaseModel):
    line: int = Field(..., description="1-based starting line of assertion")
    end_line: int = Field(..., description="1-based ending line of assertion")
    source: str = Field(..., description="Source code text of assertion or pytest.raises block")
    quote: str = Field(..., description="Normalized whitespace assertion quote for validation")


class EvidenceItem(BaseModel):
    id: str = Field(..., description="Stable evidence ID (e.g. S:app.py::create_order, T:tests/test_orders.py::test_orders)")
    kind: EvidenceKind
    path: str = Field(..., description="Relative path in repo")
    qualname: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    content: str = Field(..., description="Bounded code snippet (<=40 lines for symbols, <=60 for tests)")
    assertions: list[AssertionStatement] = Field(default_factory=list)
    docstring: str | None = None
    decorators: list[str] = Field(default_factory=list)
    called_names: list[str] = Field(default_factory=list)
    string_literals: list[str] = Field(default_factory=list)
    http_endpoints: list[str] = Field(default_factory=list)
    http_status_codes: list[int] = Field(default_factory=list)
    imports: list[str] = Field(default_factory=list, description="Imported modules and symbol names in file/scope")
    routes: list[dict[str, Any]] = Field(default_factory=list, description="Structured HTTP routes discovered via framework decorators")
    # --- Phase 6: Interprocedural code intelligence ---
    # Call graph edges originating from this symbol: list of (callee_qualname, callee_file, resolved_symbol_id)
    call_graph_edges: list[dict[str, Any]] = Field(default_factory=list, description="Outgoing call edges from this symbol to other symbols (caller -> callee)")
    call_graph_incoming: list[str] = Field(default_factory=list, description="Symbol IDs that call this symbol (reverse call graph edges)")
    # Control-flow graph: basic blocks and edges within this symbol
    cfg_nodes: list[dict[str, Any]] = Field(default_factory=list, description="CFG basic block nodes for this symbol")
    cfg_edges: list[dict[str, Any]] = Field(default_factory=list, description="CFG edges between basic blocks (branch/conditional/loop/return/exception)")
    # Data-flow: variable assignments and parameter-to-return propagation
    data_flow: dict[str, Any] = Field(default_factory=dict, description="Data-flow summary: parameters, assignments, returns, variable definitions")
    # Test understanding: whether this symbol is a custom assertion/helper used
    # indirectly by tests, and which helper calls a test makes (indirect assertions).
    is_assertion_helper: bool = Field(default=False, description="True when this symbol looks like a custom assertion helper (assert_/check_/verify_ prefixed or body contains asserts)")
    indirect_assertions: list[dict[str, Any]] = Field(default_factory=list, description="For tests: calls to resolved assertion-helper symbols ({helper_symbol_id, helper_name, line})")



# ---------------------------------------------------------------------------
# Evidence Linking and Claims
# ---------------------------------------------------------------------------

class CandidateSet(BaseModel):
    condition_id: str
    test_ids: list[str] = Field(default_factory=list)
    symbol_ids: list[str] = Field(default_factory=list)
    doc_ids: list[str] = Field(default_factory=list)
    scores: dict[str, float] = Field(default_factory=dict)
    all_candidate_ids: list[str] = Field(default_factory=list)


class ValidatedLink(BaseModel):
    condition_id: str
    evidence_id: str
    relation: str = Field(default="asserts", description="'asserts' for covering test, 'context' for symbol/doc")
    assertion_quote: str | None = None
    line_range: tuple[int, int] | None = None


class RejectedClaim(BaseModel):
    condition_id: str
    evidence_id: str
    reason_code: str = Field(..., description="UNKNOWN_ID, KIND_MISMATCH, QUOTE_NOT_IN_ASSERTION, etc.")
    detail: str


# ---------------------------------------------------------------------------
# Test Execution
# ---------------------------------------------------------------------------

class TestResultItem(BaseModel):
    __test__ = False
    nodeid: str = Field(..., description="Pytest node ID, e.g. tests/test_orders.py::test_create_order_success")
    outcome: TestOutcome
    phase: str = Field(default="call", description="setup, call, teardown, collect")
    exc_type: str | None = None
    is_assertion_failure: bool = False
    failing_file: str | None = None
    failing_line: int | None = None
    message_tail: str | None = None
    duration: float = 0.0


class TestResults(BaseModel):
    __test__ = False
    executed: bool = Field(default=False, description="Whether tests actually ran in sandbox")
    exec_mode: str = Field(default="disabled")
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    items: list[TestResultItem] = Field(default_factory=list)
    collection_errors: list[str] = Field(default_factory=list)
    raw_error: str | None = None
    exit_code: int | None = Field(default=None, description="Exit code from test process or container")
    stdout: str | None = Field(default=None, description="Captured stdout from test runner")
    stderr: str | None = Field(default=None, description="Captured stderr from test runner")
    duration: float | None = Field(default=None, description="Execution duration in seconds")
    error_code: str | None = Field(default=None, description="Structured error category if execution failed")


# ---------------------------------------------------------------------------
# Status Computation
# ---------------------------------------------------------------------------

class ConditionVerification(BaseModel):
    condition_id: str
    status: ConditionStatus
    reason_code: ReasonCode | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    candidate_evidence_ids: list[str] = Field(default_factory=list, description="Top candidate IDs retrieved for this condition")
    explanation: str = ""


class RequirementVerification(BaseModel):
    req_id: str
    title: str
    status: RequirementStatus
    conditions: list[ConditionVerification] = Field(default_factory=list)
    reason_code: ReasonCode | None = None
    explanation: str = ""
    suspected_issue: str | None = None


# ---------------------------------------------------------------------------
# Report and API Responses
# ---------------------------------------------------------------------------

class ReportSummary(BaseModel):
    total_requirements: int = 0
    verified_count: int = 0
    failed_count: int = 0
    unverified_count: int = 0
    total_tests: int = 0
    tests_passed: int = 0
    tests_failed: int = 0


class Report(BaseModel):
    job_id: str
    created_at: str
    exec_mode: str
    summary: ReportSummary
    requirements: list[RequirementVerification]
    test_results: TestResults
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    candidate_sets: dict[str, list[str]] = Field(default_factory=dict, description="Retrieved candidate IDs per condition")
    validated_links: list[ValidatedLink] = Field(default_factory=list, description="Validated requirement-to-code links")
    rejected_claims: list[RejectedClaim] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    # Phase 9 investigation loop (recorded in trace and report)
    investigation_termination_reason: str | None = Field(default=None, description="Why the investigation loop stopped (None = baseline / no loop)")
    investigation_iterations: int = Field(default=0, description="Number of investigation iterations performed")
    investigation_requests_accepted: int = Field(default=0, description="Investigation requests accepted and fulfilled")
    investigation_requests_duplicate: int = Field(default=0, description="Investigation requests rejected as duplicates")
    investigation_requests_invalid: int = Field(default=0, description="Investigation requests rejected as invalid")
    execution: ExecutionSummary = Field(default_factory=ExecutionSummary, description="Execution policy and runtime execution metadata")
    ai_usage: AIUsageSummary = Field(default_factory=AIUsageSummary, description="Honest AI usage and token metrics")
    # AST structural relationships preserved for traceability graph.
    # symbol_to_test_links: symbol_id -> list of test_ids referencing it.
    # test_to_symbol_links: test_id -> list of symbol_ids it calls/references.
    symbol_to_test_links: dict[str, list[str]] = Field(default_factory=dict, description="Structural links from symbol IDs to referencing test IDs")
    test_to_symbol_links: dict[str, list[str]] = Field(default_factory=dict, description="Structural links from test IDs to referenced symbol IDs")
    # Phase 7: Mutation testing results (separate from verdict engine — never
    # modifies Verified/Failed/Unverified statuses).
    mutation_testing: dict[str, Any] | None = Field(default=None, description="Mutation testing results: per-file MutationResult dicts and aggregate MutationRunSummary")


# ---------------------------------------------------------------------------
# Requirement Traceability Graph (Phase 2)
# ---------------------------------------------------------------------------

class NodeType(str, Enum):
    REQUIREMENT = "requirement"
    CONDITION = "condition"
    EVIDENCE = "evidence"
    TEST = "test"
    ASSERTION = "assertion"
    TEST_RESULT = "test_result"
    VERDICT = "verdict"


class RelationshipType(str, Enum):
    CONTAINS = "contains"
    ASSERTS = "asserts"
    CONTEXT = "context"
    CANDIDATE = "candidate"
    STRUCTURAL = "structural"
    CONTAINS_ASSERTION = "contains_assertion"
    EXECUTION_RESULT = "execution_result"
    CONTRIBUTES_TO_VERDICT = "contributes_to_verdict"
    REJECTED = "rejected"


class ProvenanceType(str, Enum):
    VALIDATED_LINK = "validated_link"
    CANDIDATE_SET = "candidate_set"
    REJECTED_CLAIM = "rejected_claim"
    STRUCTURAL_LINK = "structural_link"
    TEST_EXECUTION = "test_execution"
    ASSERTION_EXTRACTION = "assertion_extraction"
    DETERMINISTIC_VERDICT = "deterministic_verdict"
    BEST_EFFORT = "best_effort"


class TraceNode(BaseModel):
    id: str = Field(..., description="Stable, deterministic node ID")
    type: NodeType = Field(..., description="Node type")
    label: str = Field(..., description="Human-readable label")
    status: str | None = Field(default=None, description="Verdict or outcome status, where applicable")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Provenance and source information")


class TraceEdge(BaseModel):
    id: str = Field(..., description="Stable edge ID")
    source: str = Field(..., description="Source node ID")
    target: str = Field(..., description="Target node ID")
    relationship: RelationshipType = Field(..., description="Relationship type")
    provenance: ProvenanceType = Field(..., description="Data provenance")
    status: str | None = Field(default=None, description="Edge status: validated, unvalidated, rejected, best_effort, etc.")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Additional edge details")


class TraceabilityGraph(BaseModel):
    job_id: str = Field(..., description="Job ID this graph was built from")
    nodes: list[TraceNode] = Field(default_factory=list)
    edges: list[TraceEdge] = Field(default_factory=list)
    node_count: int = Field(default=0)
    edge_count: int = Field(default=0)
    generated_at: str = Field(..., description="ISO timestamp when the graph was generated")


class JobStatusResponse(BaseModel):
    job_id: str
    stage: JobStage
    progress: float = Field(default=0.0, ge=0.0, le=1.0)
    error: str | None = None
    has_report: bool = False


class CreateJobResponse(BaseModel):
    job_id: str
    stage: JobStage
    message: str


class JobHistoryItem(BaseModel):
    job_id: str
    created_at: str
    job_source: str = "user_upload"
    exec_mode: str = "docker"
    summary: ReportSummary | None = None
    duration: float | None = None
    status: str = "completed"


class ConfigResponse(BaseModel):
    exec_mode: str
    limits: JobLimits
    model_id: str | None = None
    base_url: str | None = None
    version: str = "0.2.0"
    llm_configured: bool = False
    analysis_only: bool = False
    example_executes_tests: bool = True
    deployment_profile: str = "development"
    upload_code_required: bool = False  # True when SPECTRAIL_UPLOAD_CODE is configured
