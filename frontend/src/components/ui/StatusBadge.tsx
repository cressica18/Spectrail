/**
 * StatusBadge — renders Verified / Failed / Unverified with icon and colour.
 * Color alone is NOT used; a distinct icon shape distinguishes each status.
 */

import type { RequirementStatus } from '../../types/api'

interface Props {
  status: RequirementStatus
  size?: 'sm' | 'md'
}

// SVG icons — simple shapes that work without icon libraries
function VerifiedIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
      <circle cx="6" cy="6" r="5.5" stroke="currentColor" strokeWidth="1"/>
      <path d="M3.5 6l1.75 1.75L8.5 4.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  )
}

function FailedIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
      <circle cx="6" cy="6" r="5.5" stroke="currentColor" strokeWidth="1"/>
      <path d="M4 4l4 4M8 4l-4 4" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"/>
    </svg>
  )
}

function UnverifiedIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
      <circle cx="6" cy="6" r="5.5" stroke="currentColor" strokeWidth="1"/>
      <path d="M6 4v3M6 8.5v.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"/>
    </svg>
  )
}

export function StatusBadge({ status, size = 'md' }: Props) {
  const baseClass = size === 'sm'
    ? 'inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border'
    : 'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border'

  const colorClass = {
    Verified:   'bg-emerald-900/60 text-emerald-300 border-emerald-700/50',
    Failed:     'bg-red-900/60 text-red-300 border-red-700/50',
    Unverified: 'bg-amber-900/60 text-amber-300 border-amber-700/50',
  }[status]

  const icon = {
    Verified:   <VerifiedIcon />,
    Failed:     <FailedIcon />,
    Unverified: <UnverifiedIcon />,
  }[status]

  return (
    <span
      className={`${baseClass} ${colorClass}`}
      role="status"
      aria-label={`Status: ${status}`}
    >
      {icon}
      {status}
    </span>
  )
}
