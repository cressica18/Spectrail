/**
 * TraceViewer — expandable pipeline trace event log.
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
  if (type.includes('error') || type.includes('fail')) return 'text-red-400'
  if (type.includes('complete') || type.includes('finish')) return 'text-emerald-400'
  if (type.includes('skip') || type.includes('reject') || type.includes('duplicate')) return 'text-amber-400'
  if (type.includes('investigate') || type.includes('retriev')) return 'text-blue-400'
  return 'text-slate-400'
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
      <div className="card p-4 text-sm text-slate-500 animate-pulse">
        Loading trace…
      </div>
    )
  }

  if (error) {
    return (
      <div className="card p-4 text-sm text-red-400">
        Could not load trace: {error}
      </div>
    )
  }

  if (events.length === 0) {
    return (
      <div className="card p-4 text-sm text-slate-500">
        No trace events recorded for this job.
      </div>
    )
  }

  return (
    <div className="card overflow-hidden">
      {/* Header */}
      <button
        className="w-full flex items-center justify-between px-4 py-3 hover:bg-slate-800/40 transition-colors"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
        aria-controls="trace-events"
      >
        <div className="flex items-center gap-2">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
            <path d="M2 4h10M2 7h7M2 10h5" stroke="#64748b" strokeWidth="1.2" strokeLinecap="round"/>
          </svg>
          <span className="text-sm font-medium text-slate-300">Execution Trace</span>
          <span className="text-xs text-slate-500 font-mono bg-slate-800 px-1.5 py-0.5 rounded">
            {events.length} events
          </span>
        </div>
        <span className="text-slate-500 text-xs">{expanded ? '▲' : '▼'}</span>
      </button>

      {expanded && (
        <div id="trace-events" className="border-t border-slate-800">
          {/* Event list */}
          <div className="max-h-96 overflow-y-auto divide-y divide-slate-800/50">
            {events.map((event, i) => {
              const isSelected = selectedIdx === i
              return (
                <button
                  key={i}
                  className={`w-full flex items-start gap-3 px-4 py-2.5 text-left hover:bg-slate-800/40 transition-colors
                    ${isSelected ? 'bg-slate-800/60' : ''}`}
                  onClick={() => setSelectedIdx(isSelected ? null : i)}
                  aria-expanded={isSelected}
                  aria-controls={`trace-event-${i}`}
                >
                  {/* Timestamp */}
                  <span className="text-xs font-mono text-slate-500 flex-shrink-0 w-20 truncate mt-0.5">
                    {event.ts?.slice(11, 19) ?? '?'}
                  </span>

                  {/* Stage badge */}
                  {event.stage && (
                    <span className="text-xs font-mono text-slate-500 flex-shrink-0 w-24 truncate mt-0.5 hidden sm:block">
                      {event.stage}
                    </span>
                  )}

                  {/* Event type */}
                  <span className={`text-xs font-medium flex-1 truncate mt-0.5 ${eventTypeColor(event.type)}`}>
                    {event.type}
                  </span>

                  <span className="text-slate-500 text-xs flex-shrink-0 mt-0.5">{isSelected ? '▲' : '▼'}</span>
                </button>
              )
            })}
          </div>

          {/* Selected event detail */}
          {selectedIdx !== null && (
            <div
              id={`trace-event-${selectedIdx}`}
              className="border-t border-slate-800 p-4"
            >
              <p className="section-label mb-2">Event detail</p>
              <pre className="code-block text-xs leading-5 max-h-64">
                {JSON.stringify(sanitizeEvent(events[selectedIdx]), null, 2)}
              </pre>
              <p className="text-xs text-slate-500 mt-2">
                Note: Some fields are omitted from the trace display to avoid exposing server internals.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
