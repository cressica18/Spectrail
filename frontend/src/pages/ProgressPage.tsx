/**
 * ProgressPage — polls job status and transitions to results when complete.
 */

import { useEffect } from 'react'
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

  useEffect(() => {
    if (!status) return
    if (status.stage === 'completed') {
      onComplete()
    } else if (status.stage === 'failed') {
      onFailed(status.error ?? 'Verification pipeline failed')
    }
  }, [status, onComplete, onFailed])

  const isTerminal = status ? TERMINAL_STAGES.has(status.stage) : false

  // Determine if we have a pipeline error vs connection error
  const hasPipelineError = status?.stage === 'failed' && status?.error

  return (
    <main id="main-content" className="min-h-screen bg-slate-950 flex flex-col">
      {/* Header */}
      <header className="border-b border-slate-800/60 bg-slate-950/80 backdrop-blur-sm">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <svg width="28" height="28" viewBox="0 0 32 32" fill="none" aria-hidden="true">
              <rect width="32" height="32" rx="8" fill="#1a47d6"/>
              <path d="M8 10h10M8 15h14M8 20h8" stroke="white" strokeWidth="2" strokeLinecap="round"/>
              <circle cx="24" cy="20" r="5" fill="none" stroke="#8ab1ff" strokeWidth="2"/>
              <path d="M22 20l1.5 1.5L26 18.5" stroke="#8ab1ff" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
            <span className="font-bold text-lg text-slate-100 tracking-tight">SpecTrail</span>
          </div>
          <button
            onClick={onReset}
            className="text-xs text-slate-500 hover:text-slate-300 transition-colors"
          >
            ← New verification
          </button>
        </div>
      </header>

      <div className="flex-1 flex items-center justify-center px-4 sm:px-6 py-16">
        <div className="w-full max-w-xl space-y-8">
          <div className="text-center">
            <h1 className="text-2xl font-bold text-slate-100 mb-2">Verifying requirements</h1>
            <p className="text-slate-500 text-sm">
              Job <code className="font-mono text-slate-400">{jobId.slice(0, 8)}…</code>
            </p>
          </div>

          {/* Mini visualization showing the verification flow */}
          <div className="relative motion-safe hidden md:block" aria-hidden="true">
            <div className="tech-grid" />
            <div className="gradient-mesh" />
            <div className="relative z-10 aspect-[400/260] max-h-[260px]">
              <EvidenceFlowVisualization
                width={400}
                height={260}
                ariaLabel="SpecTrail verification flow"
              />
            </div>
          </div>
          <div className="relative motion-reduce md:hidden" aria-hidden="true">
            <div className="tech-grid" />
            <div className="gradient-mesh" />
            <div className="relative z-10 aspect-[400/260] max-h-[260px]">
              <EvidenceFlowVisualization
                width={400}
                height={260}
                ariaLabel="SpecTrail verification flow"
              />
            </div>
          </div>

          <div className="card p-6">
            {/* Connection error (polling failed) */}
            {error && !status ? (
              <div role="alert" className="space-y-4">
                <div className="bg-red-900/30 border border-red-800/50 rounded-lg p-4 text-sm text-red-300">
                  <p className="font-medium mb-1">Connection error</p>
                  <p>{error.detail ?? 'Could not reach the server. Please check your connection and try again.'}</p>
                </div>
                <button
                  onClick={onReset}
                  className="w-full py-2.5 px-4 bg-slate-800 hover:bg-slate-700 text-slate-300
                    rounded-lg text-sm transition-colors"
                >
                  Start over
                </button>
              </div>
            ) : status ? (
              <>
                {/* Pipeline failed — show job error via StageProgress and explicit message */}
                {hasPipelineError && (
                  <div role="alert" className="space-y-4 mb-4">
                    <div className="bg-red-900/30 border border-red-800/50 rounded-lg p-4 text-sm text-red-300">
                      <p className="font-medium mb-1">Verification failed</p>
                      <p>{status.error}</p>
                    </div>
                    <button
                      onClick={onReset}
                      className="w-full py-2.5 px-4 bg-slate-800 hover:bg-slate-700 text-slate-300
                        rounded-lg text-sm transition-colors"
                    >
                      Start over
                    </button>
                  </div>
                )}
                <StageProgress
                  stage={status.stage}
                  progress={status.progress}
                  error={status.error}
                />
              </>
            ) : (
              <div className="flex items-center justify-center gap-3 py-8 text-slate-500 text-sm animate-pulse">
                <span>Connecting to verification service…</span>
              </div>
            )}
          </div>

          {/* Polling indicator */}
          {isPolling && !isTerminal && (
            <p className="text-center text-xs text-slate-500">
              Polling every 1.5 s · This may take up to a minute
            </p>
          )}

          {/* Note about synchronous backend */}
          <div className="text-center text-xs text-slate-500 space-y-1">
            <p>The pipeline runs server-side. You can refresh this page — results are preserved.</p>
          </div>
        </div>
      </div>
    </main>
  )
}
