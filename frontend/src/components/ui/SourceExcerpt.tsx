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
    <figure className="m-0 overflow-hidden rounded-lg border border-line" aria-label={label ?? `Source from ${path}`}>
      <figcaption className="flex items-center justify-between gap-2 px-3 py-1.5 bg-surface-lift border-b border-line text-xs font-mono">
        <div className="flex items-center gap-2 min-w-0">
          <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="text-text-muted flex-shrink-0">
            <path d="M3 2h7l4 4v8a1 1 0 01-1 1H3a1 1 0 01-1-1V3a1 1 0 011-1z" stroke="currentColor" strokeWidth="1.5" />
            <path d="M10 2v4h4" stroke="currentColor" strokeWidth="1.5" />
          </svg>
          <span className="text-text-dim truncate font-medium" title={path}>
            {path}
          </span>
        </div>
        {range && (
          <span className="text-[11px] font-mono text-text-muted px-1.5 py-0.5 rounded bg-surface-panel border border-line-subtle flex-shrink-0">
            Lines {range}
          </span>
        )}
      </figcaption>
      <pre
        className={`font-mono bg-surface-panel p-3 overflow-x-auto whitespace-pre-wrap break-words m-0 text-text leading-relaxed
          ${compact ? 'text-[11px]' : 'text-xs'}`}
      >
        <code>{content}</code>
      </pre>
    </figure>
  )
}
