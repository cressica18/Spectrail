/**
 * TraceViewer — Expandable pipeline trace event log.
 *
 * Shows events from GET /api/jobs/{jobId}/trace.
 * Does NOT expose secrets, raw credentials, or full source paths.
 * Events are rendered as structured JSON — never as executable HTML.
 */

import { useState } from 'react'
import type { TraceEvent } from '../types/api'

const SAFE_KEYS = new Set([
  'ts', 'type', 'stage', 'message', 'condition_id', 'req_id',
  'evidence_id', 'reason', 'iteration', 'status', 'count',
  'accepted', 'duplicate', 'invalid', 'termination_reason',
  'candidates', 'retrieved', 'duration_ms', 'node', 'error_type',
  'request_type', 'reason_code', 'new_evidence_ids', 'outcome',
  'unresolved_count', 'requests_made', 'requests_accepted',
])

/** Redact any key not in the safe list to avoid leaking server internals */
function sanitizeEvent(event: TraceEvent): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(event)) {
    if (SAFE_KEYS.has(k)) {
      out[k] = v
    } else if (k === 'ts' || k === 'type' || k === 'stage') {
      out[k] = v
    }
  }
  return out
}

function eventTypeColor(type: string): string {
  const lower = type.toLowerCase()
  if (lower.includes('error') || lower.includes('fail')) return 'text-failed-soft font-semibold'
  if (lower.includes('complete') || lower.includes('finish')) return 'text-text font-semibold'
  if (lower.includes('skip') || lower.includes('reject') || lower.includes('duplicate')) return 'text-unverified-soft font-semibold'
  if (lower.includes('investigate') || lower.includes('retriev') || lower.includes('link')) return 'text-accent font-semibold'
  return 'text-text-dim font-medium'
}

interface Props {
  events: TraceEvent[]
  isLoading?: boolean
  error?: string | null
}

export function TraceViewer({ events, isLoading, error }: Props) {
  const [expanded, setExpanded] = useState(false)
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null)

  if (isLoading) {
    return (
      <div className="card p-4 text-xs font-tech text-text-muted animate-pulse bg-surface-panel">
        Loading trace…
      </div>
    )
  }

  if (error) {
    return (
      <div className="card p-4 text-xs font-mono text-rose-400 bg-rose-950/20 border-rose-500/40">
        Could not load trace: {error}
      </div>
    )
  }

  if (events.length === 0) {
    return (
      <div className="card p-4 text-xs font-tech text-text-muted bg-surface-panel">
        No trace events recorded for this job.
      </div>
    )
  }

  return (
      <div className="card overflow-hidden bg-surface border-line">
      {/* Header Toggle */}
      <button
        className="w-full flex items-center justify-between px-4 sm:px-6 py-3.5 hover:bg-surface-lift transition-colors"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
        aria-controls="trace-events"
      >
        <div className="flex items-center gap-3">
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="text-text-muted">
            <path d="M2 3h12M2 8h8M2 13h5" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
          </svg>
          <span className="text-sm font-semibold text-text">Execution Trace</span>
          <span className="text-[11px] text-text-muted font-mono bg-surface-lift border border-line-subtle px-2 py-0.5 rounded">
            {events.length} events
          </span>
        </div>
        <span className="text-text-muted text-xs font-mono">{expanded ? '▲ Hide' : '▼ View Trace'}</span>
      </button>

      {expanded && (
        <div id="trace-events" className="border-t border-line">
          {/* Events list */}
          <div className="max-h-96 overflow-y-auto divide-y divide-line-subtle">
            {events.map((event, i) => {
              const isSelected = selectedIdx === i
              return (
                <button
                  key={i}
                  className={`w-full flex items-start gap-3 px-4 sm:px-6 py-2.5 text-left hover:bg-surface-lift transition-colors text-xs font-tech
                    ${isSelected ? 'bg-surface-lift border-l-2 border-accent' : ''}`}
                  onClick={() => setSelectedIdx(isSelected ? null : i)}
                  aria-expanded={isSelected}
                  aria-controls={`trace-event-${i}`}
                >
                  {/* Timestamp */}
                  <span className="text-text-muted flex-shrink-0 w-20 truncate">
                    {event.ts?.slice(11, 19) ?? '--:--:--'}
                  </span>

                  {/* Stage */}
                  {event.stage && (
                    <span className="text-text-dim flex-shrink-0 w-24 truncate hidden sm:block">
                      [{event.stage}]
                    </span>
                  )}

                  {/* Event Type */}
                  <span className={`flex-1 truncate ${eventTypeColor(event.type)}`}>
                    {event.type}
                  </span>

                  <span className="text-text-muted text-[10px] flex-shrink-0">{isSelected ? '▲' : '▼'}</span>
                </button>
              )
            })}
          </div>

          {/* Selected Event Detail */}
          {selectedIdx !== null && (
            <div
              id={`trace-event-${selectedIdx}`}
              className="border-t border-line p-4 sm:p-5 bg-surface space-y-2"
            >
              <div className="flex items-center justify-between">
                <p className="section-label">Event Record Payload</p>
                <span className="text-[10px] font-mono text-text-muted">Index #{selectedIdx}</span>
              </div>
              <pre className="code-block text-[11px] leading-relaxed max-h-64">
                {JSON.stringify(sanitizeEvent(events[selectedIdx]), null, 2)}
              </pre>
              <p className="text-[11px] text-text-muted">
                Internal parameters redacted for security.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
