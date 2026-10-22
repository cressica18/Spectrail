/**
 * ConditionStatusDot — small inline indicator for condition-level status.
 */

import type { ConditionStatus } from '../../types/api'
import { conditionStatusLabel } from '../../utils/format'

interface Props {
  status: ConditionStatus
}

const dotClass: Record<ConditionStatus, string> = {
  PASSED:     'bg-emerald-400',
  FAILED:     'bg-red-400',
  CONFLICT:   'bg-orange-400',
  UNRESOLVED: 'bg-amber-400',
}

const textClass: Record<ConditionStatus, string> = {
  PASSED:     'text-emerald-400',
  FAILED:     'text-red-400',
  CONFLICT:   'text-orange-400',
  UNRESOLVED: 'text-amber-400',
}

export function ConditionStatusDot({ status }: Props) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        className={`inline-block w-2 h-2 rounded-full flex-shrink-0 ${dotClass[status]}`}
        aria-hidden="true"
      />
      <span className={`text-xs font-medium ${textClass[status]}`}>
        {conditionStatusLabel(status)}
      </span>
    </span>
  )
}
