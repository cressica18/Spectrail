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

import React, { useCallback, useEffect, useState } from 'react'
import { Link } from '../router'
import { getJobReport, getJobTrace, getMutationResults, runMutationTesting } from '../api/client'
import { EvidenceDrawer } from '../components/EvidenceDrawer'
import { TraceViewer } from '../components/TraceViewer'
import { EvidenceFlowVisualization } from '../components/EvidenceFlowVisualization'
import { TraceabilityGraph } from '../components/TraceabilityGraph'
import { ConditionStatusDot } from '../components/ui/ConditionStatusDot'
import { StatusBadge } from '../components/ui/StatusBadge'
import { SkeletonCard } from '../components/ui/Skeleton'
import type {
  ApiError,
  Report,
  RequirementStatus,
  RequirementVerification,
  TestResults,
  TraceEvent,
  MutationRunSummary,
  MutantRecord,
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

function getRequirementTraceabilityChain(req: RequirementVerification, report: Report) {
  const conditionIds = new Set(req.conditions.map((c) => c.condition_id))

  const validated = (report.validated_links ?? []).filter((l) => conditionIds.has(l.condition_id))
  const validatedEvidenceIds = new Set(validated.map((l) => l.evidence_id))

  for (const c of req.conditions) {
    for (const eid of c.evidence_ids ?? []) {
      validatedEvidenceIds.add(eid)
    }
  }

  const symbols: { name: string; path?: string; line?: number }[] = []
  const tests: { name: string; path?: string; line?: number }[] = []
  const quotes: string[] = []

  for (const item of report.evidence_items ?? []) {
    if (validatedEvidenceIds.has(item.id)) {
      if (item.kind === 'symbol') {
        symbols.push({
          name: item.qualname || item.id,
          path: item.path,
          line: item.start_line ?? undefined,
        })
      } else if (item.kind === 'test') {
        tests.push({
          name: item.qualname || item.id,
          path: item.path,
          line: item.start_line ?? undefined,
        })
      }
      for (const a of item.assertions ?? []) {
        if (a.quote && !quotes.includes(a.quote)) quotes.push(a.quote)
      }
    }
  }

  for (const vl of validated) {
    if (vl.assertion_quote && !quotes.includes(vl.assertion_quote)) {
      quotes.push(vl.assertion_quote)
    }
  }

  if (symbols.length === 0 && tests.length === 0) {
    for (const [sym, tList] of Object.entries(report.symbol_to_test_links ?? {})) {
      symbols.push({ name: sym })
      for (const t of tList) {
        if (!tests.some((existing) => existing.name === t)) {
          tests.push({ name: t })
        }
      }
    }
  }

  return { symbols, tests, quotes }
}

function RequirementRow({
  req,
  onClick,
  onToggleExpand,
  isExpanded,
}: {
  req: RequirementVerification
  onClick: () => void
  onToggleExpand: () => void
  isExpanded?: boolean
}) {
  const isFailed = req.status === 'Failed'
  const isUnverified = req.status === 'Unverified'

  return (
    <tr
      className={`border-b border-line hover:bg-surface-lift cursor-pointer transition-colors outline-none
        ${isFailed ? 'bg-failed-bg hover:bg-failed' : isUnverified ? 'bg-unverified-bg hover:bg-unverified' : ''}
        ${isExpanded ? 'border-b-0' : ''}`}
      onClick={onClick}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          onClick()
        }
      }}
      tabIndex={0}
      role="button"
      aria-expanded={isExpanded}
      aria-label={`Open evidence for ${req.req_id}: ${req.title}`}
    >
      <td className="px-4 py-3.5 text-xs font-tech font-bold text-accent whitespace-nowrap">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onToggleExpand()
            }}
            aria-label={`${isExpanded ? 'Collapse' : 'Expand'} details for ${req.req_id}`}
            aria-expanded={isExpanded}
            className="p-1 -ml-1 rounded text-text-muted hover:text-accent hover:bg-surface-lift transition-colors"
            title={isExpanded ? 'Collapse traceability chain' : 'Expand traceability chain'}
          >
            <span className="font-mono text-xs">{isExpanded ? '▾' : '▸'}</span>
          </button>
          <span>{req.req_id}</span>
        </div>
      </td>
      <td className="px-4 py-3.5 text-xs sm:text-sm text-text font-medium max-w-xs sm:max-w-md truncate">
        {req.title}
        {req.suspected_issue && (
          <span className="block text-[11px] font-tech font-semibold text-failed-soft truncate mt-0.5">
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
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation()
            onToggleExpand()
          }}
          className="text-text-muted hover:text-accent transition-colors text-xs font-mono"
          title="Toggle inline traceability chain"
        >
          {isExpanded ? '▴' : '▾'}
        </button>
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
  const [mutationData, setMutationData] = useState<MutationRunSummary | null>(null)
  const [mutationLoading, setMutationLoading] = useState(false)
  const [mutationError, setMutationError] = useState<string | null>(null)
  const [mutationExpanded, setMutationExpanded] = useState(false)
  const [retryCount, setRetryCount] = useState(0)
  const [activeView, setActiveView] = useState<'report' | 'traceability'>('report')
  const [hasOpenedTraceability, setHasOpenedTraceability] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [expandedReqId, setExpandedReqId] = useState<string | null>(null)

  useEffect(() => {
    setActiveView('report')
    setHasOpenedTraceability(false)
    setSelectedReq(null)
  }, [jobId])

  useEffect(() => {
    if (!jobId) return
    getMutationResults(jobId)
      .then(setMutationData)
      .catch(() => {
        // Mutation results may not exist yet
      })
  }, [jobId])

  const handleRunMutation = useCallback(async () => {
    if (!jobId || mutationLoading) return
    setMutationLoading(true)
    setMutationError(null)
    try {
      const result = await runMutationTesting(jobId)
      setMutationData(result)
    } catch (err) {
      const e = err as ApiError
      setMutationError(e.detail || 'Mutation testing failed')
    } finally {
      setMutationLoading(false)
    }
  }, [jobId, mutationLoading])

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
          <div className="w-12 h-12 rounded-full bg-failed-bg border border-failed-border flex items-center justify-center mx-auto text-failed-soft">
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
          <div className="flex gap-3 justify-center pt-2 flex-wrap">
            {isRetryable && (
              <button onClick={handleRetry} className="btn-primary text-xs font-mono">
                Retry
              </button>
            )}
            <button onClick={onReset} className="btn-secondary text-xs font-mono">
              New Verification
            </button>
            <Link to="/history" className="btn-secondary text-xs font-mono">
              View Past Runs
            </Link>
          </div>
        </div>
      </main>
    )
  }

  if (!report) {
    return (
      <main className="min-h-screen bg-ink" aria-live="polite" aria-label="Loading verification report">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-16 grid grid-cols-1 sm:grid-cols-2 gap-4">
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </div>
      </main>
    )
  }

  const { summary, test_results } = report
  const displayedReqs = sortedRequirements().filter((r) => {
    if (!searchQuery.trim()) return true
    const q = searchQuery.toLowerCase()
    return (
      r.req_id.toLowerCase().includes(q) ||
      r.title.toLowerCase().includes(q) ||
      r.explanation.toLowerCase().includes(q)
    )
  })
  const failedReqs = report.requirements.filter((r) => r.status === 'Failed')

  const hasInvestigation =
    report.investigation_iterations > 0 || report.investigation_termination_reason != null

  const isAnalysisOnly =
    !report.test_results?.executed ||
    (report.execution?.source === 'user_upload' && report.execution?.uploaded_code_executed === false)

  const sortIndicator = (key: SortKey) =>
    sortKey === key ? (sortDir === 'asc' ? ' ↑' : ' ↓') : ''

  return (
    <main id="main-content" className="min-h-screen bg-ink flex flex-col relative text-text z-10">
      {/* Subtle topographic background motion */}
      <div className="bg-motion" aria-hidden="true">
        <div className="topo-motion" />
      </div>
      {/* Background CAD grid */}
      <div className="tech-grid" aria-hidden="true" />

      {/* Header */}
      <header className="border-b border-line bg-ink/90 backdrop-blur-md sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3.5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-surface border border-line flex items-center justify-center text-accent">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true" className="text-accent">
                <rect x="3" y="3" width="18" height="18" rx="4" stroke="currentColor" strokeWidth="1.75" />
                <path d="M7 8h10M7 12h6M7 16h8" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
                <circle cx="16" cy="14" r="3" stroke="currentColor" strokeWidth="1.5" />
                <path d="M15 14l1 1 2-2" stroke="currentColor" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
            <div>
              <span className="font-display font-bold text-base tracking-tight text-text">SpecTrail</span>
              <span className="text-text-muted mx-2">/</span>
              <span className="font-tech text-xs text-accent">{jobId.slice(0, 8)}</span>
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
        <div className="flex items-center justify-between text-xs font-tech text-text-muted border-b border-line pb-3 flex-wrap gap-2">
          <div className="flex items-center gap-3">
            <span>Job ID: <code className="text-text font-semibold">{report.job_id}</code></span>
            <span>·</span>
            <span>Created: {formatDate(report.created_at)}</span>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {isAnalysisOnly ? (
              <span className="tag-mono border-line-subtle text-text-muted bg-surface-lift">
                Analysis-only: uploaded code was not executed
              </span>
            ) : (
              <span className="tag-mono border-line-subtle text-text-muted bg-surface-lift">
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
          <div className="card p-3.5 border-amber-500/30 bg-amber-950/10 flex items-start gap-3">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" className="flex-shrink-0 text-amber-400 mt-0.5" aria-hidden="true">
              <path d="M12 2L2 20h20L12 2z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
              <path d="M12 9v5M12 16.5v.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
            <div>
              <p className="font-semibold text-text">Analysis-only Mode (Hosted Demo)</p>
              <p className="text-text-dim text-xs mt-0.5 leading-relaxed">
                {report.execution?.reason ||
                  'Uploaded code and tests were not executed in this hosted demo. Requirements that require runtime test verification remain Unverified. Static evidence (AST symbols) is still used where available.'}
              </p>
            </div>
          </div>
        )}

        {/* Compact AI-Usage Telemetry Strip */}
        {report.ai_usage && (
          <div className="surface-card p-3 border-line flex items-center justify-between flex-wrap gap-3 text-xs font-tech">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-text-muted">Model:</span>
              <span className="text-accent font-semibold">{report.ai_usage.model_id ?? 'gemini-2.5-flash'}</span>
              <span className="text-text-muted">via {report.ai_usage.provider || 'Gemini + Groq'}</span>
              <span className="text-text-dim">|</span>
              <span className="text-text-muted">Extraction:</span>
              <span className="text-text font-semibold">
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
              <span className={`px-2 py-0.5 rounded text-[10px] font-semibold tracking-tight ${
                report.ai_usage.fallback_used
                  ? 'bg-surface border border-line-subtle text-text-muted'
                  : 'bg-surface border border-line-subtle text-text-muted'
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
              className={`px-3.5 py-2 font-tech text-[11px] font-semibold tracking-tight border-b-2 transition-all flex items-center gap-2 ${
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
              className={`px-3.5 py-2 font-tech text-[11px] font-semibold tracking-tight border-b-2 transition-all flex items-center gap-2 ${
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
              className="text-xs font-tech text-accent hover:underline flex items-center gap-1.5 transition-colors py-1"
            >
              <span>View Full Traceability Graph</span>
              <span>→</span>
            </button>
          ) : (
            <button
              id="back-to-report-link"
              onClick={() => setActiveView('report')}
              className="text-xs font-tech text-text-muted hover:text-text flex items-center gap-1.5 transition-colors py-1"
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
          className={`card p-5 sm:p-6 border surface-card space-y-2 ${
            summary.failed_count > 0
              ? 'border-failed-border/50'
              : summary.unverified_count > 0
              ? 'border-unverified-border/50'
              : 'border-verified-border/50'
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
                  <span className="text-verified-soft font-semibold">{summary.verified_count} Verified</span>,{' '}
                  <span className="text-failed-soft font-semibold">{summary.failed_count} Failed</span>,{' '}
                  <span className="text-unverified-soft font-semibold">{summary.unverified_count} Unverified</span>.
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
            colorClass="text-verified-soft"
            barColor="bg-verified"
          />
          <MetricCard
            label="Failed"
            count={summary.failed_count}
            total={summary.total_requirements}
            colorClass="text-failed-soft"
            barColor="bg-failed"
          />
          <MetricCard
            label="Unverified"
            count={summary.unverified_count}
            total={summary.total_requirements}
            colorClass="text-unverified-soft"
            barColor="bg-unverified"
          />
          <div className="card p-4 space-y-2 bg-surface-panel border-line">
            <p className="section-label">Pytest Suite</p>
            <p className="text-2xl sm:text-3xl font-display font-bold text-text">{summary.total_tests}</p>
            <p className="text-xs font-mono text-text-muted">
              <span className="text-verified-soft font-semibold">{summary.tests_passed} passed</span>
              {summary.tests_failed > 0 && (
                <span className="text-failed-soft font-semibold ml-2">{summary.tests_failed} failed</span>
              )}
            </p>
          </div>
          <div className="card p-4 space-y-2 bg-surface-panel border-line">
            <p className="section-label">Requirements</p>
            <p className="text-2xl sm:text-3xl font-display font-bold text-text">{summary.total_requirements}</p>
            <p className="text-xs font-mono text-text-muted">100% evaluated</p>
          </div>
        </div>

        {/* Verdict Semantics Guide */}
        <div className="card p-4 bg-surface-panel/80 border-line space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <span className="section-label">Verdict Semantics Guide</span>
            <Link to="/docs#verdicts" className="text-xs font-mono text-accent hover:underline">
              How verdicts are proven →
            </Link>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs font-mono">
            <div className="p-3 rounded-lg bg-surface border border-verified/30 space-y-1">
              <div className="flex items-center gap-1.5 font-bold text-verified">
                <span className="w-2 h-2 rounded-full bg-verified" />
                <span>Verified</span>
              </div>
              <p className="text-[11px] text-text-muted font-sans leading-relaxed">
                AST symbol linked, verbatim assertion quote confirmed in test code, and pytest execution passed.
              </p>
            </div>
            <div className="p-3 rounded-lg bg-surface border border-failed/30 space-y-1">
              <div className="flex items-center gap-1.5 font-bold text-failed">
                <span className="w-2 h-2 rounded-full bg-failed" />
                <span>Failed</span>
              </div>
              <p className="text-[11px] text-text-muted font-sans leading-relaxed">
                A linked test asserting this requirement failed execution, confirming a concrete defect.
              </p>
            </div>
            <div className="p-3 rounded-lg bg-surface border border-unverified/30 space-y-1">
              <div className="flex items-center gap-1.5 font-bold text-unverified">
                <span className="w-2 h-2 rounded-full bg-unverified" />
                <span>Unverified</span>
              </div>
              <p className="text-[11px] text-text-muted font-sans leading-relaxed">
                Insufficient proof: missing tests, ambiguous clauses, or tests not executed. Includes reason code.
              </p>
            </div>
          </div>
        </div>

          {/* 3. Important Failures Spotlight (Forensic Priority 1) */}
        {failedReqs.length > 0 && (
          <section className="space-y-3">
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-failed" />
              <p className="section-label text-text font-semibold">Critical Failure Analysis</p>
            </div>
            <div className="space-y-3">
              {failedReqs.map((failed) => (
                <div
                  key={failed.req_id}
                  className="card p-5 border-failed-bg/20 bg-failed-bg/5 space-y-3"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="font-tech text-[11px] font-semibold px-2 py-0.5 rounded bg-failed-bg text-failed-soft/80 border border-failed-border">
                        {failed.req_id}
                      </span>
                      <h3 className="font-display font-bold text-sm sm:text-base text-text">
                        Defect in {failed.req_id}
                      </h3>
                    </div>
                    <button
                      onClick={() => setSelectedReq(failed)}
                      className="btn-secondary font-tech text-[11px] py-1 px-3 self-start sm:self-auto"
                    >
                      Inspect Assertion Proof →
                    </button>
                  </div>

                  {failed.suspected_issue && (
                    <div className="p-3 rounded-lg bg-surface-panel border border-line-subtle space-y-1">
                      <span className="text-[10px] font-tech text-failed-soft uppercase tracking-wider font-semibold">
                        Suspected Defect
                      </span>
                      <pre className="font-tech text-xs text-text-dim whitespace-pre-wrap break-words font-mono">
                        {failed.suspected_issue}
                      </pre>
                    </div>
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

            {/* Search + Filter row */}
            <div className="flex items-center gap-3 flex-wrap flex-1 justify-end">
              {/* Search bar */}
              <div className="relative">
                <svg
                  className="absolute left-2.5 top-1/2 -translate-y-1/2 text-text-muted pointer-events-none"
                  width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
                  aria-hidden="true"
                >
                  <circle cx="11" cy="11" r="8" />
                  <path d="M21 21l-4.35-4.35" strokeLinecap="round" />
                </svg>
                <input
                  type="search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search requirements..."
                  className="pl-8 pr-3 py-1.5 text-xs font-mono bg-surface border border-line rounded-md text-text placeholder:text-text-muted focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent/30 w-52 transition-colors"
                  aria-label="Search requirements"
                />
              </div>

              {/* Filter Buttons */}
              <div className="flex items-center gap-1.5 flex-wrap">
                {(['all', 'Verified', 'Failed', 'Unverified'] as const).map((f) => (
                  <button
                    key={f}
                    onClick={() => setStatusFilter(f)}
                    className={`font-tech text-[11px] px-3 py-1 rounded-md border transition-colors
                      ${statusFilter === f
                        ? 'bg-surface-lift border-accent text-accent font-semibold shadow-soft'
                        : 'border-line text-text-muted hover:text-text hover:border-line-bright'}`}
                    aria-pressed={statusFilter === f}
                  >
                    {f === 'all' ? `All (${report.requirements.length})` : f}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {displayedReqs.length === 0 ? (
            <div className="px-6 py-12 text-center text-text-muted font-mono text-xs">
              {searchQuery.trim()
                ? 'No requirements match your search query.'
                : 'No requirements match the selected status filter.'}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left" role="table" aria-label="Requirements verification results">
                <thead>
                  <tr className="border-b border-line bg-surface-panel text-[11px] font-tech text-text-muted">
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
                  {displayedReqs.map((req) => {
                    const isExpanded = expandedReqId === req.req_id
                    const chain = getRequirementTraceabilityChain(req, report)
                    return (
                      <React.Fragment key={req.req_id}>
                        <RequirementRow
                          req={req}
                          onClick={() => setSelectedReq(req)}
                          onToggleExpand={() => setExpandedReqId(isExpanded ? null : req.req_id)}
                          isExpanded={isExpanded}
                        />
                        {isExpanded && (
                          <tr key={`${req.req_id}-detail`} className="bg-surface-panel/95 border-b border-line shadow-inner">
                            <td colSpan={6} className="px-5 py-4 space-y-4">
                              {/* Visual Traceability Chain */}
                              <div className="p-3.5 rounded-lg border border-line bg-surface/60 space-y-2.5">
                                <div className="text-[10px] font-mono text-text-muted uppercase tracking-wider font-semibold">
                                  Verification Traceability Path
                                </div>
                                <div className="flex items-center gap-2 flex-wrap font-mono text-xs">
                                  {/* 1. Requirement */}
                                  <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-accent/30 bg-accent/10 text-accent font-semibold">
                                    <span>{req.req_id}</span>
                                    <span className="text-[10px] text-text-muted truncate max-w-[120px] font-normal">({req.title})</span>
                                  </div>

                                  <span className="text-text-muted font-bold">──▶</span>

                                  {/* 2. Source Symbols */}
                                  <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-cyan-500/30 bg-cyan-950/30 text-cyan-300">
                                    <span className="text-text-muted text-[10px]">Symbol:</span>
                                    {chain.symbols.length > 0 ? (
                                      <span className="font-semibold">{chain.symbols[0].name}</span>
                                    ) : (
                                      <span className="text-text-muted italic">AST unlinked</span>
                                    )}
                                    {chain.symbols[0]?.path && (
                                      <span className="text-[10px] text-text-muted">({chain.symbols[0].path}{chain.symbols[0].line ? `:${chain.symbols[0].line}` : ''})</span>
                                    )}
                                  </div>

                                  <span className="text-text-muted font-bold">──▶</span>

                                  {/* 3. Tests */}
                                  <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-indigo-500/30 bg-indigo-950/30 text-indigo-300">
                                    <span className="text-text-muted text-[10px]">Pytest:</span>
                                    {chain.tests.length > 0 ? (
                                      <span className="font-semibold">{chain.tests[0].name}</span>
                                    ) : (
                                      <span className="text-text-muted italic">no test</span>
                                    )}
                                  </div>

                                  <span className="text-text-muted font-bold">──▶</span>

                                  {/* 4. Evidence / Assertion */}
                                  <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-teal-500/30 bg-teal-950/30 text-teal-300">
                                    <span className="text-text-muted text-[10px]">Proof:</span>
                                    {chain.quotes.length > 0 ? (
                                      <code className="text-[11px] truncate max-w-[200px]">{chain.quotes[0]}</code>
                                    ) : (
                                      <span className="text-text-muted italic">no assertion quote</span>
                                    )}
                                  </div>

                                  <span className="text-text-muted font-bold">──▶</span>

                                  {/* 5. Verdict */}
                                  <div className={`px-2.5 py-1 rounded-md font-semibold text-xs border ${
                                    req.status === 'Verified'
                                      ? 'bg-emerald-950/40 border-emerald-500/40 text-emerald-400'
                                      : req.status === 'Failed'
                                      ? 'bg-rose-950/40 border-rose-500/40 text-rose-400'
                                      : 'bg-purple-950/40 border-purple-500/40 text-purple-400'
                                  }`}>
                                    Verdict: {req.status}
                                  </div>
                                </div>
                              </div>

                              {/* Explanation */}
                              <div className="space-y-1">
                                <div className="text-[10px] font-mono text-text-muted uppercase tracking-wider font-semibold">
                                  Forensic Analysis
                                </div>
                                <p className="text-xs text-text-dim leading-relaxed">{req.explanation}</p>
                              </div>

                              {/* Conditions */}
                              {req.conditions.length > 0 && (
                                <div className="space-y-1.5">
                                  <p className="text-[10px] font-mono text-text-muted uppercase tracking-wider font-semibold">
                                    Acceptance Conditions ({req.conditions.length})
                                  </p>
                                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                    {req.conditions.map((c) => (
                                      <div key={c.condition_id} className="p-2.5 rounded bg-surface/40 border border-line flex items-center justify-between gap-2 text-xs font-mono">
                                        <div className="flex items-center gap-2 min-w-0">
                                          <ConditionStatusDot status={c.status} showLabel={false} />
                                          <span className="font-semibold text-accent">{c.condition_id}</span>
                                          {c.explanation && (
                                            <span className="text-text-muted truncate text-[11px] font-sans" title={c.explanation}>
                                              {c.explanation}
                                            </span>
                                          )}
                                        </div>
                                        <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                                          c.status === 'PASSED'
                                            ? 'text-emerald-400 bg-emerald-950/60'
                                            : c.status === 'FAILED'
                                            ? 'text-rose-400 bg-rose-950/60'
                                            : 'text-purple-400 bg-purple-950/60'
                                        }`}>
                                          {c.status}
                                        </span>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}

                              {/* Action to open full drawer */}
                              <div className="flex items-center justify-between pt-1">
                                <button
                                  type="button"
                                  onClick={() => setSelectedReq(req)}
                                  className="btn-primary font-mono text-[11px] py-1.5 px-4 flex items-center gap-1.5 shadow-sm"
                                >
                                  Open Full Forensic Dossier →
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setExpandedReqId(null)}
                                  className="text-text-muted hover:text-text text-xs font-mono"
                                >
                                  Collapse ▲
                                </button>
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    )
                  })}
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
            <div className="p-2.5 rounded-lg bg-surface border border-line-subtle font-tech text-xs text-text-muted flex items-center gap-2">
              <span className="text-text-dim font-semibold">Termination:</span>
              <span className="text-accent">{report.investigation_termination_reason}</span>
            </div>
            )}
          </section>
        )}

        {/* 7. Test Results Suite */}
        {test_results.items.length > 0 && (
          <>
            <TestResultsPanel testResults={test_results} />
            <MutationTestingPanel
              mutationData={mutationData}
              mutationLoading={mutationLoading}
              mutationError={mutationError}
              onRun={handleRunMutation}
              expanded={mutationExpanded}
              onToggle={() => setMutationExpanded((v) => !v)}
            />
          </>
        )}

        {/* Mutation Testing (shown even if no test results) */}
        {test_results.items.length === 0 && (
          <MutationTestingPanel
            mutationData={mutationData}
            mutationLoading={mutationLoading}
            mutationError={mutationError}
            onRun={handleRunMutation}
            expanded={mutationExpanded}
            onToggle={() => setMutationExpanded((v) => !v)}
          />
        )}

        {/* 8. Known Limitations */}
        {report.limitations.length > 0 && (
          <div className="card p-4 sm:p-5 bg-surface-panel border-line space-y-2">
            <p className="section-label">Sandbox Limitations</p>
            <ul className="space-y-1.5 font-tech text-xs text-text-muted">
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

        {/* 10. Next Steps & Actions Bar */}
        <div className="card p-5 bg-surface-panel/80 border-line space-y-3">
          <span className="section-label">Next Steps &amp; Navigation</span>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-1">
            <div className="flex flex-wrap items-center gap-3">
              <Link
                to="/verify"
                className="btn-primary text-xs font-mono py-2 px-4"
              >
                Verify Another Repository →
              </Link>
              <Link
                to="/demo"
                className="btn-secondary text-xs font-mono py-2 px-4"
              >
                Try orders_api Demo
              </Link>
              <Link
                to="/history"
                className="btn-secondary text-xs font-mono py-2 px-4"
              >
                View Run History
              </Link>
            </div>
            <div className="flex items-center gap-4 text-xs font-mono text-text-muted">
              <Link to="/docs#verdicts" className="hover:text-accent transition-colors">
                Verdict Rules →
              </Link>
              <Link to="/docs#security" className="hover:text-accent transition-colors">
                Sandbox Security →
              </Link>
            </div>
          </div>
        </div>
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
        return <span className="text-verified-soft font-tech font-bold">PASSED</span>
      case 'failed':
        return <span className="text-failed-soft font-tech font-bold">FAILED</span>
      case 'error':
        return <span className="text-failed-soft font-tech font-bold">ERROR</span>
      case 'skipped':
        return <span className="text-text-muted font-tech font-medium">SKIPPED</span>
      default:
        return <span className="text-text-muted font-tech font-medium">{outcome.toUpperCase()}</span>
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
          <div className="flex items-center gap-2 text-xs font-tech">
            <span className="text-verified-soft font-semibold">{testResults.passed} passed</span>
            {testResults.failed > 0 && <span className="text-failed-soft font-semibold">{testResults.failed} failed</span>}
            {testResults.errors > 0 && <span className="text-failed-soft font-semibold">{testResults.errors} errors</span>}
            {testResults.skipped > 0 && <span className="text-text-muted">{testResults.skipped} skipped</span>}
          </div>
        </div>
        <span className="text-text-muted text-xs font-tech">{expanded ? '▲ Hide' : '▼ View Suite'}</span>
      </button>

      {expanded && (
        <div id="test-results-body" className="border-t border-line divide-y divide-line-subtle max-h-96 overflow-y-auto">
          {testResults.collection_errors.length > 0 && (
            <div className="px-6 py-3 space-y-1 border-b border-line-subtle">
              <p className="section-label">Collection errors</p>
              {testResults.collection_errors.map((e, i) => (
                <pre key={i} className="text-xs text-text-dim font-tech whitespace-pre-wrap">{e}</pre>
              ))}
            </div>
          )}

          {testResults.items.map((item, i) => (
            <div key={i} className="px-4 sm:px-6 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-1 text-xs font-tech hover:bg-surface-lift/50">
              <div className="flex items-center gap-3 min-w-0 flex-1">
                <span className="w-16 flex-shrink-0">{outcomeBadge(item.outcome)}</span>
                <span className="text-text-dim truncate font-medium" title={item.nodeid}>
                  {item.nodeid}
                </span>
              </div>

              <div className="flex items-center gap-3 flex-shrink-0 text-text-muted">
                {item.is_assertion_failure && item.failing_line != null && (
                  <span className="text-failed-soft font-semibold">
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

function MutationTestingPanel({
  mutationData,
  mutationLoading,
  mutationError,
  onRun,
  expanded,
  onToggle,
}: {
  mutationData: MutationRunSummary | null
  mutationLoading: boolean
  mutationError: string | null
  onRun: () => void
  expanded: boolean
  onToggle: () => void
}) {
  const outcomeBadge = (outcome: string) => {
    switch (outcome) {
      case 'killed':
        return <span className="text-verified-soft font-tech font-bold">KILLED</span>
      case 'survived':
        return <span className="text-failed-soft font-tech font-bold">SURVIVED</span>
      case 'timeout':
        return <span className="text-warning font-tech font-bold">TIMEOUT</span>
      case 'error':
        return <span className="text-text-muted font-tech font-bold">ERROR</span>
      case 'invalid':
        return <span className="text-text-muted font-tech font-medium">INVALID</span>
      default:
        return <span className="text-text-muted font-tech font-medium">{outcome.toUpperCase()}</span>
    }
  }

  return (
    <div className="card overflow-hidden bg-surface-panel border-line">
      <button
        className="w-full flex items-center justify-between px-4 sm:px-6 py-4 hover:bg-surface-lift transition-colors"
        onClick={onToggle}
        aria-expanded={expanded}
        aria-controls="mutation-results-body"
      >
        <div className="flex items-center gap-3">
          <p className="text-sm font-semibold text-text">Mutation Testing</p>
          {mutationData && (
            <div className="flex items-center gap-2 text-xs font-tech">
              <span className="text-text">Score: {mutationData.mutation_score.toFixed(1)}%</span>
              <span className="text-verified-soft font-semibold">{mutationData.killed_count} killed</span>
              {mutationData.survived_count > 0 && <span className="text-failed-soft font-semibold">{mutationData.survived_count} survived</span>}
              {mutationData.timeout_count > 0 && <span className="text-warning">{mutationData.timeout_count} timeout</span>}
              {mutationData.error_count > 0 && <span className="text-text-muted">{mutationData.error_count} error</span>}
              {mutationData.invalid_count > 0 && <span className="text-text-muted">{mutationData.invalid_count} invalid</span>}
            </div>
          )}
        </div>
        <span className="text-text-muted text-xs font-tech">{expanded ? '▲ Hide' : '▼ View'}</span>
      </button>

      {expanded && (
        <div id="mutation-results-body" className="border-t border-line">
          <div className="px-4 sm:px-6 py-4 flex items-center justify-between">
            <p className="text-xs text-text-dim">AST-based mutation testing • Docker-isolated sandbox • Separate from requirement verdicts</p>
            <button
              className="btn btn-secondary text-xs px-3 py-1.5"
              onClick={onRun}
              disabled={mutationLoading}
            >
              {mutationLoading ? 'Running...' : mutationData ? 'Re-run Mutation Testing' : 'Run Mutation Testing'}
            </button>
          </div>

          {mutationError && (
            <div className="px-4 sm:px-6 pb-4">
              <p className="text-xs text-failed-soft font-tech">{mutationError}</p>
            </div>
          )}

          {mutationData && (
            <div className="border-t border-line divide-y divide-line-subtle max-h-96 overflow-y-auto">
              <div className="px-4 sm:px-6 py-3 flex items-center justify-between text-xs font-tech bg-surface-lift/30">
                <span className="text-text">Total: {mutationData.total_mutants} mutants across {mutationData.files_analyzed} files</span>
                <span className="text-text">Mode: {mutationData.execution_mode}</span>
              </div>
              {Object.entries(mutationData.by_file).map(([filePath, fileResult]) => (
                <div key={filePath}>
                  <div className="px-4 sm:px-6 py-2 bg-surface-lift/20 border-b border-line-subtle">
                    <p className="text-xs font-tech text-text-dim">{filePath} — {fileResult.total_mutants} mutants, score {fileResult.mutation_score.toFixed(1)}%</p>
                  </div>
                  {fileResult.mutants.map((record: MutantRecord, i: number) => (
                    <div key={i} className="px-4 sm:px-6 py-2 flex flex-col gap-1 text-xs font-tech hover:bg-surface-lift/50">
                      <div className="flex items-center justify-between gap-3">
                        <div className="flex items-center gap-3 min-w-0 flex-1">
                          <span className="w-16 flex-shrink-0">{outcomeBadge(record.outcome)}</span>
                          <span className="text-text-dim truncate">{record.mutant.operator.replace(/_/g, ' ')}</span>
                          <span className="text-text-muted">L{record.mutant.start_line}</span>
                        </div>
                        <span className="text-text-muted flex-shrink-0">{record.mutant.original_code} → {record.mutant.mutated_code}</span>
                      </div>
                      {record.killing_tests.length > 0 && (
                        <div className="pl-19 text-text-muted">
                          Killed by: {record.killing_tests.join(', ')}
                        </div>
                      )}
                      {record.raw_error && (
                        <div className="pl-19 text-text-muted truncate" title={record.raw_error}>
                          {record.error_code}: {record.raw_error}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}