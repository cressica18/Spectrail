/**
 * StatusBadge — renders Verified / Failed / Unverified with distinct geometry and semantic colors.
 * Color alone is NOT used; distinct shapes distinguish each status for accessibility.
 */

import type { RequirementStatus } from '../../types/api'

interface Props {
  status: RequirementStatus
  size?: 'sm' | 'md'
}

function VerifiedIcon({ size }: { size: 'sm' | 'md' }) {
  const dim = size === 'sm' ? 12 : 14
  return (
    <svg width={dim} height={dim} viewBox="0 0 16 16" fill="none" aria-hidden="true" className="flex-shrink-0">
      <circle cx="8" cy="8" r="7" stroke="currentColor" strokeWidth="1.5" />
      <path d="M5 8.2l2 2 4.2-4.4" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function FailedIcon({ size }: { size: 'sm' | 'md' }) {
  const dim = size === 'sm' ? 12 : 14
  return (
    <svg width={dim} height={dim} viewBox="0 0 16 16" fill="none" aria-hidden="true" className="flex-shrink-0">
      <circle cx="8" cy="8" r="7" stroke="currentColor" strokeWidth="1.5" />
      <path d="M5.5 5.5l5 5M10.5 5.5l-5 5" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  )
}

function UnverifiedIcon({ size }: { size: 'sm' | 'md' }) {
  const dim = size === 'sm' ? 12 : 14
  return (
    <svg width={dim} height={dim} viewBox="0 0 16 16" fill="none" aria-hidden="true" className="flex-shrink-0">
      <circle cx="8" cy="8" r="7" stroke="currentColor" strokeWidth="1.5" />
      <path d="M8 5v4M8 11.5v.5" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  )
}

export function StatusBadge({ status, size = 'md' }: Props) {
  const baseClass = size === 'sm'
    ? 'inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[11px] font-mono font-medium tracking-tight border'
    : 'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-mono font-semibold tracking-tight border'

  const colorClass = {
    Verified: 'bg-emerald-950/40 text-emerald-300 border-emerald-500/30',
    Failed: 'bg-red-950/40 text-red-300 border-red-500/30',
    Unverified: 'bg-amber-950/40 text-amber-300 border-amber-500/30',
  }[status]

  const icon = {
    Verified: <VerifiedIcon size={size} />,
    Failed: <FailedIcon size={size} />,
    Unverified: <UnverifiedIcon size={size} />,
  }[status]

  return (
    <span
      className={`${baseClass} ${colorClass}`}
      role="status"
      aria-label={`Status: ${status}`}
    >
      {icon}
      <span>{status}</span>
    </span>
  )
}
