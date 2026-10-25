/**
 * ConditionStatusDot — small inline indicator for condition-level status.
 */

import type { ConditionStatus } from '../../types/api'
import { conditionStatusLabel } from '../../utils/format'

interface Props {
  status: ConditionStatus
}

// Use lighter shades (300) for better contrast on dark background
const dotClass: Record<ConditionStatus, string> = {
  PASSED:     'bg-emerald-300',
  FAILED:     'bg-red-300',
  CONFLICT:   'bg-orange-300',
  UNRESOLVED: 'bg-amber-300',
}

const textClass: Record<ConditionStatus, string> = {
  PASSED:     'text-emerald-300',
  FAILED:     'text-red-300',
  CONFLICT:   'text-orange-300',
  UNRESOLVED: 'text-amber-300',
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
