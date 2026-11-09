/**
 * frontend/src/types/api.ts
 * =========================
 * TypeScript types mirroring backend/app/schemas.py (Pydantic v2 models).
 * Keep in sync with backend schema changes. Do NOT add business logic here.
 */

// ---------------------------------------------------------------------------
// Enums
// ---------------------------------------------------------------------------

export type EvidenceKind = 'symbol' | 'test' | 'doc' | 'file'

export type TestOutcome = 'passed' | 'failed' | 'error' | 'skipped' | 'timeout'

export type ConditionStatus = 'PASSED' | 'FAILED' | 'CONFLICT' | 'UNRESOLVED'

export type RequirementStatus = 'Verified' | 'Failed' | 'Unverified'

export type ReasonCode =
  | 'UNV_NO_COVERING_TEST'
  | 'UNV_CONFLICTING_EVIDENCE'
  | 'UNV_FAILURE_AT_OTHER_ASSERTION'
  | 'UNV_NON_ASSERTION_FAILURE'
  | 'UNV_TEST_SKIPPED'
  | 'UNV_TEST_ERROR'
  | 'UNV_TEST_TIMEOUT'
  | 'UNV_EXECUTION_UNAVAILABLE'
  | 'UNV_EXECUTION_DISABLED'
  | 'UNV_NOT_TESTABLE'
  | 'UNV_PARTIAL_COVERAGE'
  | 'UNV_BUDGET_EXHAUSTED'
  | 'UNV_PIPELINE_ERROR'

export type JobStage =
  | 'uploaded'
  | 'indexing'
  | 'running_tests'
  | 'linking_evidence'
  | 'computing_status'
  | 'completed'
  | 'failed'

export const TERMINAL_STAGES: ReadonlySet<JobStage> = new Set(['completed', 'failed'])

// ---------------------------------------------------------------------------
// Requirements and Acceptance Conditions
// ---------------------------------------------------------------------------

export interface Condition {
  id: string           // e.g. REQ-001.C1
  description: string
  source_phrase: string | null
  page_number: number | null
  non_verifiable: boolean
  ambiguity_note: string | null
}

export interface Requirement {
  id: string           // e.g. REQ-001
  title: string
  text: string
  conditions: Condition[]
  ambiguity_blocked: boolean
  ambiguity_note: string | null
}

// ---------------------------------------------------------------------------
// AST Evidence Records
// ---------------------------------------------------------------------------

export interface AssertionStatement {
  line: number
  end_line: number
  source: string
  quote: string
}

export interface EvidenceItem {
  id: string
  kind: EvidenceKind
  path: string
  qualname: string | null
  start_line: number | null
  end_line: number | null
  content: string
  assertions: AssertionStatement[]
  docstring: string | null
  decorators: string[]
  called_names: string[]
  string_literals: string[]
  http_endpoints: string[]
  http_status_codes: number[]
}

// ---------------------------------------------------------------------------
// Evidence Linking and Claims
// ---------------------------------------------------------------------------

export interface ValidatedLink {
  condition_id: string
  evidence_id: string
  relation: string      // 'asserts' | 'context'
  assertion_quote: string | null
  line_range: [number, number] | null
}

export interface RejectedClaim {
  condition_id: string
  evidence_id: string
  reason_code: string
  detail: string
}

// ---------------------------------------------------------------------------
// Test Execution
// ---------------------------------------------------------------------------

export interface TestResultItem {
  nodeid: string
  outcome: TestOutcome
  phase: string
  exc_type: string | null
  is_assertion_failure: boolean
  failing_file: string | null
  failing_line: number | null
  message_tail: string | null
  duration: number
}

export interface TestResults {
  executed: boolean
  exec_mode: string
  total: number
  passed: number
  failed: number
  errors: number
  skipped: number
  items: TestResultItem[]
  collection_errors: string[]
  raw_error: string | null
}

// ---------------------------------------------------------------------------
// Status Computation
// ---------------------------------------------------------------------------

export interface ConditionVerification {
  condition_id: string
  status: ConditionStatus
  reason_code: ReasonCode | null
  evidence_ids: string[]
  candidate_evidence_ids: string[]
  explanation: string
}

export interface RequirementVerification {
  req_id: string
  title: string
  status: RequirementStatus
  conditions: ConditionVerification[]
  reason_code: ReasonCode | null
  explanation: string
  suspected_issue: string | null
}

// ---------------------------------------------------------------------------
// Report and API Responses
// ---------------------------------------------------------------------------

export interface ReportSummary {
  total_requirements: number
  verified_count: number
  failed_count: number
  unverified_count: number
  total_tests: number
  tests_passed: number
  tests_failed: number
}

export interface Report {
  job_id: string
  created_at: string
  exec_mode: string
  summary: ReportSummary
  requirements: RequirementVerification[]
  test_results: TestResults
  evidence_items: EvidenceItem[]
  candidate_sets: Record<string, string[]>
  validated_links: ValidatedLink[]
  rejected_claims: RejectedClaim[]
  limitations: string[]
  investigation_termination_reason: string | null
  investigation_iterations: number
  investigation_requests_accepted: number
  investigation_requests_duplicate: number
  investigation_requests_invalid: number
  execution?: ExecutionSummary
  ai_usage?: AIUsageSummary
  // AST structural relationships preserved for traceability graph (actual link data).
  symbol_to_test_links: Record<string, string[]>
  test_to_symbol_links: Record<string, string[]>
  mutation_testing?: MutationRunSummary | null
}

// ---------------------------------------------------------------------------
// Requirement Traceability Graph
// ---------------------------------------------------------------------------

export type TraceNodeType = 'requirement' | 'condition' | 'evidence' | 'test' | 'assertion' | 'test_result' | 'verdict'

export type RelationshipType =
  | 'contains'
  | 'asserts'
  | 'context'
  | 'candidate'
  | 'structural'
  | 'contains_assertion'
  | 'execution_result'
  | 'contributes_to_verdict'
  | 'rejected'

export type ProvenanceType =
  | 'validated_link'
  | 'candidate_set'
  | 'rejected_claim'
  | 'structural_link'
  | 'test_execution'
  | 'assertion_extraction'
  | 'deterministic_verdict'
  | 'best_effort'

export interface TraceNode {
  id: string
  type: TraceNodeType
  label: string
  status: string | null
  metadata: Record<string, unknown>
}

export interface TraceEdge {
  id: string
  source: string
  target: string
  relationship: RelationshipType
  provenance: ProvenanceType
  status: string | null
  metadata: Record<string, unknown>
}

export interface TraceabilityGraph {
  job_id: string
  nodes: TraceNode[]
  edges: TraceEdge[]
  node_count: number
  edge_count: number
  generated_at: string
}

export interface ExecutionSummary {
  mode: string
  source: string
  uploaded_code_executed: boolean
  reason: string | null
}

export interface AIUsageSummary {
  llm_configured: boolean
  provider: string
  model_id: string | null
  live_calls: number
  cache_hits: number
  tokens_in: number
  tokens_out: number
  extraction_source: 'llm_live' | 'llm_cache' | 'parser_fallback' | string
  fallback_used: boolean
  fallback_reasons: string[]
  investigation_enabled: boolean
  investigation_iterations: number
}

export interface JobStatusResponse {
  job_id: string
  stage: JobStage
  progress: number
  error: string | null
  has_report: boolean
}

export interface CreateJobResponse {
  job_id: string
  stage: JobStage
  message: string
}

export interface JobLimits {
  max_upload_size_bytes: number
  max_extracted_size_bytes: number
  max_files: number
  max_file_size_bytes: number
  max_nesting_depth: number
  allowed_extensions: string[]
  max_requirements_size_bytes: number
  max_candidates_tests: number
  max_candidates_symbols: number
  max_candidates_docs: number
  max_total_retrieval_items: number
  max_snippet_lines: number
  max_llm_calls: number
  max_tokens_in: number
  max_tokens_out: number
  test_timeout_seconds: number
  max_job_duration_seconds: number
  docker_memory_limit: string
  docker_cpus: string
  docker_pids_limit: number
  max_results_size_bytes: number
}

export interface ConfigResponse {
  exec_mode: string
  limits: JobLimits
  model_id: string | null
  base_url: string | null
  version: string
  llm_configured: boolean
  analysis_only: boolean
  example_executes_tests: boolean
  deployment_profile: string
  upload_code_required: boolean  // True when server requires X-Upload-Code header
}

// ---------------------------------------------------------------------------
// Phase 7: Mutation Testing
// ---------------------------------------------------------------------------

export type MutationOperator =
  | 'arith_add_to_sub'
  | 'arith_sub_to_add'
  | 'arith_mul_to_div'
  | 'arith_div_to_mul'
  | 'arith_mod_to_mul'
  | 'cmp_eq_to_ne'
  | 'cmp_ne_to_eq'
  | 'cmp_lt_to_le'
  | 'cmp_le_to_lt'
  | 'cmp_gt_to_ge'
  | 'cmp_ge_to_gt'
  | 'bool_and_to_or'
  | 'bool_or_to_and'
  | 'unary_not_add'
  | 'unary_neg_to_pos'
  | 'unary_pos_to_neg'
  | 'const_zero_to_one'
  | 'const_one_to_zero'
  | 'const_true_to_false'
  | 'const_false_to_true'

export type MutantOutcome = 'killed' | 'survived' | 'timeout' | 'error' | 'invalid'

export interface Mutant {
  id: string
  source_file: string
  start_line: number
  end_line: number
  col_offset: number
  end_col_offset: number
  operator: MutationOperator
  original_code: string
  mutated_code: string
  node_type: string
  enclosing_symbol: string | null
  is_test_file: boolean
}

export interface MutantRecord {
  mutant: Mutant
  outcome: MutantOutcome
  killing_tests: string[]
  failing_test_nodeids: string[]
  duration: number | null
  error_code: string | null
  raw_error: string | null
}

export interface MutationResult {
  source_file: string
  mutants: MutantRecord[]
  total_mutants: number
  killed_count: number
  survived_count: number
  timeout_count: number
  error_count: number
  invalid_count: number
  mutation_score: number
  execution_mode: string
  tests_executed: boolean
  total_tests: number
  passed_tests: number
  failed_tests: number
}

export interface MutationRunSummary {
  total_mutants: number
  killed_count: number
  survived_count: number
  timeout_count: number
  error_count: number
  invalid_count: number
  mutation_score: number
  files_analyzed: number
  execution_mode: string
  by_file: Record<string, MutationResult>
}

// ---------------------------------------------------------------------------

export interface TraceEvent {
  ts: string
  type: string
  stage: string
  [key: string]: unknown
}

export interface TraceResponse {
  job_id: string
  events: TraceEvent[]
}

export interface JobHistoryItem {
  job_id: string
  created_at: string
  job_source: string
  exec_mode: string
  summary: ReportSummary | null
  duration: number | null
  status: string
}

// ---------------------------------------------------------------------------
// API error shape
// ---------------------------------------------------------------------------

export interface ApiError {
  status: number
  detail: string
}
