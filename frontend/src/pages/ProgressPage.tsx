/**
 * ProgressPage — Real-time Forensic Verification Pipeline Workspace.
 *
 * Polls job status and transitions to results upon completion.
 * Displays real pipeline telemetry without fabricated state.
 */

import { useEffect } from 'react'
import { cancelJob } from '../api/client'
import { useJobPoller } from '../hooks/useJobPoller'
import { StageProgress } from '../components/ui/StageProgress'
import { EvidenceFlowVisualization } from '../components/EvidenceFlowVisualization'
import { TERMINAL_STAGES } from '../types/api'

interface Props {
  jobId: string
  onComplete: () => void
  onFailed: (error: string) => void
  onReset: () => void
}

export function ProgressPage({ jobId, onComplete, onFailed, onReset }: Props) {
  const { status, error, isPolling } = useJobPoller(jobId)

  const handleCancel = async () => {
    try {
      await cancelJob(jobId)
    } catch {
      // Non-fatal if already terminal
    }
    onReset()
  }

  useEffect(() => {
    if (!status) return
    if (status.stage === 'completed') {
      onComplete()
    } else if (status.stage === 'failed') {
      onFailed(status.error ?? 'Verification pipeline failed')
    }
  }, [status, onComplete, onFailed])

  const isTerminal = status ? TERMINAL_STAGES.has(status.stage) : false
  const hasPipelineError = status?.stage === 'failed' && Boolean(status?.error)

  return (
    <main id="main-content" className="min-h-screen bg-ink flex flex-col relative text-text z-10">
      {/* Subtle topographic background motion */}
      <div className="bg-motion" aria-hidden="true">
        <div className="topo-motion" />
      </div>

      {/* Header */}
      <header className="border-b border-line bg-ink/90 backdrop-blur-md sticky top-0 z-30">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 py-3.5 flex items-center justify-between">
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
                <span className="hidden sm:inline-block ml-2 font-tech text-[10px] px-2 py-0.5 rounded border border-line-subtle bg-surface-lift text-text-muted">
                  Active Job Run
                </span>
              </div>
            </div>

            <button
              onClick={onReset}
              className="text-xs font-tech text-text-muted hover:text-text transition-colors py-1 px-2 rounded hover:bg-surface-lift"
            >
              ← New verification
            </button>
        </div>
      </header>

      {/* Main Content Workspace */}
      <div className="flex-1 flex items-center justify-center px-4 sm:px-6 py-12 z-10">
        <div className="w-full max-w-2xl space-y-8">
          {/* Workspace Title & Telemetry Header */}
          <div className="text-center space-y-2">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-line bg-surface-panel font-tech text-xs text-text-dim">
              <span className="w-2 h-2 rounded-full bg-accent animate-pulse" />
              <span>Job Execution: </span>
              <code className="text-accent font-semibold">{jobId.slice(0, 8)}…</code>
            </div>
            <h1 className="text-2xl sm:text-3xl font-display font-bold text-text">
              Verifying requirements
            </h1>
            <p className="text-xs font-tech text-text-muted">
              Deterministic AST traversal & isolated pytest test runner
            </p>
          </div>

          {/* Active Flow Visualization */}
          <div className="relative">
            <EvidenceFlowVisualization
              className="max-h-[320px]"
              ariaLabel="SpecTrail verification flow in progress"
            />
          </div>

          {/* Pipeline Stage Card */}
          <div className="card p-6 sm:p-7 border-line surface-card-hover space-y-6">
            {/* Connection Error (Polling Failed) */}
            {error && !status ? (
              <div role="alert" className="space-y-4">
                <div className="bg-failed-bg border border-failed-border rounded-lg p-4 text-xs font-tech text-failed-soft space-y-1">
                  <p className="font-bold text-failed">Connection error</p>
                  <p>{error.detail ?? 'Network error'}</p>
                </div>
                    <button
                      onClick={onReset}
                      className="btn-secondary w-full font-tech text-[11px]"
                    >
                      Start over
                    </button>
              </div>
            ) : status ? (
              <>
                {/* Pipeline Execution Failure Alert */}
                {hasPipelineError && (
                  <div role="alert" className="space-y-4 mb-4">
                    <div className="bg-failed-bg border border-failed-border rounded-lg p-4 text-xs font-tech text-failed-soft space-y-1">
                      <p className="font-bold text-failed">Verification failed</p>
                      <p>{status.error}</p>
                    </div>
                    <button
                      onClick={onReset}
                      className="btn-secondary w-full font-tech text-[11px]"
                    >
                      Start over
                    </button>
                  </div>
                )}

                {/* Pipeline Stage Tracker */}
                <StageProgress
                  stage={status.stage}
                  progress={status.progress}
                  error={status.error}
                  onCancel={handleCancel}
                />
              </>
            ) : (
              <div className="flex items-center justify-center gap-3 py-10 text-text-muted text-xs font-tech animate-pulse">
                <span className="w-2 h-2 rounded-full bg-accent animate-ping" />
                <span>Connecting to verification service…</span>
              </div>
            )}
          </div>

          {/* Polling Heartbeat Footer */}
          {isPolling && !isTerminal && (
            <p className="text-center text-xs font-tech text-text-muted flex items-center justify-center gap-2">
              <span className="w-1.5 h-1.5 rounded-full bg-accent/60" />
              <span>Polling pipeline telemetry every 1.5s · Results persist on reload</span>
            </p>
          )}
        </div>
      </div>
    </main>
  )
}