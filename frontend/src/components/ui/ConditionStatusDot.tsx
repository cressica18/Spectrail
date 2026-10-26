/**
 * ConditionStatusDot — small inline indicator for condition-level status.
 */

import type { ConditionStatus } from '../../types/api'
import { conditionStatusLabel } from '../../utils/format'

interface Props {
  status: ConditionStatus
  showLabel?: boolean
}

const statusConfig: Record<ConditionStatus, { dot: string; text: string; border: string }> = {
  PASSED: {
    dot: 'bg-emerald-400',
    text: 'text-emerald-400',
    border: 'border-emerald-500/40',
  },
  FAILED: {
    dot: 'bg-rose-400',
    text: 'text-rose-400',
    border: 'border-rose-500/40',
  },
  CONFLICT: {
    dot: 'bg-orange-400',
    text: 'text-orange-400',
    border: 'border-orange-500/40',
  },
  UNRESOLVED: {
    dot: 'bg-amber-400',
    text: 'text-amber-400',
    border: 'border-amber-500/40',
  },
}

export function ConditionStatusDot({ status, showLabel = true }: Props) {
  const config = statusConfig[status] ?? statusConfig.UNRESOLVED

  return (
    <span className="inline-flex items-center gap-1.5" title={`Condition status: ${conditionStatusLabel(status)}`}>
      <span
        className={`inline-block w-2 h-2 rounded-full flex-shrink-0 border ${config.dot} ${config.border}`}
        aria-hidden="true"
      />
      {showLabel && (
        <span className={`text-[11px] font-mono font-medium ${config.text}`}>
          {conditionStatusLabel(status)}
        </span>
      )}
    </span>
  )
}
