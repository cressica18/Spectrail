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
    dot: 'bg-[var(--verified)] text-[var(--text-inverse)] border-[var(--verified)]',
    text: 'text-[var(--verified-soft)]',
    border: 'border-[var(--verified-border)]',
  },
  FAILED: {
    dot: 'bg-[var(--failed)] text-[var(--text-inverse)] border-[var(--failed)]',
    text: 'text-[var(--failed-soft)]',
    border: 'border-[var(--failed-border)]',
  },
  CONFLICT: {
    dot: 'bg-[var(--unverified)] text-[var(--text-inverse)] border-[var(--unverified)]',
    text: 'text-[var(--unverified-soft)]',
    border: 'border-[var(--unverified-border)]',
  },
  UNRESOLVED: {
    dot: 'bg-[var(--unverified)] text-[var(--text-inverse)] border-[var(--unverified)]',
    text: 'text-[var(--unverified-soft)]',
    border: 'border-[var(--unverified-border)]',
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
