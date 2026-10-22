/**
 * SourceExcerpt — renders code/text from the backend as escaped plain text.
 * NEVER uses dangerouslySetInnerHTML. Content is always treated as text.
 */

import { lineRangeText } from '../../utils/format'

interface Props {
  path: string
  startLine?: number | null
  endLine?: number | null
  content: string
  /** If true, render at smaller font size */
  compact?: boolean
  /** Label for screen readers */
  label?: string
}

export function SourceExcerpt({
  path,
  startLine,
  endLine,
  content,
  compact = false,
  label,
}: Props) {
  const range = lineRangeText(startLine, endLine)

  return (
    <figure className="m-0" aria-label={label ?? `Source from ${path}`}>
      <figcaption className="flex items-center gap-2 px-3 py-1.5 bg-slate-800 border border-slate-700/50 rounded-t-lg border-b-0">
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
          <rect x="1" y="1" width="10" height="10" rx="1.5" stroke="#6b7280" strokeWidth="1"/>
          <path d="M3 4h6M3 6h4M3 8h5" stroke="#6b7280" strokeWidth="1" strokeLinecap="round"/>
        </svg>
        <code className="text-xs text-slate-400 font-mono flex-1 truncate" title={path}>
          {path}
          {range ? <span className="text-slate-500 ml-1">{range}</span> : null}
        </code>
      </figcaption>
      <pre
        className={`font-mono bg-slate-900 border border-slate-700/50 rounded-b-lg p-3 overflow-x-auto
          whitespace-pre-wrap break-words m-0 ${compact ? 'text-[11px] leading-5' : 'text-xs leading-6'}`}
      >
        <code>{content}</code>
      </pre>
    </figure>
  )
}
