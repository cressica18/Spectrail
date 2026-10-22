/**
 * frontend/src/utils/format.ts
 * =============================
 * Pure formatting utilities — no API calls, no side effects.
 */

import type { ReasonCode, RequirementStatus, JobStage, ConditionStatus } from '../types/api'

// ---------------------------------------------------------------------------
// File size formatting
// ---------------------------------------------------------------------------

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

// ---------------------------------------------------------------------------
// Reason code human labels
// ---------------------------------------------------------------------------

const REASON_LABELS: Record<ReasonCode, string> = {
  UNV_NO_COVERING_TEST: 'No covering test found',
  UNV_CONFLICTING_EVIDENCE: 'Conflicting evidence',
  UNV_FAILURE_AT_OTHER_ASSERTION: 'Failure at a different assertion',
  UNV_NON_ASSERTION_FAILURE: 'Non-assertion failure (setup/import error)',
  UNV_TEST_SKIPPED: 'Test was skipped',
  UNV_TEST_ERROR: 'Test collection or runtime error',
  UNV_TEST_TIMEOUT: 'Test execution timed out',
  UNV_EXECUTION_UNAVAILABLE: 'Test execution unavailable',
  UNV_EXECUTION_DISABLED: 'Test execution disabled in this mode',
  UNV_NOT_TESTABLE: 'Requirement marked non-testable or ambiguous',
  UNV_PARTIAL_COVERAGE: 'Only partial coverage found',
  UNV_BUDGET_EXHAUSTED: 'Investigation budget exhausted',
  UNV_PIPELINE_ERROR: 'Pipeline error during verification',
}

export function reasonLabel(code: ReasonCode | null | undefined): string {
  if (!code) return ''
  return REASON_LABELS[code] ?? code
}

// ---------------------------------------------------------------------------
// Job stage labels
// ---------------------------------------------------------------------------

const STAGE_LABELS: Record<JobStage, string> = {
  uploaded: 'Uploaded',
  indexing: 'Indexing repository',
  running_tests: 'Running tests',
  linking_evidence: 'Linking evidence',
  computing_status: 'Computing status',
  completed: 'Completed',
  failed: 'Failed',
}

export function stageLabel(stage: JobStage): string {
  return STAGE_LABELS[stage] ?? stage
}

// ---------------------------------------------------------------------------
// Condition status labels
// ---------------------------------------------------------------------------

const CONDITION_STATUS_LABELS: Record<ConditionStatus, string> = {
  PASSED: 'Passed',
  FAILED: 'Failed',
  CONFLICT: 'Conflicting evidence',
  UNRESOLVED: 'Unresolved',
}

export function conditionStatusLabel(status: ConditionStatus): string {
  return CONDITION_STATUS_LABELS[status] ?? status
}

// ---------------------------------------------------------------------------
// Requirement status — Tailwind class helpers
// ---------------------------------------------------------------------------

export function statusColorClasses(status: RequirementStatus): string {
  switch (status) {
    case 'Verified':   return 'bg-emerald-100 text-emerald-800 border-emerald-200'
    case 'Failed':     return 'bg-red-100 text-red-800 border-red-200'
    case 'Unverified': return 'bg-amber-100 text-amber-800 border-amber-200'
  }
}

export function conditionStatusColorClasses(status: ConditionStatus): string {
  switch (status) {
    case 'PASSED':     return 'text-emerald-700'
    case 'FAILED':     return 'text-red-700'
    case 'CONFLICT':   return 'text-orange-700'
    case 'UNRESOLVED': return 'text-amber-700'
  }
}

// ---------------------------------------------------------------------------
// Date formatting
// ---------------------------------------------------------------------------

export function formatDate(iso: string): string {
  try {
    const d = new Date(iso)
    if (Number.isNaN(d.getTime())) return iso
    return d.toLocaleString(undefined, {
      dateStyle: 'medium',
      timeStyle: 'short',
    })
  } catch {
    return iso
  }
}

// ---------------------------------------------------------------------------
// Line range display
// ---------------------------------------------------------------------------

export function lineRangeText(
  start: number | null | undefined,
  end: number | null | undefined,
): string {
  if (start == null) return ''
  if (end == null || end === start) return `L${start}`
  return `L${start}–${end}`
}

// ---------------------------------------------------------------------------
// Evidence kind label
// ---------------------------------------------------------------------------

export function evidenceKindLabel(kind: string): string {
  switch (kind) {
    case 'symbol': return 'Symbol'
    case 'test':   return 'Test'
    case 'doc':    return 'Doc'
    case 'file':   return 'File'
    default:       return kind
  }
}
