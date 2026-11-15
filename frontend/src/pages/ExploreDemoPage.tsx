import { useState } from 'react'
import { createExampleJob, cancelJob } from '../api/client'
import { StageProgress } from '../components/ui/StageProgress'
import { useJobPoller } from '../hooks/useJobPoller'
import { ResultsPage } from './ResultsPage'
import { Link, useNavigate } from '../router'

export function ExploreDemoPage() {
  const navigate = useNavigate()
  const [activeJobId, setActiveJobId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const { status, error: pollerError } = useJobPoller(activeJobId ?? '')

  const handleRunExample = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await createExampleJob()
      setActiveJobId(res.job_id)
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'detail' in err
          ? String(err.detail)
          : 'Failed to start bundled benchmark run'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  const handleReset = async () => {
    if (activeJobId && !isCompleted && !isFailed) {
      try {
        await cancelJob(activeJobId)
      } catch {
        // Non-fatal
      }
    }
    setActiveJobId(null)
    setError(null)
  }

  const isCompleted = status?.stage === 'completed'
  const isFailed = status?.stage === 'failed'

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-10">
      {/* Page Header */}
      <div className="border-b border-line pb-6 flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-0.5 rounded text-[10px] font-mono font-semibold bg-accent/15 border border-accent/30 text-accent uppercase tracking-wider">
              Bundled Demo
            </span>
            <span className="text-xs font-mono text-text-muted">No files needed · runs in one click</span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-display font-bold text-text tracking-tight">
            orders_api Verification Demo
          </h1>
          <p className="text-text-dim text-sm max-w-2xl font-sans">
            A real FastAPI service with 6 requirements and 5 tests, including an intentional defect: <code className="text-failed font-mono">REQ-002</code> fails because unpaid orders can be shipped without an authorization check. Click <strong className="text-text">Run Verification</strong> below to see how SpecTrail detects and reports it.
          </p>
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-3">
          {activeJobId && isCompleted ? (
            <button
              onClick={handleReset}
              className="px-4 py-2 rounded-lg border border-line bg-surface hover:bg-surface-lift text-xs font-mono text-text-dim hover:text-white transition-colors"
            >
              ← Restart Demo
            </button>
          ) : (
            <button
              id="run-demo-btn"
              onClick={handleRunExample}
              disabled={loading || Boolean(activeJobId && !isCompleted && !isFailed)}
              className="btn-primary px-5 py-2.5 font-mono text-xs font-semibold flex items-center gap-2"
            >
              {loading ? (
                <>
                  <svg className="animate-spin h-3.5 w-3.5 text-ink" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                  </svg>
                  <span>Launching…</span>
                </>
              ) : (
                <>
                  <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor">
                    <path d="M4 2.5l9 5.5-9 5.5V2.5z" />
                  </svg>
                  <span>{activeJobId ? 'Re-run Benchmark' : 'Run orders_api Verification'}</span>
                </>
              )}
            </button>
          )}

          <Link
            to="/verify"
            className="hidden sm:inline-flex px-4 py-2 rounded-lg border border-line bg-surface hover:bg-surface-lift text-xs font-mono text-text-dim hover:text-white transition-colors"
          >
            Upload Custom Repo →
          </Link>
        </div>
      </div>

      {error && (
        <div className="card p-4 bg-failed-bg border border-failed-border text-xs font-mono text-failed">
          Failed to start benchmark: {error}
        </div>
      )}

      {/* ───── State 1: Active Polling Execution ───── */}
      {activeJobId && !isCompleted && !isFailed && (
        <div className="card p-8 bg-surface-panel/90 border-line-bright space-y-6 max-w-3xl mx-auto shadow-xl">
          <div className="flex items-center justify-between border-b border-line pb-4">
            <div className="flex items-center gap-3">
              <span className="w-2.5 h-2.5 rounded-full bg-accent animate-ping" />
              <div>
                <h2 className="text-base font-display font-bold text-text">
                  Executing Forensic Pipeline…
                </h2>
                <p className="text-xs font-mono text-text-muted">
                  Job: <code className="text-accent">{activeJobId.slice(0, 8)}</code>
                </p>
              </div>
            </div>
            <button
              onClick={() => navigate(`/results/${activeJobId}`)}
              className="text-xs font-mono text-accent hover:underline"
            >
              Open Direct View →
            </button>
          </div>

          <StageProgress
            stage={status?.stage ?? 'running_tests'}
            progress={status?.progress ?? 0.5}
            error={status?.error}
            onCancel={handleReset}
          />
        </div>
      )}

      {/* ───── State 2: Pipeline Failed ───── */}
      {activeJobId && isFailed && (
        <div className="card p-6 bg-surface-panel border-failed-border space-y-4 max-w-2xl mx-auto text-center">
          <div className="w-10 h-10 rounded-full bg-failed/10 border border-failed/30 flex items-center justify-center mx-auto text-failed">
            !
          </div>
          <h2 className="text-lg font-display font-bold text-text">Benchmark Run Failed</h2>
          <p className="text-xs font-mono text-failed">
            {status?.error || pollerError?.detail || 'An unexpected error occurred during execution.'}
          </p>
          <button
            onClick={handleReset}
            className="btn-primary px-4 py-2 font-mono text-xs font-semibold mx-auto"
          >
            Retry Benchmark
          </button>
        </div>
      )}

      {/* ───── State 3: Benchmark Results Completed ───── */}
      {activeJobId && isCompleted && (
        <div className="space-y-6">
          <div className="flex items-center justify-between px-2 text-xs font-mono text-text-muted">
            <span className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-verified" />
              <span>Viewing Live Benchmark Run: <code className="text-accent">{activeJobId.slice(0, 8)}</code></span>
            </span>
            <Link to={`/results/${activeJobId}`} className="text-accent hover:underline">
              Permanent Report Link ↗
            </Link>
          </div>
          <div className="border border-line rounded-xl overflow-hidden bg-surface-panel/40">
            <ResultsPage jobId={activeJobId} onReset={handleReset} />
          </div>
        </div>
      )}

      {/* ───── State 4: Default Fixture Overview (Before running or for reference) ───── */}
      {!activeJobId && (
        <div className="space-y-8">
          {/* Hero Action Card */}
          <div className="card p-6 sm:p-8 bg-surface-panel/90 border-line-bright shadow-lg space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-2">
                <span className="text-xs font-mono text-accent font-semibold uppercase tracking-wider">
                  One-Click Demo — No files needed
                </span>
                <h2 className="text-xl sm:text-2xl font-display font-bold text-text">
                  Run the verification pipeline now
                </h2>
                <p className="text-xs sm:text-sm text-text-dim max-w-2xl">
                  Runs the full SpecTrail pipeline on this bundled fixture: AST symbol extraction, pytest execution in Docker, evidence linking, and deterministic verdict generation. Takes about 15–30 seconds.
                </p>
              </div>

              <button
                type="button"
                onClick={handleRunExample}
                disabled={loading}
                className="btn-primary px-6 py-3 font-mono text-xs font-semibold whitespace-nowrap self-start sm:self-center"
              >
                {loading ? 'Initializing Pipeline…' : 'Run Verification →'}
              </button>
            </div>

            {/* Expected outcomes */}
            <div className="border-t border-line pt-4 grid grid-cols-2 sm:grid-cols-4 gap-3">
              {[
                { label: 'REQ-001', verdict: 'Verified', color: 'text-verified', desc: 'Order creation' },
                { label: 'REQ-002', verdict: 'Failed', color: 'text-failed', desc: 'Auth check missing' },
                { label: 'REQ-003', verdict: 'Verified', color: 'text-verified', desc: 'Unpaid shipment' },
                { label: 'REQ-004', verdict: 'Verified', color: 'text-verified', desc: '404 on missing order' },
              ].map(({ label, verdict, color, desc }) => (
                <div key={label} className="p-2.5 rounded-lg bg-surface border border-line text-center space-y-0.5">
                  <span className="font-mono text-[10px] font-bold text-text-muted">{label}</span>
                  <p className={`font-mono text-xs font-semibold ${color}`}>{verdict}</p>
                  <p className="text-[10px] text-text-muted font-sans">{desc}</p>
                </div>
              ))}
            </div>
            <p className="text-[11px] font-mono text-text-muted">
              <span className="text-unverified font-semibold">REQ-005</span> and <span className="text-unverified font-semibold">REQ-006</span> will be <span className="text-unverified">Unverified</span> — missing test coverage and non-testable clauses respectively.
            </p>
          </div>

          {/* Fixture Architecture Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Requirements Specification Card */}
            <div className="card p-6 bg-surface-panel/70 border-line space-y-4">
              <div className="flex items-center justify-between border-b border-line pb-3">
                <div className="flex items-center gap-2">
                  <span className="text-accent">📄</span>
                  <h3 className="text-sm font-display font-bold text-text">
                    Specification Document (requirements.md)
                  </h3>
                </div>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-surface border border-line text-text-muted">
                  6 Formal Rules
                </span>
              </div>

              <div className="space-y-2.5 text-xs font-mono">
                <div className="p-2.5 rounded bg-surface border border-line flex items-start justify-between gap-3">
                  <div>
                    <span className="text-accent font-semibold">REQ-001:</span>
                    <span className="text-text-dim ml-2 font-sans">Order Creation Validation</span>
                  </div>
                  <span className="text-[10px] text-verified font-semibold">Verified</span>
                </div>

                <div className="p-2.5 rounded bg-surface border border-failed-border/60 bg-failed/5 flex items-start justify-between gap-3">
                  <div>
                    <span className="text-failed font-semibold">REQ-002:</span>
                    <span className="text-text-dim ml-2 font-sans">Shipping Guard for Unpaid Orders</span>
                    <p className="text-[11px] text-failed/90 font-mono mt-1">
                      Intentional flaw: unpaid order is shipped without checking payment status
                    </p>
                  </div>
                  <span className="text-[10px] text-failed font-semibold">Failed</span>
                </div>

                <div className="p-2.5 rounded bg-surface border border-line flex items-start justify-between gap-3">
                  <div>
                    <span className="text-accent font-semibold">REQ-003:</span>
                    <span className="text-text-dim ml-2 font-sans">Quantity Rejection (quantity ≤ 0)</span>
                  </div>
                  <span className="text-[10px] text-verified font-semibold">Verified</span>
                </div>

                <div className="p-2.5 rounded bg-surface border border-line flex items-start justify-between gap-3">
                  <div>
                    <span className="text-accent font-semibold">REQ-004:</span>
                    <span className="text-text-dim ml-2 font-sans">Missing Order 404 Response</span>
                  </div>
                  <span className="text-[10px] text-verified font-semibold">Verified</span>
                </div>

                <div className="p-2.5 rounded bg-surface border border-line flex items-start justify-between gap-3">
                  <div>
                    <span className="text-unverified font-semibold">REQ-005:</span>
                    <span className="text-text-dim ml-2 font-sans">Shipping Audit Logging</span>
                    <p className="text-[11px] text-text-muted font-mono mt-0.5">
                      Missing test coverage: audit log event is not asserted in test suite
                    </p>
                  </div>
                  <span className="text-[10px] text-unverified font-semibold">Unverified</span>
                </div>

                <div className="p-2.5 rounded bg-surface border border-line flex items-start justify-between gap-3">
                  <div>
                    <span className="text-unverified font-semibold">REQ-006:</span>
                    <span className="text-text-dim ml-2 font-sans">System Responsiveness</span>
                    <p className="text-[11px] text-text-muted font-mono mt-0.5">
                      Non-testable clause: relies on vague terms ("quickly", "gracefully")
                    </p>
                  </div>
                  <span className="text-[10px] text-unverified font-semibold">Unverified</span>
                </div>
              </div>
            </div>

            {/* Source Code & Test Suite Card */}
            <div className="card p-6 bg-surface-panel/70 border-line space-y-4">
              <div className="flex items-center justify-between border-b border-line pb-3">
                <div className="flex items-center gap-2">
                  <span className="text-teal-400">🐍</span>
                  <h3 className="text-sm font-display font-bold text-text">
                    Python Source & Test Structure
                  </h3>
                </div>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-surface border border-line text-text-muted">
                  FastAPI + Pytest
                </span>
              </div>

              <div className="space-y-3 text-xs font-mono">
                <div className="p-3 rounded bg-surface border border-line space-y-1">
                  <div className="text-text font-semibold flex items-center justify-between">
                    <span>examples/orders_api/app.py</span>
                    <span className="text-text-muted">61 lines</span>
                  </div>
                  <p className="text-text-dim text-[11px] font-sans">
                    FastAPI router with endpoints: <code className="text-accent">POST /orders</code>, <code className="text-accent">GET /orders/&#123;id&#125;</code>, <code className="text-accent">POST /orders/&#123;id&#125;/ship</code>.
                  </p>
                </div>

                <div className="p-3 rounded bg-surface border border-line space-y-1">
                  <div className="text-text font-semibold flex items-center justify-between">
                    <span>examples/orders_api/tests/test_orders.py</span>
                    <span className="text-text-muted">5 tests</span>
                  </div>
                  <p className="text-text-dim text-[11px] font-sans">
                    Pytest suite exercising endpoints via Starlette TestClient. Line 51 tests shipping an unpaid order and expects 400.
                  </p>
                </div>

                {/* Defect Spotlight */}
                <div className="p-3.5 rounded bg-failed/10 border border-failed-border space-y-2">
                  <div className="flex items-center justify-between text-failed font-semibold">
                    <span>The Flaw in REQ-002:</span>
                    <span className="text-[10px]">assert 200 == 400</span>
                  </div>
                  <p className="text-text-dim text-[11px] font-sans leading-relaxed">
                    In <code className="text-text">app.py</code> line 84, the function <code className="text-accent">ship_order</code> fails to check <code className="text-text">order.status == 'PAID'</code>. Pytest flags an AssertionError, SpecTrail links the failure to REQ-002, and automatically marks it <strong className="text-failed">Failed</strong>.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ── Bottom Navigation ── */}
      <div className="border-t border-line pt-6 flex flex-wrap items-center justify-between gap-4 text-xs font-mono text-text-muted">
        <div className="flex items-center gap-4 flex-wrap">
          <Link to="/docs#verdicts" className="hover:text-accent transition-colors">
            How verdicts work →
          </Link>
          <Link to="/docs#workflow" className="hover:text-accent transition-colors">
            Pipeline architecture →
          </Link>
          <Link to="/history" className="hover:text-accent transition-colors">
            Past verification runs →
          </Link>
        </div>
        <Link
          to="/verify"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-line-bright bg-surface hover:bg-surface-lift text-text-dim hover:text-white transition-colors"
        >
          Verify your own repository →
        </Link>
      </div>
    </div>
  )
}
