import { useEffect, useState, useMemo } from 'react'
import { listJobs } from '../api/client'
import type { JobHistoryItem } from '../types/api'
import { Link, useNavigate } from '../router'
import { SkeletonTableRow } from '../components/ui/Skeleton'
import { useToast } from '../components/ui/Toast'

export function HistoryPage() {
  const navigate = useNavigate()
  const toast = useToast()
  const [jobs, setJobs] = useState<JobHistoryItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filterType, setFilterType] = useState<'all' | 'bundled' | 'upload' | 'failed'>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedForCompare, setSelectedForCompare] = useState<string[]>([])
  const [showCompareModal, setShowCompareModal] = useState(false)

  const fetchHistory = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await listJobs(100)
      setJobs(data)
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'detail' in err
          ? String(err.detail)
          : 'Unable to retrieve verification run history.'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchHistory()
  }, [])

  const filteredJobs = useMemo(() => {
    return jobs.filter((job) => {
      // Type filter
      if (filterType === 'bundled' && job.job_source !== 'bundled_example') return false
      if (filterType === 'upload' && job.job_source === 'bundled_example') return false
      if (filterType === 'failed' && (job.summary?.failed_count ?? 0) === 0) return false

      // Search filter
      if (searchQuery.trim()) {
        const query = searchQuery.toLowerCase().trim()
        const matchesId = job.job_id.toLowerCase().includes(query)
        const matchesMode = job.exec_mode.toLowerCase().includes(query)
        const matchesSource = job.job_source.toLowerCase().includes(query)
        if (!matchesId && !matchesMode && !matchesSource) return false
      }

      return true
    })
  }, [jobs, filterType, searchQuery])

  const toggleSelectForCompare = (jobId: string) => {
    setSelectedForCompare((prev) => {
      if (prev.includes(jobId)) {
        return prev.filter((id) => id !== jobId)
      }
      if (prev.length >= 2) {
        toast.info('You can compare at most two runs simultaneously.')
        return [prev[1], jobId]
      }
      return [...prev, jobId]
    })
  }

  const handleCopyJobId = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation()
    try {
      await navigator.clipboard.writeText(id)
      toast.success(`Copied Job ID ${id.slice(0, 8)} to clipboard`)
    } catch {
      toast.error('Failed to copy Job ID')
    }
  }

  const runA = jobs.find((j) => j.job_id === selectedForCompare[0])
  const runB = jobs.find((j) => j.job_id === selectedForCompare[1])

  useEffect(() => {
    if (!showCompareModal) return
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setShowCompareModal(false)
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [showCompareModal])

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
      {/* Header */}
      <div className="border-b border-line pb-6 flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-0.5 rounded text-[10px] font-mono font-semibold bg-accent/15 border border-accent/30 text-accent uppercase tracking-wider">
              Audit Trail
            </span>
            <span className="text-xs font-mono text-text-muted">Persisted Engine Runs</span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-display font-bold text-text tracking-tight">
            Verification Run History
          </h1>
          <p className="text-text-dim text-sm max-w-2xl font-sans">
            Audit previous verification runs, inspect pass/fail statistics, reopen interactive reports, or select any two runs to compare deltas side-by-side.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={fetchHistory}
            disabled={loading}
            className="flex items-center gap-2 px-3.5 py-2 rounded-lg border border-line bg-surface hover:bg-surface-lift text-xs font-mono text-text hover:text-white transition-colors disabled:opacity-50"
            title="Refresh history"
          >
            <svg
              className={`w-3.5 h-3.5 text-accent ${loading ? 'animate-spin' : ''}`}
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            <span>{loading ? 'Refreshing...' : 'Refresh Runs'}</span>
          </button>
          <Link
            to="/verify"
            className="px-4 py-2 rounded-lg bg-accent text-ink font-mono font-semibold text-xs hover:bg-accent-hover transition-colors shadow-lg shadow-accent/10"
          >
            + New Verification
          </Link>
        </div>
      </div>

      {/* Control Bar: Filters & Search */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-4">
        {/* Filter Buttons */}
        <div className="flex items-center gap-1.5 p-1 rounded-lg bg-surface-panel/80 border border-line">
          {(
            [
              { key: 'all', label: 'All Runs' },
              { key: 'bundled', label: 'Demo Fixtures' },
              { key: 'upload', label: 'User Uploads' },
              { key: 'failed', label: 'With Failures' },
            ] as const
          ).map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setFilterType(item.key)}
              className={`px-3 py-1.5 rounded-md text-xs font-mono transition-all ${
                filterType === item.key
                  ? 'bg-surface-lift text-accent font-semibold shadow-sm'
                  : 'text-text-muted hover:text-text'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        {/* Search Input */}
        <div className="relative max-w-xs w-full">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by Job ID or mode..."
            className="w-full pl-9 pr-3 py-1.5 rounded-lg border border-line bg-surface-panel/90 text-xs font-mono text-text placeholder-text-muted focus:outline-none focus:border-accent"
          />
          <svg
            className="w-4 h-4 text-text-muted absolute left-3 top-2 pointer-events-none"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
        </div>
      </div>

      {/* Error state */}
      {error && (
        <div className="p-4 rounded-lg bg-failed/10 border border-failed/30 text-failed text-xs font-mono flex items-center justify-between">
          <div className="flex items-center gap-2">
            <svg className="w-4 h-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
            </svg>
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={fetchHistory}
            className="underline hover:text-white"
          >
            Retry
          </button>
        </div>
      )}

      {/* Table Card */}
      <div className="rounded-xl border border-line bg-surface-panel/90 overflow-hidden shadow-2xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs font-mono">
            <thead>
              <tr className="border-b border-line bg-surface/80 text-text-muted">
                <th className="py-3 px-4 w-12 text-center" title="Select two runs to compare">
                  Compare
                </th>
                <th className="py-3 px-4 font-semibold">Job ID</th>
                <th className="py-3 px-4 font-semibold">Date & Time</th>
                <th className="py-3 px-4 font-semibold">Source</th>
                <th className="py-3 px-4 font-semibold">Sandbox</th>
                <th className="py-3 px-4 font-semibold">Verdicts</th>
                <th className="py-3 px-4 font-semibold">Tests</th>
                <th className="py-3 px-4 font-semibold">Duration</th>
                <th className="py-3 px-4 text-right font-semibold">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {loading && jobs.length === 0 ? (
                <>
                  <SkeletonTableRow />
                  <SkeletonTableRow />
                  <SkeletonTableRow />
                  <SkeletonTableRow />
                  <SkeletonTableRow />
                </>
              ) : filteredJobs.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-12 text-center text-text-muted">
                    <div className="max-w-xs mx-auto space-y-2">
                      <p className="text-sm font-sans text-text-dim">No matching verification runs found</p>
                      <p className="text-xs">
                        {searchQuery
                          ? 'Try clearing your search query or verdict filters.'
                          : 'Submit a project on the Verify page or run the demo to generate verification jobs.'}
                      </p>
                    </div>
                  </td>
                </tr>
              ) : (
                filteredJobs.map((job) => {
                  const isSelected = selectedForCompare.includes(job.job_id)
                  const summary = job.summary
                  const isBundled = job.job_source === 'bundled_example'

                  return (
                    <tr
                      key={job.job_id}
                      onClick={() => navigate(`/results/${job.job_id}`)}
                      className={`cursor-pointer transition-colors hover:bg-surface-lift/70 ${
                        isSelected ? 'bg-accent/5' : ''
                      }`}
                    >
                      {/* Compare Checkbox */}
                      <td
                        className="py-3 px-4 text-center"
                        onClick={(e) => {
                          e.stopPropagation()
                          toggleSelectForCompare(job.job_id)
                        }}
                      >
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => {}}
                          className="rounded border-line bg-surface text-accent focus:ring-0 cursor-pointer"
                          aria-label={`Select ${job.job_id} for comparison`}
                        />
                      </td>

                      {/* Job ID */}
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-text group-hover:text-accent">
                            {job.job_id.slice(0, 8)}…
                          </span>
                          <button
                            type="button"
                            onClick={(e) => handleCopyJobId(job.job_id, e)}
                            className="text-text-muted hover:text-accent p-0.5 rounded transition-colors"
                            title="Copy full Job ID"
                            aria-label="Copy Job ID"
                          >
                            <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                            </svg>
                          </button>
                        </div>
                      </td>

                      {/* Timestamp */}
                      <td className="py-3 px-4 text-text-dim whitespace-nowrap">
                        {job.created_at
                          ? new Date(job.created_at).toLocaleString(undefined, {
                              month: 'short',
                              day: 'numeric',
                              hour: '2-digit',
                              minute: '2-digit',
                            })
                          : '—'}
                      </td>

                      {/* Source */}
                      <td className="py-3 px-4 whitespace-nowrap">
                        {isBundled ? (
                          <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-accent/15 border border-accent/30 text-accent">
                            Demo Fixture
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-indigo-500/15 border border-indigo-500/30 text-indigo-300">
                            User Upload
                          </span>
                        )}
                      </td>

                      {/* Execution Mode */}
                      <td className="py-3 px-4 whitespace-nowrap">
                        <span className="px-2 py-0.5 rounded text-[10px] uppercase font-mono bg-slate-800 border border-slate-700 text-slate-300">
                          {job.exec_mode}
                        </span>
                      </td>

                      {/* Verdict Breakdown */}
                      <td className="py-3 px-4 whitespace-nowrap">
                        {summary ? (
                          <div className="flex items-center gap-1.5">
                            <span
                              className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-950/60 border border-emerald-500/30 text-emerald-400"
                              title={`${summary.verified_count} Verified`}
                            >
                              {summary.verified_count}✓
                            </span>
                            {summary.failed_count > 0 && (
                              <span
                                className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-rose-950/60 border border-rose-500/30 text-rose-400"
                                title={`${summary.failed_count} Failed`}
                              >
                                {summary.failed_count}✗
                              </span>
                            )}
                            {summary.unverified_count > 0 && (
                              <span
                                className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-purple-950/60 border border-purple-500/30 text-purple-400"
                                title={`${summary.unverified_count} Unverified`}
                              >
                                {summary.unverified_count}?
                              </span>
                            )}
                          </div>
                        ) : (
                          <span className="text-text-muted">—</span>
                        )}
                      </td>

                      {/* Test Summary */}
                      <td className="py-3 px-4 whitespace-nowrap text-text-dim">
                        {summary ? (
                          <span>
                            {summary.tests_passed}/{summary.total_tests} passed
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>

                      {/* Duration */}
                      <td className="py-3 px-4 whitespace-nowrap text-text-muted">
                        {job.duration !== null && job.duration !== undefined
                          ? `${job.duration.toFixed(2)}s`
                          : '—'}
                      </td>

                      {/* Action */}
                      <td className="py-3 px-4 text-right whitespace-nowrap">
                        <Link
                          to={`/results/${job.job_id}`}
                          onClick={(e) => e.stopPropagation()}
                          className="px-2.5 py-1 rounded border border-line bg-surface hover:bg-surface-lift text-[11px] text-accent hover:text-white transition-colors"
                        >
                          View Report →
                        </Link>
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Floating Comparison Tray */}
      {selectedForCompare.length > 0 && (
        <div className="fixed bottom-6 inset-x-0 z-40 max-w-xl mx-auto px-4 pointer-events-none">
          <div className="pointer-events-auto flex items-center justify-between p-3.5 rounded-xl border border-accent/40 bg-slate-900/95 shadow-2xl backdrop-blur-md">
            <div className="flex items-center gap-3">
              <span className="w-2.5 h-2.5 rounded-full bg-accent animate-ping" />
              <div className="text-xs font-mono text-text">
                <span className="font-semibold text-accent">{selectedForCompare.length}</span> of 2 runs selected for comparison
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setSelectedForCompare([])}
                className="px-2.5 py-1 text-xs font-mono text-text-muted hover:text-text transition-colors"
              >
                Clear
              </button>
              <button
                type="button"
                disabled={selectedForCompare.length < 2}
                onClick={() => setShowCompareModal(true)}
                className="px-3.5 py-1 rounded-md bg-accent text-ink font-mono font-semibold text-xs hover:bg-accent-hover transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
              >
                Compare Runs Side-by-Side
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Side-by-Side Comparison Modal */}
      {showCompareModal && runA && runB && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="compare-modal-title"
          onClick={() => setShowCompareModal(false)}
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-ink/80 backdrop-blur-sm animate-in fade-in duration-200"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="max-w-4xl w-full max-h-[90vh] overflow-y-auto rounded-2xl border border-line bg-surface-panel p-6 shadow-2xl space-y-6"
          >
            <div className="flex items-center justify-between border-b border-line pb-4">
              <div>
                <h3 id="compare-modal-title" className="text-xl font-display font-bold text-text">Side-by-Side Run Comparison</h3>
                <p className="text-xs font-mono text-text-muted">Comparing verification delta between two selected jobs</p>
              </div>
              <button
                type="button"
                onClick={() => setShowCompareModal(false)}
                className="text-text-muted hover:text-text p-1.5 rounded-lg border border-line hover:bg-surface"
                aria-label="Close comparison modal"
              >
                ✕
              </button>
            </div>

            {/* Comparison Grid */}
            <div className="grid grid-cols-2 gap-4 text-xs font-mono">
              {/* Run A Column */}
              <div className="p-4 rounded-xl border border-line bg-surface/60 space-y-4">
                <div className="flex items-center justify-between">
                  <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-accent/15 text-accent border border-accent/30">
                    Run A
                  </span>
                  <Link
                    to={`/results/${runA.job_id}`}
                    className="text-accent underline text-[11px]"
                  >
                    Open Report →
                  </Link>
                </div>
                <div>
                  <div className="text-text-muted text-[10px] uppercase">Job ID</div>
                  <div className="text-text font-bold truncate">{runA.job_id}</div>
                </div>
                <div className="grid grid-cols-2 gap-2 pt-2 border-t border-line/60">
                  <div>
                    <span className="text-text-muted text-[10px]">Source:</span>
                    <div className="text-text">{runA.job_source}</div>
                  </div>
                  <div>
                    <span className="text-text-muted text-[10px]">Mode:</span>
                    <div className="text-text uppercase">{runA.exec_mode}</div>
                  </div>
                  <div>
                    <span className="text-text-muted text-[10px]">Date:</span>
                    <div className="text-text truncate">{new Date(runA.created_at).toLocaleString()}</div>
                  </div>
                  <div>
                    <span className="text-text-muted text-[10px]">Duration:</span>
                    <div className="text-text">{runA.duration ? `${runA.duration.toFixed(2)}s` : '—'}</div>
                  </div>
                </div>

                {/* Metrics */}
                <div className="pt-2 border-t border-line/60 space-y-1.5">
                  <div className="text-text-muted text-[10px] uppercase font-semibold">Verification Metrics</div>
                  <div className="flex justify-between">
                    <span className="text-text-dim">Total Requirements:</span>
                    <span className="text-text font-bold">{runA.summary?.total_requirements ?? '—'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-emerald-400">Verified:</span>
                    <span className="text-emerald-400 font-bold">{runA.summary?.verified_count ?? 0}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-rose-400">Failed:</span>
                    <span className="text-rose-400 font-bold">{runA.summary?.failed_count ?? 0}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-purple-400">Unverified:</span>
                    <span className="text-purple-400 font-bold">{runA.summary?.unverified_count ?? 0}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-text-dim">Tests Passed:</span>
                    <span className="text-text">{runA.summary ? `${runA.summary.tests_passed}/${runA.summary.total_tests}` : '—'}</span>
                  </div>
                </div>
              </div>

              {/* Run B Column */}
              <div className="p-4 rounded-xl border border-line bg-surface/60 space-y-4">
                <div className="flex items-center justify-between">
                  <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-accent/15 text-accent border border-accent/30">
                    Run B
                  </span>
                  <Link
                    to={`/results/${runB.job_id}`}
                    className="text-accent underline text-[11px]"
                  >
                    Open Report →
                  </Link>
                </div>
                <div>
                  <div className="text-text-muted text-[10px] uppercase">Job ID</div>
                  <div className="text-text font-bold truncate">{runB.job_id}</div>
                </div>
                <div className="grid grid-cols-2 gap-2 pt-2 border-t border-line/60">
                  <div>
                    <span className="text-text-muted text-[10px]">Source:</span>
                    <div className="text-text">{runB.job_source}</div>
                  </div>
                  <div>
                    <span className="text-text-muted text-[10px]">Mode:</span>
                    <div className="text-text uppercase">{runB.exec_mode}</div>
                  </div>
                  <div>
                    <span className="text-text-muted text-[10px]">Date:</span>
                    <div className="text-text truncate">{new Date(runB.created_at).toLocaleString()}</div>
                  </div>
                  <div>
                    <span className="text-text-muted text-[10px]">Duration:</span>
                    <div className="text-text">{runB.duration ? `${runB.duration.toFixed(2)}s` : '—'}</div>
                  </div>
                </div>

                {/* Metrics */}
                <div className="pt-2 border-t border-line/60 space-y-1.5">
                  <div className="text-text-muted text-[10px] uppercase font-semibold">Verification Metrics</div>
                  <div className="flex justify-between">
                    <span className="text-text-dim">Total Requirements:</span>
                    <span className="text-text font-bold">{runB.summary?.total_requirements ?? '—'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-emerald-400">Verified:</span>
                    <span className="text-emerald-400 font-bold">{runB.summary?.verified_count ?? 0}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-rose-400">Failed:</span>
                    <span className="text-rose-400 font-bold">{runB.summary?.failed_count ?? 0}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-purple-400">Unverified:</span>
                    <span className="text-purple-400 font-bold">{runB.summary?.unverified_count ?? 0}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-text-dim">Tests Passed:</span>
                    <span className="text-text">{runB.summary ? `${runB.summary.tests_passed}/${runB.summary.total_tests}` : '—'}</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Delta Summary */}
            <div className="p-4 rounded-xl border border-line bg-surface-panel space-y-2 text-xs font-mono">
              <div className="font-semibold text-text uppercase text-[11px] tracking-wider text-accent">
                Delta Analysis (Run B vs Run A)
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
                <div className="p-2.5 rounded bg-surface/50 border border-line">
                  <span className="text-text-muted text-[10px]">Verified Delta</span>
                  <div className={`text-base font-bold ${
                    (runB.summary?.verified_count ?? 0) >= (runA.summary?.verified_count ?? 0)
                      ? 'text-emerald-400'
                      : 'text-rose-400'
                  }`}>
                    {(runB.summary?.verified_count ?? 0) - (runA.summary?.verified_count ?? 0) > 0 ? '+' : ''}
                    {(runB.summary?.verified_count ?? 0) - (runA.summary?.verified_count ?? 0)}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-surface/50 border border-line">
                  <span className="text-text-muted text-[10px]">Failures Delta</span>
                  <div className={`text-base font-bold ${
                    (runB.summary?.failed_count ?? 0) <= (runA.summary?.failed_count ?? 0)
                      ? 'text-emerald-400'
                      : 'text-rose-400'
                  }`}>
                    {(runB.summary?.failed_count ?? 0) - (runA.summary?.failed_count ?? 0) > 0 ? '+' : ''}
                    {(runB.summary?.failed_count ?? 0) - (runA.summary?.failed_count ?? 0)}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-surface/50 border border-line">
                  <span className="text-text-muted text-[10px]">Tests Delta</span>
                  <div className="text-base font-bold text-text">
                    {(runB.summary?.total_tests ?? 0) - (runA.summary?.total_tests ?? 0) > 0 ? '+' : ''}
                    {(runB.summary?.total_tests ?? 0) - (runA.summary?.total_tests ?? 0)}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-surface/50 border border-line">
                  <span className="text-text-muted text-[10px]">Duration Delta</span>
                  <div className="text-base font-bold text-text">
                    {runA.duration && runB.duration
                      ? `${(runB.duration - runA.duration > 0 ? '+' : '')}${(runB.duration - runA.duration).toFixed(2)}s`
                      : '—'}
                  </div>
                </div>
              </div>
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setShowCompareModal(false)}
                className="px-4 py-2 rounded-lg bg-surface hover:bg-surface-lift border border-line text-xs font-mono text-text transition-colors"
              >
                Close Comparison
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

