/**
 * StageProgress — pipeline stage progress display for verification jobs.
 */

import type { JobStage } from '../../types/api'
import { stageLabel } from '../../utils/format'
import { TERMINAL_STAGES } from '../../types/api'

const STAGES: JobStage[] = [
  'uploaded',
  'indexing',
  'running_tests',
  'linking_evidence',
  'computing_status',
  'completed',
]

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
      {/* Stage steps */}
      <ol className="flex items-start gap-0 relative" aria-label="Pipeline stages">
        {STAGES.map((s, i) => {
          const isPast = i < currentIdx
          const isCurrent = i === currentIdx && !isFailed
          const isFuture = i > currentIdx

          let dotClass = 'w-3 h-3 rounded-full border-2 flex-shrink-0 mt-0.5'
          if (isFailed && i <= currentIdx) {
            dotClass += ' bg-red-500 border-red-500'
          } else if (isPast || isComplete) {
            dotClass += ' bg-brand-500 border-brand-500'
          } else if (isCurrent) {
            dotClass += ' bg-brand-400 border-brand-400 animate-pulse'
          } else {
            dotClass += ' bg-transparent border-slate-700'
          }

          let labelClass = 'text-xs mt-1 text-center w-full truncate'
          if (isFailed && i <= currentIdx) {
            labelClass += ' text-red-400'
          } else if (isPast || isComplete) {
            labelClass += ' text-brand-400'
          } else if (isCurrent) {
            labelClass += ' text-slate-200 font-medium'
          } else {
            labelClass += ' text-slate-600'
          }

          return (
            <li key={s} className="flex-1 flex flex-col items-center relative">
              {/* Connector line */}
              {i < STAGES.length - 1 && (
                <div
                  className={`absolute left-1/2 top-1.5 h-0.5 w-full transition-colors duration-500
                    ${(isPast || isComplete) && !isFailed ? 'bg-brand-600' : 'bg-slate-800'}`}
                  aria-hidden="true"
                />
              )}
              <span
                className={dotClass}
                aria-current={isCurrent ? 'step' : undefined}
              />
              <span className={labelClass} aria-hidden="true">
                {stageLabel(s)}
              </span>
            </li>
          )
        })}
      </ol>

      {/* Progress bar */}
      <div>
        <div className="flex justify-between items-center mb-1.5">
          <span className="text-xs text-slate-400">
            {isFailed ? 'Verification failed' : isComplete ? 'Verification complete' : stageLabel(stage)}
          </span>
          <span className="text-xs text-slate-500 font-mono">{progressPct}%</span>
        </div>
        <div className="progress-track" role="progressbar" aria-valuenow={progressPct} aria-valuemin={0} aria-valuemax={100}>
          <div
            className={`progress-fill ${isFailed ? 'bg-red-600' : ''}`}
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </div>

      {/* Error message */}
      {error && (
        <div role="alert" className="bg-red-900/30 border border-red-800/50 rounded-lg p-4 text-sm text-red-300">
          <span className="font-medium">Error: </span>{error}
        </div>
      )}

      {/* Current activity */}
      {!isFailed && !isComplete && (
        <p className="text-sm text-slate-500 text-center animate-pulse">
          {stageLabel(stage)}…
        </p>
      )}
    </div>
  )
}
