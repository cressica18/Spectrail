/**
 * StageProgress — Technical pipeline stage tracker for verification jobs.
 * Shows deterministic stage transitions from AST indexing to final verdict evaluation.
 */

import type { JobStage } from '../../types/api'
import { stageLabel } from '../../utils/format'

const STAGES: JobStage[] = [
  'uploaded',
  'indexing',
  'running_tests',
  'linking_evidence',
  'computing_status',
  'completed',
]

const STAGE_DESCRIPTIONS: Record<JobStage, string> = {
  uploaded: 'Repository archive unpacked and validated against security limits',
  indexing: 'Extracting AST symbols, functions, classes, and test definitions',
  running_tests: 'Evaluating test suite (trusted example executes tests; uploads analysis-only)',
  linking_evidence: 'Tracing acceptance conditions to exact assertion statements',
  computing_status: 'Evaluating deterministic evidence rules and proof gates',
  completed: 'Verification complete — full evidence report generated',
  failed: 'Pipeline halted due to error or limit exception',
}

interface Props {
  stage: JobStage
  progress: number
  error?: string | null
}

function stageIndex(stage: JobStage): number {
  const idx = STAGES.indexOf(stage)
  return idx === -1 ? 0 : idx
}

export function StageProgress({ stage, progress, error }: Props) {
  const currentIdx = stageIndex(stage === 'failed' ? 'uploaded' : stage)
  const isFailed = stage === 'failed'
  const isComplete = stage === 'completed'
  const progressPct = isComplete ? 100 : Math.round(progress * 100)

  return (
    <div className="space-y-6" role="status" aria-live="polite" aria-label={`Verification stage: ${stageLabel(stage)}`}>
      {/* CAD-like Step Sequence */}
      <ol className="flex items-start justify-between relative" aria-label="Pipeline stages">
        {STAGES.map((s, i) => {
          const isPast = i < currentIdx
          const isCurrent = i === currentIdx && !isFailed

          let stepBoxClass = 'border bg-surface-panel'
          let stepNumberClass = 'text-text-faint'
          let labelClass = 'text-text-muted'

          if (isFailed && i <= currentIdx) {
            stepBoxClass = 'border-rose-500/50 bg-rose-950/20 text-rose-400'
            stepNumberClass = 'text-rose-400 font-bold'
            labelClass = 'text-rose-300 font-semibold'
          } else if (isPast || isComplete) {
            stepBoxClass = 'border-line bg-surface-panel text-text-dim'
            stepNumberClass = 'text-text font-medium'
            labelClass = 'text-text-muted'
          } else if (isCurrent) {
            stepBoxClass = 'border-accent bg-accent-dim/20 text-accent ring-2 ring-accent/30'
            stepNumberClass = 'text-accent font-bold'
            labelClass = 'text-text font-semibold'
          } else {
            stepBoxClass = 'border-line bg-surface-panel text-text-faint'
          }

          return (
            <li key={s} className="flex-1 flex flex-col items-center relative text-center px-1">
              {/* Connector line between nodes */}
              {i < STAGES.length - 1 && (
                <div
                  className={`absolute left-1/2 top-3 h-[2px] w-full z-0 transition-colors duration-500
                    ${(isPast || isComplete) && !isFailed ? 'bg-line-bright/40' : 'bg-line'}`}
                  aria-hidden="true"
                />
              )}

              {/* Node Indicator */}
              <div
                className={`relative z-10 w-6 h-6 rounded-md flex items-center justify-center font-tech text-[10px] transition-all
                  ${stepBoxClass}`}
                aria-current={isCurrent ? 'step' : undefined}
              >
                {isPast || isComplete ? (
                  <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path d="M3.5 8.5l3 3 6-6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                ) : (
                  <span className={stepNumberClass}>0{i + 1}</span>
                )}
              </div>

              {/* Label */}
              <span className={`text-[11px] font-tech mt-2 truncate w-full ${labelClass}`} aria-hidden="true">
                {stageLabel(s)}
              </span>
            </li>
          )
        })}
      </ol>

      {/* Active Phase Card */}
      <div className="bg-surface-panel border border-line rounded-lg p-3.5 space-y-2">
        <div className="flex items-center justify-between text-xs font-tech">
          <span className="text-text font-medium flex items-center gap-2">
            {!isFailed && !isComplete && (
              <span className="w-2 h-2 rounded-full bg-accent animate-pulse" />
            )}
            {isFailed
              ? 'Verification halted'
              : isComplete
              ? 'Verification complete'
              : `${stageLabel(stage)}…`}
          </span>
          <span className="text-text-muted font-tech">{progressPct}%</span>
        </div>

        {/* Progress Track */}
            <div
              className="progress-track h-2"
              role="progressbar"
              aria-valuenow={progressPct}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className={`progress-fill ${isFailed ? 'bg-failed' : isComplete ? 'bg-verified' : 'bg-accent'}`}
                style={{ width: `${progressPct}%` }}
              />
        </div>

        <p className="text-[11px] text-text-muted leading-relaxed">
          {STAGE_DESCRIPTIONS[stage] ?? 'Processing pipeline events…'}
        </p>
      </div>

      {/* Error alert */}
      {error && (
        <div role="alert" className="bg-failed-bg border border-failed-border rounded-lg p-4 text-xs font-tech text-failed-soft space-y-1">
          <div className="flex items-center gap-2 font-bold text-failed">
            <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M8 2L1 14h14L8 2zM8 6v4M8 12v.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
            </svg>
            <span>Pipeline Execution Failure</span>
          </div>
          <p className="text-failed-soft">{error}</p>
        </div>
      )}
    </div>
  )
}
