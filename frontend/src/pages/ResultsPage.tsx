/**
 * ResultsPage — the main verification results dashboard.
 *
 * Shows:
 * - Summary bar (Verified/Failed/Unverified counts + test results)
 * - Exec mode and investigation loop info
 * - Sortable requirements table with status badges
 * - Per-requirement evidence drawer (click to open)
 * - Trace viewer
 * - JSON download
 *
 * All data comes from the actual backend report — no invented statuses.
 */

import { useCallback, useEffect, useState } from 'react'
import { getJobReport, getJobTrace } from '../api/client'
import { EvidenceDrawer } from '../components/EvidenceDrawer'
import { TraceViewer } from '../components/TraceViewer'
import { ConditionStatusDot } from '../components/ui/ConditionStatusDot'
import { StatusBadge } from '../components/ui/StatusBadge'
import type {
  ApiError,
  Report,
  RequirementStatus,
  RequirementVerification,
  TestResults,
  TraceEvent,
} from '../types/api'
import { formatDate, reasonLabel } from '../utils/format'

interface Props {
  jobId: string
  onReset: () => void
}

type SortKey = 'req_id' | 'status' | 'title'
type SortDir = 'asc' | 'desc'

const STATUS_ORDER: Record<RequirementStatus, number> = {
  Failed: 0,
  Unverified: 1,
  Verified: 2,
}

function SummaryCard({
  label,
  count,
  total,
  colorClass,
}: {
  label: string
  count: number
  total: number
  colorClass: string
}) {
  const pct = total > 0 ? Math.round((count / total) * 100) : 0
  return (
    <div className="card p-4 space-y-2">
      <p className="section-label">{label}</p>
      <div className="flex items-baseline gap-2">
        <span className={`text-3xl font-bold ${colorClass}`}>{count}</span>
        <span className="text-sm text-slate-500">/ {total}</span>
      </div>
      <div className="progress-track">
        <div className={`h-full rounded-full transition-all duration-700 ${colorClass.replace('text-', 'bg-')}`}
          style={{ width: `${pct}%` }} />
      </div>
      <p className="text-xs text-slate-500">{pct}%</p>
    </div>
  )
}

function RequirementRow({
  req,
  onClick,
}: {
  req: RequirementVerification
  onClick: () => void
}) {
  return (
    <tr
      className="border-b border-slate-800/50 hover:bg-slate-800/30 cursor-pointer transition-colors"
      onClick={onClick}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onClick() } }}
      tabIndex={0}
      role="button"
      aria-label={`Open evidence for ${req.req_id}: ${req.title}`}
    >
      <td className="px-4 py-3 text-xs font-mono text-slate-500 whitespace-nowrap">{req.req_id}</td>
      <td className="px-4 py-3 text-sm text-slate-300 max-w-xs truncate">{req.title}</td>
      <td className="px-4 py-3">
        <StatusBadge status={req.status} size="sm" />
      </td>
      <td className="px-4 py-3 hidden md:table-cell">
        <div className="flex flex-wrap gap-1">
          {req.conditions.map((c) => (
            <ConditionStatusDot key={c.condition_id} status={c.status} />
          ))}
        </div>
      </td>
      <td className="px-4 py-3 hidden lg:table-cell text-xs text-slate-500 max-w-xs truncate">
        {reasonLabel(req.reason_code) || req.explanation.slice(0, 60) || '—'}
      </td>
      <td className="px-4 py-3 text-slate-500 text-sm" aria-hidden="true">›</td>
    </tr>
  )
}

interface ErrorState {
  message: string
  isRetryable: boolean
  isAuthError: boolean
  isNotFound: boolean
}

function classifyError(err: ApiError): ErrorState {
  const msg = err.detail ?? ''
  switch (err.status) {
    case 401:
      return { message: msg || 'Authentication required. Please check your upload code.', isRetryable: false, isAuthError: true, isNotFound: false }
    case 403:
      return { message: msg || 'Access denied.', isRetryable: false, isAuthError: true, isNotFound: false }
    case 404:
      return { message: msg || 'Resource not found. The job may have been deleted or never existed.', isRetryable: false, isAuthError: false, isNotFound: true }
    case 409:
      return { message: msg || 'Report not ready. The verification is still in progress.', isRetryable: true, isAuthError: false, isNotFound: false }
    case 429:
      return { message: msg || 'Rate limit exceeded. Please wait before retrying.', isRetryable: true, isAuthError: false, isNotFound: false }
    case 500:
    case 503:
      return { message: msg || 'Server error. Please try again later.', isRetryable: true, isAuthError: false, isNotFound: false }
    case 0:
      return { message: msg || 'Network error. Please check your connection and try again.', isRetryable: true, isAuthError: false, isNotFound: false }
    default:
      return { message: msg || `Request failed with status ${err.status}`, isRetryable: err.status >= 500, isAuthError: false, isNotFound: false }
  }
}

export function ResultsPage({ jobId, onReset }: Props) {
  const [report, setReport] = useState<Report | null>(null)
  const [traceEvents, setTraceEvents] = useState<TraceEvent[]>([])
  const [loadError, setLoadError] = useState<ErrorState | null>(null)
  const [traceError, setTraceError] = useState<string | null>(null)
  const [traceLoading, setTraceLoading] = useState(false)
  const [selectedReq, setSelectedReq] = useState<RequirementVerification | null>(null)
  const [sortKey, setSortKey] = useState<SortKey>('status')
  const [sortDir, setSortDir] = useState<SortDir>('asc')
  const [statusFilter, setStatusFilter] = useState<RequirementStatus | 'all'>('all')
  const [retryCount, setRetryCount] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let mounted = true

    const fetchReport = async () => {
      try {
        const data = await getJobReport(jobId, controller.signal)
        if (mounted) {
          setReport(data)
          setLoadError(null)
        }
      } catch (err) {
        if (!mounted || controller.signal.aborted) return
        const apiErr = err as ApiError
        setLoadError(classifyError(apiErr))
      }
    }

    const fetchTrace = async () => {
      setTraceLoading(true)
      try {
        const data = await getJobTrace(jobId, controller.signal)
        if (mounted) {
          setTraceEvents(data.events)
          setTraceError(null)
        }
      } catch (err) {
        if (!mounted || controller.signal.aborted) return
        const apiErr = err as ApiError
        setTraceError(apiErr.detail ?? 'Failed to load trace')
      } finally {
        if (mounted) setTraceLoading(false)
      }
    }

    fetchReport()
    fetchTrace()

    return () => {
      mounted = false
      controller.abort()
    }
  }, [jobId, retryCount])

  const handleRetry = useCallback(() => {
    setRetryCount((c) => c + 1)
  }, [])

  const handleDownload = () => {
    if (!report) return
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `spectrail-report-${report.job_id.slice(0, 8)}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  const sortedRequirements = useCallback(() => {
    if (!report) return []
    let reqs = [...report.requirements]

    if (statusFilter !== 'all') {
      reqs = reqs.filter((r) => r.status === statusFilter)
    }

    reqs.sort((a, b) => {
      let cmp = 0
      if (sortKey === 'req_id') {
        cmp = a.req_id.localeCompare(b.req_id)
      } else if (sortKey === 'status') {
        cmp = STATUS_ORDER[a.status] - STATUS_ORDER[b.status]
      } else if (sortKey === 'title') {
        cmp = a.title.localeCompare(b.title)
      }
      return sortDir === 'asc' ? cmp : -cmp
    })

    return reqs
  }, [report, sortKey, sortDir, statusFilter])

  if (loadError) {
    const { message, isRetryable, isAuthError, isNotFound } = loadError
    return (
      <main className="min-h-screen bg-slate-950 flex items-center justify-center p-8" role="alert">
        <div className="max-w-md text-center space-y-4">
          <p className="text-red-400 text-lg font-medium">
            {isAuthError ? 'Access denied' : isNotFound ? 'Job not found' : 'Failed to load report'}
          </p>
          <p className="text-slate-500 text-sm">{message}</p>
          <div className="flex gap-3 justify-center">
            {isRetryable && (
              <button
                onClick={handleRetry}
                className="px-4 py-2 bg-brand-600 hover:bg-brand-500 text-white rounded-lg text-sm font-medium
                  focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400"
              >
                Retry
              </button>
            )}
            <button onClick={onReset} className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg text-sm
              focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500">
              New verification
            </button>
          </div>
        </div>
      </main>
    )
  }

  if (!report) {
    return (
      <main className="min-h-screen bg-slate-950 flex items-center justify-center" aria-live="polite" aria-label="Loading verification report">
        <p className="text-slate-500 animate-pulse">Loading report…</p>
      </main>
    )
  }

  const { summary, test_results } = report
  const displayedReqs = sortedRequirements()

  const hasinvestigation =
    report.investigation_iterations > 0 ||
    report.investigation_termination_reason != null

  const sortIndicator = (key: SortKey) =>
    sortKey === key ? (sortDir === 'asc' ? ' ↑' : ' ↓') : ''

  return (
    <main id="main-content" className="min-h-screen bg-slate-950 relative">
      {/* Technical background */}
      <div className="absolute inset-0 pointer-events-none">
        <div className="tech-grid" />
        <div className="gradient-mesh" />
      </div>
      {/* Header */}
      <header className="border-b border-slate-800/60 bg-slate-950/80 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-4 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <svg width="28" height="28" viewBox="0 0 32 32" fill="none" aria-hidden="true">
              <rect width="32" height="32" rx="8" fill="#1a47d6"/>
              <path d="M8 10h10M8 15h14M8 20h8" stroke="white" strokeWidth="2" strokeLinecap="round"/>
              <circle cx="24" cy="20" r="5" fill="none" stroke="#8ab1ff" strokeWidth="2"/>
              <path d="M22 20l1.5 1.5L26 18.5" stroke="#8ab1ff" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
            <span className="font-bold text-lg text-slate-100 tracking-tight">SpecTrail</span>
            <span className="text-slate-500 hidden sm:block">·</span>
            <span className="text-slate-500 text-xs font-mono hidden sm:block">
              {jobId.slice(0, 8)}
            </span>
          </div>
          <div className="flex items-center gap-3">
            <button
              id="download-report-btn"
              onClick={handleDownload}
              className="text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1.5 transition-colors
                px-3 py-1.5 rounded-lg border border-slate-700 hover:border-slate-600"
            >
              <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
                <path d="M6 1v7M3 5l3 3 3-3M2 10h8" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
              Download JSON
            </button>
            <button
              onClick={onReset}
              className="text-xs text-slate-500 hover:text-slate-300 transition-colors"
            >
              ← New
            </button>
          </div>
        </div>
      </header>

      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-8">
        {/* Meta */}
        <div className="flex items-center gap-4 text-xs text-slate-500 flex-wrap">
          <span>Job: <code className="font-mono text-slate-400">{report.job_id.slice(0, 8)}</code></span>
          <span>·</span>
          <span>{formatDate(report.created_at)}</span>
          <span>·</span>
          <span>Exec: <code className="font-mono text-slate-400">{report.exec_mode}</code></span>
          <span>·</span>
          <span>v{/* version from config */}</span>
        </div>

        {/* Summary cards */}
        <div>
          <h2 className="sr-only">Verification summary</h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
            <SummaryCard
              label="Verified"
              count={summary.verified_count}
              total={summary.total_requirements}
              colorClass="text-emerald-400"
            />
            <SummaryCard
              label="Failed"
              count={summary.failed_count}
              total={summary.total_requirements}
              colorClass="text-red-400"
            />
            <SummaryCard
              label="Unverified"
              count={summary.unverified_count}
              total={summary.total_requirements}
              colorClass="text-amber-400"
            />
            <div className="card p-4 space-y-2">
              <p className="section-label">Tests run</p>
              <p className="text-3xl font-bold text-slate-200">{summary.total_tests}</p>
              <p className="text-xs text-slate-500">
                <span className="text-emerald-500">{summary.tests_passed} passed</span>
                {summary.tests_failed > 0 && (
                  <span className="text-red-400 ml-2">{summary.tests_failed} failed</span>
                )}
              </p>
            </div>
            <div className="card p-4 space-y-2">
              <p className="section-label">Requirements</p>
              <p className="text-3xl font-bold text-slate-200">{summary.total_requirements}</p>
              <p className="text-xs text-slate-500">total</p>
            </div>
          </div>
        </div>

        {/* Status explanation banner */}
        <div className="bg-slate-900/50 border border-slate-800 rounded-xl p-4">
          <p className="text-xs text-slate-500 leading-relaxed">
            <span className="text-emerald-400 font-medium">Verified</span> and{' '}
            <span className="text-red-400 font-medium">Failed</span> both require validated evidence
            tied to specific assertion quotes and line ranges.{' '}
            <span className="text-amber-400 font-medium">Unverified</span> means the available evidence
            is insufficient, ambiguous, or not retrievable.
            The backend's deterministic status is the source of truth — no model claim is treated as authoritative.
          </p>
        </div>

        {/* Investigation loop info */}
        {hasinvestigation && (
          <div className="card p-4 space-y-3">
            <p className="section-label">Investigation loop</p>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              {[
                { label: 'Iterations', value: report.investigation_iterations },
                { label: 'Accepted', value: report.investigation_requests_accepted },
                { label: 'Duplicate', value: report.investigation_requests_duplicate },
                { label: 'Invalid', value: report.investigation_requests_invalid },
              ].map(({ label, value }) => (
                <div key={label}>
                  <p className="text-xs text-slate-500">{label}</p>
                  <p className="text-xl font-bold text-slate-300">{value}</p>
                </div>
              ))}
            </div>
            {report.investigation_termination_reason && (
              <div className="bg-slate-800/50 rounded-lg px-3 py-2">
                <p className="text-xs text-slate-400">
                  <span className="text-slate-500 font-medium">Termination: </span>
                  {report.investigation_termination_reason}
                </p>
              </div>
            )}
          </div>
        )}

        {/* Exec mode warning if tests not executed */}
        {!test_results.executed && (
          <div role="note" className="bg-amber-950/30 border border-amber-900/40 rounded-xl p-4">
            <p className="text-sm text-amber-300 font-medium mb-1">Tests not executed</p>
            <p className="text-xs text-amber-200">
              Execution mode: <code className="font-mono">{test_results.exec_mode}</code>.
              Without test execution, assertion outcomes cannot be confirmed.
              All requirements with covering tests will be Unverified.
            </p>
          </div>
        )}

        {/* Requirements table */}
        <div className="card overflow-hidden">
          <div className="px-4 sm:px-6 py-4 border-b border-slate-800 flex items-center justify-between gap-4 flex-wrap">
            <h2 className="text-base font-semibold text-slate-200">Requirements</h2>
            <div className="flex items-center gap-2 flex-wrap">
              {/* Status filter */}
              <div className="flex items-center gap-1">
                {(['all', 'Verified', 'Failed', 'Unverified'] as const).map((f) => (
                  <button
                    key={f}
                    onClick={() => setStatusFilter(f)}
                    className={`text-xs px-2.5 py-1 rounded-full border transition-colors
                      ${statusFilter === f
                        ? 'bg-slate-700 border-slate-600 text-slate-200'
                        : 'border-slate-800 text-slate-500 hover:text-slate-300 hover:border-slate-700'}`}
                    aria-pressed={statusFilter === f}
                  >
                    {f === 'all' ? `All (${report.requirements.length})` : f}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {displayedReqs.length === 0 ? (
            <div className="px-6 py-12 text-center text-slate-500 text-sm">
              No requirements match the current filter.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full" role="table" aria-label="Requirements verification results">
                <thead>
                  <tr className="border-b border-slate-800">
                    <th scope="col" className="px-4 py-3 text-left">
                      <button
                        className="section-label hover:text-slate-400 transition-colors"
                        onClick={() => toggleSort('req_id')}
                        aria-sort={sortKey === 'req_id' ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                      >
                        ID{sortIndicator('req_id')}
                      </button>
                    </th>
                    <th scope="col" className="px-4 py-3 text-left">
                      <button
                        className="section-label hover:text-slate-400 transition-colors"
                        onClick={() => toggleSort('title')}
                        aria-sort={sortKey === 'title' ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                      >
                        Requirement{sortIndicator('title')}
                      </button>
                    </th>
                    <th scope="col" className="px-4 py-3 text-left">
                      <button
                        className="section-label hover:text-slate-400 transition-colors"
                        onClick={() => toggleSort('status')}
                        aria-sort={sortKey === 'status' ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                      >
                        Status{sortIndicator('status')}
                      </button>
                    </th>
                    <th scope="col" className="px-4 py-3 text-left section-label hidden md:table-cell">
                      Conditions
                    </th>
                    <th scope="col" className="px-4 py-3 text-left section-label hidden lg:table-cell">
                      Note
                    </th>
                    <th scope="col" className="px-4 py-3 w-8">
                      <span className="sr-only">Open</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {displayedReqs.map((req) => (
                    <RequirementRow
                      key={req.req_id}
                      req={req}
                      onClick={() => setSelectedReq(req)}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Test results */}
        {test_results.items.length > 0 && (
          <TestResultsPanel testResults={test_results} />
        )}

        {/* Limitations */}
        {report.limitations.length > 0 && (
          <div className="card p-4 space-y-2">
            <p className="section-label">Known limitations</p>
            <ul className="space-y-1.5">
              {report.limitations.map((l, i) => (
                <li key={i} className="text-xs text-slate-500 flex items-start gap-2">
                  <span className="text-slate-500 mt-0.5 flex-shrink-0">·</span>
                  {l}
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Trace viewer */}
        <TraceViewer
          events={traceEvents}
          isLoading={traceLoading}
          error={traceError}
        />
      </div>

      {/* Evidence drawer */}
      {selectedReq && (
        <EvidenceDrawer
          req={selectedReq}
          report={report}
          onClose={() => setSelectedReq(null)}
        />
      )}
    </main>
  )
}

// ---------------------------------------------------------------------------
// Test results panel (inline)
// ---------------------------------------------------------------------------

function TestResultsPanel({ testResults }: { testResults: TestResults }) {
  const [expanded, setExpanded] = useState(false)

  const outcomeColor = (outcome: string) => {
    switch (outcome) {
      case 'passed':  return 'text-emerald-400'
      case 'failed':  return 'text-red-400'
      case 'error':   return 'text-red-400'
      case 'skipped': return 'text-slate-500'
      default:        return 'text-amber-400'
    }
  }

  return (
    <div className="card overflow-hidden">
      <button
        className="w-full flex items-center justify-between px-4 sm:px-6 py-4 hover:bg-slate-800/40 transition-colors"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
        aria-controls="test-results-body"
      >
        <div className="flex items-center gap-3">
          <p className="text-sm font-medium text-slate-200">Test Results</p>
          <div className="flex items-center gap-2 text-xs">
            <span className="text-emerald-400">{testResults.passed} passed</span>
            {testResults.failed > 0 && <span className="text-red-400">{testResults.failed} failed</span>}
            {testResults.errors > 0 && <span className="text-red-400">{testResults.errors} errors</span>}
            {testResults.skipped > 0 && <span className="text-slate-500">{testResults.skipped} skipped</span>}
          </div>
        </div>
        <span className="text-slate-500 text-xs">{expanded ? '▲' : '▼'}</span>
      </button>

      {expanded && (
        <div id="test-results-body" className="border-t border-slate-800 divide-y divide-slate-800/50 max-h-80 overflow-y-auto">
          {testResults.collection_errors.length > 0 && (
            <div className="px-6 py-3 space-y-1">
              <p className="section-label text-red-500">Collection errors</p>
              {testResults.collection_errors.map((e, i) => (
                <pre key={i} className="text-xs text-red-400 font-mono whitespace-pre-wrap">{e}</pre>
              ))}
            </div>
          )}
          {testResults.items.map((item, i) => (
            <div key={i} className="px-4 sm:px-6 py-3 flex flex-col sm:flex-row sm:items-center gap-1 sm:gap-3">
              <span className={`text-xs font-semibold uppercase w-14 flex-shrink-0 ${outcomeColor(item.outcome)}`}>
                {item.outcome}
              </span>
              <span className="font-mono text-xs text-slate-400 flex-1 truncate" title={item.nodeid}>
                {item.nodeid}
              </span>
              {item.is_assertion_failure && item.failing_line != null && (
                <span className="text-xs text-red-500 flex-shrink-0">
                  L{item.failing_line}
                </span>
              )}
              {item.duration > 0 && (
                <span className="text-xs text-slate-500 flex-shrink-0">
                  {item.duration.toFixed(2)}s
                </span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
