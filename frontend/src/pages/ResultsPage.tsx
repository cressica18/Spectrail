/**
 * ResultsPage — Forensic Verification Results Report Dashboard.
 *
 * Information Hierarchy:
 * 1. Overall Outcome (Definitive Verdict Hero)
 * 2. Key Metrics Deck (Verified, Failed, Unverified, Tests)
 * 3. Important Failures Spotlight (Suspected defects, assertion diffs)
 * 4. Evidence Investigation Map (Visual route trace with real report data)
 * 5. Requirements Evidence Table (Filterable, sortable, expandable)
 * 6. Investigation Loop Telemetry (Iterations, termination reason)
 * 7. Test Results Suite (pytest breakdown, duration, failures)
 * 8. Execution Trace Log
 * 9. JSON Report Export
 */

import { useCallback, useEffect, useState } from 'react'
import { getJobReport, getJobTrace } from '../api/client'
import { EvidenceDrawer } from '../components/EvidenceDrawer'
import { TraceViewer } from '../components/TraceViewer'
import { EvidenceFlowVisualization } from '../components/EvidenceFlowVisualization'
import { TraceabilityGraph } from '../components/TraceabilityGraph'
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

function MetricCard({
  label,
  count,
  total,
  colorClass,
  barColor,
}: {
  label: string
  count: number
  total: number
  colorClass: string
  barColor: string
}) {
  const pct = total > 0 ? Math.round((count / total) * 100) : 0
  return (
    <div className="card p-4 space-y-2.5 bg-surface-panel border-line">
      <div className="flex items-center justify-between">
        <p className="section-label">{label}</p>
        <span className="text-[11px] font-mono text-text-muted">{pct}%</span>
      </div>
      <div className="flex items-baseline gap-2">
        <span className={`text-2xl sm:text-3xl font-display font-bold ${colorClass}`}>{count}</span>
        <span className="text-xs font-mono text-text-muted">/ {total} reqs</span>
      </div>
      <div className="progress-track h-1.5">
        <div
          className={`h-full rounded-full transition-all duration-700 ${barColor}`}
          style={{ width: `${pct}%` }}
        />
      </div>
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
  const isFailed = req.status === 'Failed'
  const isUnverified = req.status === 'Unverified'

  return (
    <tr
      className={`border-b border-line hover:bg-surface-lift cursor-pointer transition-colors outline-none
        ${isFailed ? 'bg-rose-950/10 hover:bg-rose-950/20' : isUnverified ? 'bg-amber-950/10 hover:bg-amber-950/20' : ''}`}
      onClick={onClick}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          onClick()
        }
      }}
      tabIndex={0}
      role="button"
      aria-label={`Open evidence for ${req.req_id}: ${req.title}`}
    >
      <td className="px-4 py-3.5 text-xs font-mono font-bold text-accent whitespace-nowrap">
        {req.req_id}
      </td>
      <td className="px-4 py-3.5 text-xs sm:text-sm text-text font-medium max-w-xs sm:max-w-md truncate">
        {req.title}
        {req.suspected_issue && (
          <span className="block text-[11px] font-mono text-rose-400 truncate mt-0.5">
            Defect: {req.suspected_issue}
          </span>
        )}
      </td>
      <td className="px-4 py-3.5">
        <StatusBadge status={req.status} size="sm" />
      </td>
      <td className="px-4 py-3.5 hidden md:table-cell">
        <div className="flex flex-wrap gap-1.5">
          {req.conditions.map((c) => (
            <ConditionStatusDot key={c.condition_id} status={c.status} showLabel={false} />
          ))}
        </div>
      </td>
      <td className="px-4 py-3.5 hidden lg:table-cell text-xs font-mono text-text-muted max-w-xs truncate">
        {reasonLabel(req.reason_code) || req.explanation.slice(0, 60) || '—'}
      </td>
      <td className="px-4 py-3.5 text-text-muted text-xs font-mono text-right" aria-hidden="true">
        ›
      </td>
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
      return { message: msg || 'Authentication required. Please provide valid upload code.', isRetryable: false, isAuthError: true, isNotFound: false }
    case 403:
      return { message: msg || 'Access denied.', isRetryable: false, isAuthError: true, isNotFound: false }
    case 404:
      return { message: msg || 'Report not found. The job may have expired or was discarded.', isRetryable: false, isAuthError: false, isNotFound: true }
    case 409:
      return { message: msg || 'Report not ready yet. Verification is currently running.', isRetryable: true, isAuthError: false, isNotFound: false }
    case 429:
      return { message: msg || 'Rate limit exceeded.', isRetryable: true, isAuthError: false, isNotFound: false }
    case 500:
    case 503:
      return { message: msg || 'Server error loading report.', isRetryable: true, isAuthError: false, isNotFound: false }
    default:
      return { message: msg || `Failed to fetch report with status ${err.status}`, isRetryable: err.status >= 500, isAuthError: false, isNotFound: false }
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
  const [activeView, setActiveView] = useState<'report' | 'traceability'>('report')
  const [hasOpenedTraceability, setHasOpenedTraceability] = useState(false)

  useEffect(() => {
    setActiveView('report')
    setHasOpenedTraceability(false)
    setSelectedReq(null)
  }, [jobId])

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

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortKey(key)
      setSortDir('asc')
    }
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
      <main className="min-h-screen bg-ink flex items-center justify-center p-6" role="alert">
        <div className="card max-w-md w-full p-6 text-center space-y-4 bg-surface border-line">
          <div className="w-12 h-12 rounded-full bg-rose-500/10 border border-rose-500/30 flex items-center justify-center mx-auto text-rose-400">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="1.5" />
              <path d="M12 7v6M12 16v1" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </div>
          <div>
            <h1 className="text-lg font-display font-bold text-text">
              {isAuthError ? 'Access Denied' : isNotFound ? 'Report Not Found' : 'Failed to Load Report'}
            </h1>
            <p className="text-xs font-mono text-text-muted mt-1 leading-relaxed">{message}</p>
          </div>
          <div className="flex gap-3 justify-center pt-2">
            {isRetryable && (
              <button onClick={handleRetry} className="btn-primary text-xs font-mono">
                Retry
              </button>
            )}
            <button onClick={onReset} className="btn-secondary text-xs font-mono">
              New Verification
            </button>
          </div>
        </div>
      </main>
    )
  }

  if (!report) {
    return (
      <main className="min-h-screen bg-ink flex items-center justify-center" aria-live="polite" aria-label="Loading verification report">
        <div className="flex items-center gap-3 text-text-muted font-mono text-xs animate-pulse">
          <span className="w-2 h-2 rounded-full bg-accent animate-ping" />
          <span>Assembling forensic evidence report…</span>
        </div>
      </main>
    )
  }

  const { summary, test_results } = report
  const displayedReqs = sortedRequirements()
  const failedReqs = report.requirements.filter((r) => r.status === 'Failed')

  const hasInvestigation =
    report.investigation_iterations > 0 || report.investigation_termination_reason != null

  const isAnalysisOnly =
    !report.test_results?.executed ||
    (report.execution?.source === 'user_upload' && report.execution?.uploaded_code_executed === false)

  const sortIndicator = (key: SortKey) =>
    sortKey === key ? (sortDir === 'asc' ? ' ↑' : ' ↓') : ''

  return (
    <main id="main-content" className="min-h-screen bg-ink flex flex-col relative text-text">
      {/* Background CAD grid */}
      <div className="tech-grid" aria-hidden="true" />

      {/* Header */}
      <header className="border-b border-line bg-ink/90 backdrop-blur-md sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3.5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-surface border border-line-bright flex items-center justify-center text-accent">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <rect x="3" y="3" width="18" height="18" rx="4" stroke="currentColor" strokeWidth="1.75" />
                <path d="M7 8h10M7 12h6M7 16h8" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
                <circle cx="16" cy="14" r="3" fill="#080b11" stroke="#34d399" strokeWidth="1.5" />
                <path d="M15 14l1 1 2-2" stroke="#34d399" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
            <div>
              <span className="font-display font-bold text-base tracking-tight text-text">SpecTrail</span>
              <span className="text-text-muted mx-2">/</span>
              <span className="font-mono text-xs text-accent">{jobId.slice(0, 8)}</span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              id="download-report-btn"
              onClick={handleDownload}
              className="btn-secondary text-xs font-mono py-1.5 px-3 flex items-center gap-2"
            >
              <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M8 2v8M4 7l4 4 4-4M2 13h12" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span>Download JSON</span>
            </button>
            <button
              onClick={onReset}
              className="text-xs font-mono text-text-muted hover:text-text transition-colors py-1.5 px-2.5 rounded hover:bg-surface-lift"
            >
              ← New
            </button>
          </div>
        </div>
      </header>

      {/* Main Report Body */}
      <div className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-8 z-10">
        {/* Meta Bar */}
        <div className="flex items-center justify-between text-xs font-mono text-text-muted border-b border-line pb-3 flex-wrap gap-2">
          <div className="flex items-center gap-3">
            <span>Job ID: <code className="text-text font-semibold">{report.job_id}</code></span>
            <span>·</span>
            <span>Created: {formatDate(report.created_at)}</span>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {isAnalysisOnly ? (
              <span className="tag-mono border-amber-500/40 text-amber-400 bg-amber-950/20">
                Analysis-only: uploaded code was not executed
              </span>
            ) : (
              <span className="tag-mono border-emerald-500/40 text-emerald-400 bg-emerald-950/20">
                {report.execution?.uploaded_code_executed
                  ? 'tests executed (isolated Docker sandbox)'
                  : 'tests executed (bundled trusted example)'}
              </span>
            )}
            <span className="tag-mono">Mode: {report.exec_mode}</span>
          </div>
        </div>

        {/* Analysis-only notice callout for uploads without execution */}
        {isAnalysisOnly && (
          <div className="bg-amber-950/15 border border-amber-500/30 rounded-lg p-3.5 flex items-start gap-3 text-xs font-mono text-amber-300">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" className="flex-shrink-0 text-amber-400 mt-0.5" aria-hidden="true">
              <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="1.5" />
              <path d="M12 8v4m0 4h.01" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
            <div>
              <p className="font-semibold text-amber-200">Analysis-only Mode (Hosted Demo)</p>
              <p className="text-amber-300/90 mt-0.5 leading-relaxed">
                {report.execution?.reason ||
                  'Uploaded code and tests were not executed in this hosted demo. Requirements that require runtime test verification remain Unverified.'}
              </p>
            </div>
          </div>
        )}

        {/* Compact AI-Usage Telemetry Strip */}
        {report.ai_usage && (
          <div className="bg-surface-panel border border-line rounded-lg p-3 flex items-center justify-between flex-wrap gap-3 text-xs font-mono">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-text-muted">Model:</span>
              <span className="text-accent font-semibold">{report.ai_usage.model_id ?? 'gemini-3.5-flash'}</span>
              <span className="text-text-muted">via {report.ai_usage.provider || 'Gemini + Groq'}</span>
              <span className="text-line-bright">|</span>
              <span className="text-text-muted">Extraction:</span>
              <span className={report.ai_usage.fallback_used ? 'text-amber-400 font-semibold' : 'text-emerald-400 font-semibold'}>
                {report.ai_usage.extraction_source === 'llm_live'
                  ? 'Live Inference'
                  : report.ai_usage.extraction_source === 'llm_cache'
                  ? 'Cached Inference'
                  : 'Parser Fallback'}
              </span>
            </div>
            <div className="flex items-center gap-3 flex-wrap text-[11px]">
              <span>Live Calls: <strong className="text-text">{report.ai_usage.live_calls}</strong></span>
              <span>Cache Hits: <strong className="text-text">{report.ai_usage.cache_hits}</strong></span>
              <span>Tokens In: <strong className="text-text">{report.ai_usage.tokens_in.toLocaleString()}</strong></span>
              <span>Tokens Out: <strong className="text-text">{report.ai_usage.tokens_out.toLocaleString()}</strong></span>
              <span className={`px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider ${
                report.ai_usage.fallback_used
                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                  : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
              }`}>
                {report.ai_usage.fallback_used ? 'Fallback Used' : 'AI Verified'}
              </span>
            </div>
          </div>
        )}

        {/* View Switcher Tabs */}
        <div className="flex items-center justify-between border-b border-line pb-px flex-wrap gap-3">
          <div className="flex items-center gap-1 sm:gap-2" role="tablist" aria-label="Results view mode">
            <button
              id="view-report-tab"
              role="tab"
              aria-selected={activeView === 'report'}
              aria-controls="report-view-panel"
              onClick={() => setActiveView('report')}
              className={`px-3.5 py-2 font-mono text-xs uppercase tracking-wider font-semibold border-b-2 transition-all flex items-center gap-2 ${
                activeView === 'report'
                  ? 'border-accent text-accent bg-accent-dim/10 rounded-t'
                  : 'border-transparent text-text-muted hover:text-text hover:border-line-bright'
              }`}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <rect x="3" y="3" width="18" height="18" rx="2" />
                <path d="M3 9h18M9 21V9" />
              </svg>
              <span>Verification Report</span>
            </button>
            <button
              id="view-traceability-tab"
              role="tab"
              aria-selected={activeView === 'traceability'}
              aria-controls="traceability-view-panel"
              onClick={() => {
                setActiveView('traceability')
                setHasOpenedTraceability(true)
              }}
              className={`px-3.5 py-2 font-mono text-xs uppercase tracking-wider font-semibold border-b-2 transition-all flex items-center gap-2 ${
                activeView === 'traceability'
                  ? 'border-accent text-accent bg-accent-dim/10 rounded-t'
                  : 'border-transparent text-text-muted hover:text-text hover:border-line-bright'
              }`}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <circle cx="6" cy="6" r="3" />
                <circle cx="18" cy="18" r="3" />
                <path d="M8.5 8.5l7 7" />
              </svg>
              <span>Requirement Traceability</span>
            </button>
          </div>

          {activeView === 'report' ? (
            <button
              id="open-traceability-link"
              onClick={() => {
                setActiveView('traceability')
                setHasOpenedTraceability(true)
              }}
              className="text-xs font-mono text-accent hover:underline flex items-center gap-1.5 transition-colors py-1"
            >
              <span>View Full Traceability Graph</span>
              <span>→</span>
            </button>
          ) : (
            <button
              id="back-to-report-link"
              onClick={() => setActiveView('report')}
              className="text-xs font-mono text-text-muted hover:text-text flex items-center gap-1.5 transition-colors py-1"
            >
              <span>← Back to Report</span>
            </button>
          )}
        </div>

        {/* Verification Report View Panel */}
        <div
          id="report-view-panel"
          role="tabpanel"
          aria-labelledby="view-report-tab"
          style={{ display: activeView === 'report' ? 'block' : 'none' }}
          className="space-y-8"
        >

        {/* 1. Overall Outcome Banner (Forensic Summary Hero) */}
        <div
          className={`card p-5 sm:p-6 border transition-all ${
            summary.failed_count > 0
              ? 'bg-gradient-to-r from-rose-950/20 via-surface to-surface border-rose-500/30'
              : summary.unverified_count > 0
              ? 'bg-gradient-to-r from-amber-950/20 via-surface to-surface border-amber-500/30'
              : 'bg-gradient-to-r from-emerald-950/20 via-surface to-surface border-emerald-500/30'
          }`}
        >
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div className="flex items-start gap-4">
              <div className="mt-1 flex-shrink-0">
                <StatusBadge
                  status={
                    summary.failed_count > 0
                      ? 'Failed'
                      : summary.unverified_count > 0
                      ? 'Unverified'
                      : 'Verified'
                  }
                  size="md"
                />
              </div>
              <div className="space-y-1">
                <h1 className="text-xl sm:text-2xl font-display font-bold text-text">
                  Verification result
                </h1>
                <p className="text-xs sm:text-sm text-text-dim leading-relaxed">
                  {summary.total_requirements} requirement{summary.total_requirements === 1 ? '' : 's'} evaluated —{' '}
                  <span className="text-emerald-400 font-semibold">{summary.verified_count} Verified</span>,{' '}
                  <span className="text-rose-400 font-semibold">{summary.failed_count} Failed</span>,{' '}
                  <span className="text-amber-400 font-semibold">{summary.unverified_count} Unverified</span>.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-3 font-mono text-xs">
              <span className="tag-mono bg-surface text-text">
                {summary.tests_passed} of {summary.total_tests} tests passing
              </span>
            </div>
          </div>
        </div>

        {/* 2. Key Metrics Deck */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 sm:gap-4">
          <MetricCard
            label="Verified"
            count={summary.verified_count}
            total={summary.total_requirements}
            colorClass="text-emerald-400"
            barColor="bg-emerald-500"
          />
          <MetricCard
            label="Failed"
            count={summary.failed_count}
            total={summary.total_requirements}
            colorClass="text-rose-400"
            barColor="bg-rose-500"
          />
          <MetricCard
            label="Unverified"
            count={summary.unverified_count}
            total={summary.total_requirements}
            colorClass="text-amber-400"
            barColor="bg-amber-500"
          />
          <div className="card p-4 space-y-2 bg-surface-panel border-line">
            <p className="section-label">Pytest Suite</p>
            <p className="text-2xl sm:text-3xl font-display font-bold text-text">{summary.total_tests}</p>
            <p className="text-xs font-mono text-text-muted">
              <span className="text-emerald-400 font-semibold">{summary.tests_passed} passed</span>
              {summary.tests_failed > 0 && (
                <span className="text-rose-400 font-semibold ml-2">{summary.tests_failed} failed</span>
              )}
            </p>
          </div>
          <div className="card p-4 space-y-2 bg-surface-panel border-line">
            <p className="section-label">Requirements</p>
            <p className="text-2xl sm:text-3xl font-display font-bold text-text">{summary.total_requirements}</p>
            <p className="text-xs font-mono text-text-muted">100% evaluated</p>
          </div>
        </div>

        {/* 3. Important Failures Spotlight (Forensic Priority 1) */}
        {failedReqs.length > 0 && (
          <section className="space-y-3">
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-rose-400 animate-pulse" />
              <p className="section-label text-rose-400">Critical Failure Analysis</p>
            </div>
            <div className="space-y-3">
              {failedReqs.map((failed) => (
                <div
                  key={failed.req_id}
                  className="card p-5 bg-rose-950/15 border-rose-500/35 space-y-3"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-rose-500/20 text-rose-300 border border-rose-500/30">
                        {failed.req_id}
                      </span>
                      <h3 className="font-display font-bold text-sm sm:text-base text-text">
                        Defect in {failed.req_id}
                      </h3>
                    </div>
                    <button
                      onClick={() => setSelectedReq(failed)}
                      className="btn-secondary text-xs font-mono py-1 px-3 self-start sm:self-auto"
                    >
                      Inspect Assertion Proof →
                    </button>
                  </div>

                  {failed.suspected_issue && (
                    <p className="p-3 rounded-lg bg-surface-panel border border-rose-500/30 font-mono text-xs text-rose-200">
                      Suspected Defect: {failed.suspected_issue}
                    </p>
                  )}

                  <p className="text-xs text-text-dim leading-relaxed">
                    {failed.explanation}
                  </p>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* 4. Live Evidence Investigation Map with Real Report Data */}
        <section className="space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <p className="section-label">Evidence Tracing</p>
              <h2 className="text-lg font-display font-bold text-text">Evidence Investigation Map</h2>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-xs font-mono text-text-muted hidden sm:inline-block">
                Traced from live job report
              </span>
              <button
                id="switch-to-traceability-btn"
                onClick={() => {
                  setActiveView('traceability')
                  setHasOpenedTraceability(true)
                }}
                className="btn-secondary text-xs font-mono py-1 px-2.5 flex items-center gap-1.5"
              >
                <span>Full Traceability Graph</span>
                <span>→</span>
              </button>
            </div>
          </div>

          <EvidenceFlowVisualization
            report={report}
            onSelectReq={(reqId) => {
              const r = report.requirements.find((item) => item.req_id === reqId)
              if (r) setSelectedReq(r)
            }}
          />
        </section>

        {/* 5. Requirements Table */}
        <section className="card overflow-hidden bg-surface border-line space-y-0">
          <div className="px-4 sm:px-6 py-4 border-b border-line flex items-center justify-between gap-4 flex-wrap bg-surface-panel">
            <div>
              <p className="section-label">Requirements Matrix</p>
              <h2 className="text-base font-display font-bold text-text">Evaluated Specifications</h2>
            </div>

            {/* Filter Buttons */}
            <div className="flex items-center gap-1.5 flex-wrap">
              {(['all', 'Verified', 'Failed', 'Unverified'] as const).map((f) => (
                <button
                  key={f}
                  onClick={() => setStatusFilter(f)}
                  className={`text-xs font-mono px-3 py-1 rounded-md border transition-colors
                    ${statusFilter === f
                      ? 'bg-surface-lift border-accent text-accent font-semibold shadow-sm'
                      : 'border-line text-text-muted hover:text-text hover:border-line-bright'}`}
                  aria-pressed={statusFilter === f}
                >
                  {f === 'all' ? `All (${report.requirements.length})` : f}
                </button>
              ))}
            </div>
          </div>

          {displayedReqs.length === 0 ? (
            <div className="px-6 py-12 text-center text-text-muted font-mono text-xs">
              No requirements match the selected status filter.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left" role="table" aria-label="Requirements verification results">
                <thead>
                  <tr className="border-b border-line bg-surface/50 text-[11px] font-mono text-text-muted uppercase">
                    <th scope="col" className="px-4 py-3">
                      <button
                        className="hover:text-text transition-colors flex items-center gap-1"
                        onClick={() => toggleSort('req_id')}
                        aria-sort={sortKey === 'req_id' ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                      >
                        <span>ID</span>
                        <span>{sortIndicator('req_id')}</span>
                      </button>
                    </th>
                    <th scope="col" className="px-4 py-3">
                      <button
                        className="hover:text-text transition-colors flex items-center gap-1"
                        onClick={() => toggleSort('title')}
                        aria-sort={sortKey === 'title' ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                      >
                        <span>Requirement</span>
                        <span>{sortIndicator('title')}</span>
                      </button>
                    </th>
                    <th scope="col" className="px-4 py-3">
                      <button
                        className="hover:text-text transition-colors flex items-center gap-1"
                        onClick={() => toggleSort('status')}
                        aria-sort={sortKey === 'status' ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                      >
                        <span>Status</span>
                        <span>{sortIndicator('status')}</span>
                      </button>
                    </th>
                    <th scope="col" className="px-4 py-3 hidden md:table-cell">
                      Conditions
                    </th>
                    <th scope="col" className="px-4 py-3 hidden lg:table-cell">
                      Forensic Note
                    </th>
                    <th scope="col" className="px-4 py-3 w-8 text-right">
                      <span className="sr-only">Open evidence</span>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line-subtle">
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
        </section>

        {/* 6. Investigation Loop Telemetry (if present) */}
        {hasInvestigation && (
          <section className="card p-5 bg-surface-panel border-line space-y-3">
            <p className="section-label">Investigation loop</p>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              {[
                { label: 'Iterations', value: report.investigation_iterations },
                { label: 'Accepted Requests', value: report.investigation_requests_accepted },
                { label: 'Duplicate Requests', value: report.investigation_requests_duplicate },
                { label: 'Invalid Requests', value: report.investigation_requests_invalid },
              ].map(({ label, value }) => (
                <div key={label} className="p-3 rounded-lg bg-surface border border-line-subtle">
                  <p className="text-[11px] font-mono text-text-muted">{label}</p>
                  <p className="text-xl font-display font-bold text-text mt-1">{value}</p>
                </div>
              ))}
            </div>
            {report.investigation_termination_reason && (
              <div className="p-2.5 rounded-lg bg-surface border border-line-subtle font-mono text-xs text-text-muted flex items-center gap-2">
                <span className="text-text-dim font-bold">Termination:</span>
                <span className="text-accent">{report.investigation_termination_reason}</span>
              </div>
            )}
          </section>
        )}

        {/* 7. Test Results Suite */}
        {test_results.items.length > 0 && (
          <TestResultsPanel testResults={test_results} />
        )}

        {/* 8. Known Limitations */}
        {report.limitations.length > 0 && (
          <div className="card p-4 sm:p-5 bg-surface-panel border-line space-y-2">
            <p className="section-label">Sandbox Limitations</p>
            <ul className="space-y-1.5 font-mono text-xs text-text-muted">
              {report.limitations.map((lim, i) => (
                <li key={i} className="flex items-start gap-2">
                  <span className="text-accent">·</span>
                  <span>{lim}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* 9. Execution Trace Log */}
        <TraceViewer
          events={traceEvents}
          isLoading={traceLoading}
          error={traceError}
        />
        </div>

        {/* Requirement Traceability View Panel */}
        {hasOpenedTraceability && (
          <div
            id="traceability-view-panel"
            role="tabpanel"
            aria-labelledby="view-traceability-tab"
            style={{ display: activeView === 'traceability' ? 'block' : 'none' }}
            className="space-y-4"
          >
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div>
                <p className="section-label">End-to-End Audit Chain</p>
                <h2 className="text-lg font-display font-bold text-text">Requirement Traceability Graph</h2>
              </div>
              <span className="text-xs font-mono text-text-muted hidden sm:inline-block">
                Requirement → Condition → Evidence → Test → Assertion → Result → Verdict
              </span>
            </div>

            <div className="card overflow-hidden bg-surface border-line h-[720px] min-h-[640px] flex flex-col">
              <TraceabilityGraph jobId={jobId} />
            </div>
          </div>
        )}
      </div>

      {/* Slide-in Evidence Drawer */}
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

function TestResultsPanel({ testResults }: { testResults: TestResults }) {
  const [expanded, setExpanded] = useState(false)

  const outcomeBadge = (outcome: string) => {
    switch (outcome) {
      case 'passed':
        return <span className="text-emerald-400 font-mono font-bold">PASSED</span>
      case 'failed':
        return <span className="text-rose-400 font-mono font-bold">FAILED</span>
      case 'error':
        return <span className="text-rose-400 font-mono font-bold">ERROR</span>
      case 'skipped':
        return <span className="text-text-muted font-mono font-medium">SKIPPED</span>
      default:
        return <span className="text-amber-400 font-mono font-medium">{outcome.toUpperCase()}</span>
    }
  }

  return (
    <div className="card overflow-hidden bg-surface-panel border-line">
      <button
        className="w-full flex items-center justify-between px-4 sm:px-6 py-4 hover:bg-surface-lift transition-colors"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
        aria-controls="test-results-body"
      >
        <div className="flex items-center gap-3">
          <p className="text-sm font-semibold text-text">Test Results</p>
          <div className="flex items-center gap-2 text-xs font-mono">
            <span className="text-emerald-400 font-semibold">{testResults.passed} passed</span>
            {testResults.failed > 0 && <span className="text-rose-400 font-semibold">{testResults.failed} failed</span>}
            {testResults.errors > 0 && <span className="text-rose-400 font-semibold">{testResults.errors} errors</span>}
            {testResults.skipped > 0 && <span className="text-text-muted">{testResults.skipped} skipped</span>}
          </div>
        </div>
        <span className="text-text-muted text-xs font-mono">{expanded ? '▲ Hide' : '▼ View Suite'}</span>
      </button>

      {expanded && (
        <div id="test-results-body" className="border-t border-line divide-y divide-line-subtle max-h-96 overflow-y-auto">
          {testResults.collection_errors.length > 0 && (
            <div className="px-6 py-3 space-y-1 bg-rose-950/20 border-b border-rose-500/30">
              <p className="section-label text-rose-400">Collection errors</p>
              {testResults.collection_errors.map((e, i) => (
                <pre key={i} className="text-xs text-rose-300 font-mono whitespace-pre-wrap">{e}</pre>
              ))}
            </div>
          )}

          {testResults.items.map((item, i) => (
            <div key={i} className="px-4 sm:px-6 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-1 text-xs font-mono hover:bg-surface-lift/50">
              <div className="flex items-center gap-3 min-w-0 flex-1">
                <span className="w-16 flex-shrink-0">{outcomeBadge(item.outcome)}</span>
                <span className="text-text-dim truncate font-medium" title={item.nodeid}>
                  {item.nodeid}
                </span>
              </div>

              <div className="flex items-center gap-3 flex-shrink-0 text-text-muted">
                {item.is_assertion_failure && item.failing_line != null && (
                  <span className="text-rose-400 font-semibold">
                    Assertion at L{item.failing_line}
                  </span>
                )}
                {item.duration > 0 && (
                  <span>{item.duration.toFixed(2)}s</span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}