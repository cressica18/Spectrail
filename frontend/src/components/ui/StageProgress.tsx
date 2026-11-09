/**
 * StageProgress — Polished pipeline stage tracker for verification jobs.
 *
 * Shows deterministic stage transitions from upload → indexing → tests →
 * evidence linking → verdict computation → completion.
 * Active stage pulses; completed stages show a checkmark; failed state is red.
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
  uploaded: 'Repository archive received — unpacked and validated against security limits',
  indexing: 'Extracting AST symbols, functions, classes, and test definitions from source tree',
  running_tests: 'Running pytest in network-isolated Docker container to collect real outcomes',
  linking_evidence: 'Tracing acceptance conditions → symbols → assertion statements',
  computing_status: 'Applying deterministic evidence rules and proof gates for final verdicts',
  completed: 'Verification complete — full forensic report generated and ready',
  failed: 'Pipeline halted — an execution error or resource limit was encountered',
}

/** SVG icons per stage */
function StageIcon({ stage, size = 16 }: { stage: JobStage; size?: number }) {
  const s = size
  switch (stage) {
    case 'uploaded':
      return (
        <svg width={s} height={s} viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M12 16V8M9 11l3-3 3 3" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round" />
          <rect x="3" y="3" width="18" height="18" rx="3" stroke="currentColor" strokeWidth={1.5} />
        </svg>
      )
    case 'indexing':
      return (
        <svg width={s} height={s} viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2" stroke="currentColor" strokeWidth={1.5} />
          <rect x="9" y="3" width="6" height="4" rx="1" stroke="currentColor" strokeWidth={1.5} />
          <path d="M9 12h6M9 16h4" stroke="currentColor" strokeWidth={1.5} strokeLinecap="round" />
        </svg>
      )
    case 'running_tests':
      return (
        <svg width={s} height={s} viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" stroke="currentColor" strokeWidth={1.5} />
          <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth={1.5} />
        </svg>
      )
    case 'linking_evidence':
      return (
        <svg width={s} height={s} viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71" stroke="currentColor" strokeWidth={1.5} strokeLinecap="round" />
          <path d="M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71" stroke="currentColor" strokeWidth={1.5} strokeLinecap="round" />
        </svg>
      )
    case 'computing_status':
      return (
        <svg width={s} height={s} viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <circle cx="12" cy="12" r="3" stroke="currentColor" strokeWidth={1.5} />
          <path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 012.83-2.83l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z" stroke="currentColor" strokeWidth={1.5} />
        </svg>
      )
    case 'completed':
      return (
        <svg width={s} height={s} viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth={1.5} />
          <path d="M8.5 12.5l2.5 2.5 5-5" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      )
    default:
      return (
        <svg width={s} height={s} viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth={1.5} />
          <path d="M12 7v6M12 16v1" stroke="currentColor" strokeWidth={2} strokeLinecap="round" />
        </svg>
      )
  }
}

interface Props {
  stage: JobStage
  progress: number
  error?: string | null
  onCancel?: () => void
}

function stageIndex(stage: JobStage): number {
  const idx = STAGES.indexOf(stage)
  return idx === -1 ? 0 : idx
}

export function StageProgress({ stage, progress, error, onCancel }: Props) {
  const currentIdx = stageIndex(stage === 'failed' ? 'uploaded' : stage)
  const isFailed = stage === 'failed'
  const isComplete = stage === 'completed'
  const progressPct = isComplete ? 100 : Math.round(progress * 100)

  return (
    <div className="space-y-6" role="status" aria-live="polite" aria-label={`Verification stage: ${stageLabel(stage)}`}>

      {/* ── Stage Timeline ── */}
      <ol
        className="relative flex items-start justify-between gap-1"
        aria-label="Pipeline stages"
      >
        {/* Background connector track */}
        <div
          className="absolute top-[14px] left-[24px] right-[24px] h-[2px] bg-line z-0"
          aria-hidden="true"
        />
        {/* Completed fill on track */}
        <div
          className={`absolute top-[14px] left-[24px] h-[2px] z-0 transition-all duration-700 ${isFailed ? 'bg-rose-600/50' : 'bg-accent/50'}`}
          aria-hidden="true"
          style={{
            width: `calc(${(currentIdx / (STAGES.length - 1)) * 100}% - ${currentIdx === 0 ? '0px' : '0px'})`,
          }}
        />

        {STAGES.map((s, i) => {
          const isPast = i < currentIdx
          const isCurrent = i === currentIdx && !isFailed
          const isAffected = isFailed && i <= currentIdx

          let circleClass: string
          let textClass: string

          if (isAffected) {
            circleClass = 'border-rose-500/60 bg-rose-950/40 text-rose-400 shadow-[0_0_10px_rgba(239,68,68,0.15)]'
            textClass = 'text-rose-300 font-semibold'
          } else if (isComplete || isPast) {
            circleClass = 'border-verified/50 bg-verified/10 text-verified'
            textClass = 'text-text-muted'
          } else if (isCurrent) {
            circleClass = 'border-accent bg-accent/10 text-accent ring-4 ring-accent/15 shadow-[0_0_16px_rgba(56,189,248,0.2)]'
            textClass = 'text-text font-semibold'
          } else {
            circleClass = 'border-line-bright bg-surface-panel text-text-faint'
            textClass = 'text-text-muted'
          }

          return (
            <li key={s} className="relative z-10 flex flex-col items-center gap-2 flex-1 min-w-0">
              {/* Circle node */}
              <div
                className={`w-7 h-7 rounded-full border-2 flex items-center justify-center transition-all duration-300 ${circleClass}`}
                aria-current={isCurrent ? 'step' : undefined}
              >
                {(isPast || isComplete) && !isAffected ? (
                  <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-label="Completed">
                    <path d="M3.5 8.5l3 3 6-6" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                ) : isCurrent ? (
                  <span className="w-2.5 h-2.5 rounded-full bg-accent animate-pulse" />
                ) : (
                  <StageIcon stage={s} size={12} />
                )}
              </div>

              {/* Label */}
              <span
                className={`text-[10px] font-mono text-center leading-tight truncate w-full max-w-[64px] transition-colors ${textClass}`}
                title={stageLabel(s)}
              >
                {stageLabel(s)}
              </span>
            </li>
          )
        })}
      </ol>

      {/* ── Active Phase Card ── */}
      <div className="bg-surface-panel border border-line rounded-xl p-4 space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs font-mono">
            {!isFailed && !isComplete && (
              <span className="relative flex h-2.5 w-2.5">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-accent opacity-50" />
                <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-accent" />
              </span>
            )}
            {isComplete && (
              <span className="text-verified">
                <svg width="14" height="14" viewBox="0 0 16 16" fill="none"><path d="M3 8l3.5 3.5L13 4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
              </span>
            )}
            {isFailed && (
              <span className="text-rose-400">
                <svg width="14" height="14" viewBox="0 0 16 16" fill="none"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
              </span>
            )}
            <span className={`font-semibold ${isFailed ? 'text-rose-300' : isComplete ? 'text-verified-soft' : 'text-text'}`}>
              {isFailed
                ? 'Verification halted'
                : isComplete
                ? 'Verification complete'
                : `${stageLabel(stage)}…`}
            </span>
          </div>
          <span className="font-mono text-xs text-text-muted tabular-nums">{progressPct}%</span>
        </div>

        {/* Progress bar */}
        <div
          className="relative h-1.5 rounded-full bg-surface overflow-hidden"
          role="progressbar"
          aria-valuenow={progressPct}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div
            className={`absolute inset-y-0 left-0 rounded-full transition-all duration-700 ${
              isFailed ? 'bg-rose-500' : isComplete ? 'bg-verified' : 'bg-accent'
            }`}
            style={{ width: `${progressPct}%` }}
          />
        </div>

        {/* Stage description */}
        <p className="text-[11px] text-text-muted leading-relaxed font-sans">
          {STAGE_DESCRIPTIONS[stage] ?? 'Processing pipeline events…'}
        </p>

        {/* Cancel button */}
        {onCancel && !isComplete && !isFailed && (
          <div className="pt-1 border-t border-line/60">
            <button
              type="button"
              onClick={onCancel}
              className="text-xs font-mono text-text-muted hover:text-rose-400 transition-colors flex items-center gap-1.5"
            >
              <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
              </svg>
              Cancel verification
            </button>
          </div>
        )}
      </div>

      {/* ── Error alert ── */}
      {error && (
        <div
          role="alert"
          className="bg-rose-950/30 border border-rose-500/40 rounded-xl p-4 text-xs font-mono text-rose-200 space-y-1.5"
        >
          <div className="flex items-center gap-2 font-bold text-rose-400">
            <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M8 2L1 14h14L8 2zM8 6v4M8 12v.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
            </svg>
            <span>Pipeline Execution Failure</span>
          </div>
          <p className="text-rose-300 font-sans leading-relaxed">{error}</p>
        </div>
      )}
    </div>
  )
}
