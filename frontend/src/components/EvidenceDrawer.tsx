/**
 * EvidenceDrawer — full requirement evidence inspector panel.
 *
 * Shows:
 * - Requirement text and conditions
 * - Per-condition evidence with source excerpts
 * - Validated links (asserts vs context)
 * - Rejected claims with reasons
 * - Test results for this requirement
 * - Status explanation and reason code
 *
 * Renders source excerpts as escaped text — never innerHTML.
 */

import { useState, useEffect, useRef } from 'react'
import type {
  EvidenceItem,
  RejectedClaim,
  Report,
  RequirementVerification,
  ValidatedLink,
} from '../types/api'
import { ConditionStatusDot } from './ui/ConditionStatusDot'
import { SourceExcerpt } from './ui/SourceExcerpt'
import { StatusBadge } from './ui/StatusBadge'
import { evidenceKindLabel, lineRangeText, reasonLabel } from '../utils/format'

interface Props {
  req: RequirementVerification
  report: Report
  onClose: () => void
}

function EvidenceItemCard({
  item,
  link,
  isContext,
}: {
  item: EvidenceItem
  link: ValidatedLink | null
  isContext: boolean
}) {
  const [expanded, setExpanded] = useState(false)

  return (
    <div className="border border-slate-800 rounded-lg overflow-hidden">
      <button
        className="w-full flex items-center gap-3 px-4 py-3 text-left hover:bg-slate-800/40 transition-colors"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
      >
        {/* Kind badge */}
        <span
          className={`text-xs px-1.5 py-0.5 rounded font-mono font-medium flex-shrink-0
            ${item.kind === 'test'
              ? 'bg-blue-900/60 text-blue-300'
              : item.kind === 'symbol'
              ? 'bg-purple-900/60 text-purple-300'
              : 'bg-slate-700 text-slate-400'}`}
        >
          {evidenceKindLabel(item.kind)}
        </span>

        <span className="font-mono text-xs text-slate-300 flex-1 truncate" title={item.id}>
          {item.qualname ?? item.path}
          {item.start_line != null && (
            <span className="text-slate-500 ml-1">
              {lineRangeText(item.start_line, item.end_line)}
            </span>
          )}
        </span>

        {/* Relation label */}
        {link && (
          <span
            className={`text-xs font-medium flex-shrink-0 ${
              isContext ? 'text-slate-500' : 'text-emerald-400'
            }`}
            title={isContext ? 'Contextual reference — not a covering assertion' : 'Assertion validated by the pipeline'}
          >
            {isContext ? 'context' : 'asserts ✓'}
          </span>
        )}

        <span className="text-slate-600 text-xs flex-shrink-0">{expanded ? '▲' : '▼'}</span>
      </button>

      {expanded && (
        <div className="border-t border-slate-800 p-4 space-y-3">
          {/* Assertion quote (validated link only) */}
          {link?.assertion_quote && !isContext && (
            <div className="rounded-lg bg-emerald-950/40 border border-emerald-900/50 p-3">
              <p className="section-label mb-1.5">Validated assertion quote</p>
              <pre className="text-xs font-mono text-emerald-300 whitespace-pre-wrap break-words">
                {link.assertion_quote}
              </pre>
              {link.line_range && (
                <p className="text-xs text-emerald-700 mt-1">
                  Lines {link.line_range[0]}–{link.line_range[1]}
                </p>
              )}
            </div>
          )}

          {/* Context notice */}
          {isContext && (
            <p className="text-xs text-slate-500 italic">
              This item provides contextual evidence (implementation or documentation) — it is{' '}
              <strong className="font-medium text-slate-400">not</strong> a covering test assertion.
            </p>
          )}

          {/* Source content */}
          {item.content ? (
            <SourceExcerpt
              path={item.path}
              startLine={item.start_line}
              endLine={item.end_line}
              content={item.content}
              compact
              label={`Source for ${item.qualname ?? item.path}`}
            />
          ) : (
            <p className="text-xs text-slate-500">Source content not available.</p>
          )}

          {/* Docstring if present */}
          {item.docstring && (
            <div>
              <p className="section-label mb-1">Docstring</p>
              <pre className="text-xs text-slate-400 font-mono whitespace-pre-wrap bg-slate-900 p-3 rounded-lg border border-slate-800">
                {item.docstring}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function RejectedClaimRow({ claim }: { claim: RejectedClaim }) {
  return (
    <div className="flex gap-3 text-xs bg-red-950/20 border border-red-900/30 rounded-lg p-3">
      <div className="flex-1 min-w-0">
        <span className="font-mono text-slate-400 truncate block">{claim.evidence_id}</span>
        <span className="text-red-400 mt-0.5 block">{claim.reason_code}: {claim.detail}</span>
      </div>
    </div>
  )
}

export function EvidenceDrawer({ req, report, onClose }: Props) {
  const evidenceMap = new Map<string, EvidenceItem>(
    report.evidence_items.map((e) => [e.id, e]),
  )

  // Build link lookup: condition_id → links
  const linksByCondition = new Map<string, ValidatedLink[]>()
  for (const link of report.validated_links) {
    if (!linksByCondition.has(link.condition_id)) {
      linksByCondition.set(link.condition_id, [])
    }
    linksByCondition.get(link.condition_id)!.push(link)
  }

  // Rejected claims for this requirement's conditions
  const conditionIds = new Set(req.conditions.map((c) => c.condition_id))
  const rejectedForReq = report.rejected_claims.filter((r) =>
    conditionIds.has(r.condition_id),
  )

  // Focus trap for accessibility
  const panelRef = useRef<HTMLDivElement>(null)
  const previousActiveElement = useRef<HTMLElement | null>(null)

  useEffect(() => {
    previousActiveElement.current = document.activeElement as HTMLElement
    const panel = panelRef.current
    if (panel) {
      panel.focus()
    }
    // Trap focus within the panel
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Tab') {
        const focusableElements = panel?.querySelectorAll<HTMLElement>(
          'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
        )
        if (!focusableElements || focusableElements.length === 0) return
        const firstElement = focusableElements[0]
        const lastElement = focusableElements[focusableElements.length - 1]
        if (e.shiftKey && document.activeElement === firstElement) {
          e.preventDefault()
          lastElement.focus()
        } else if (!e.shiftKey && document.activeElement === lastElement) {
          e.preventDefault()
          firstElement.focus()
        }
      }
      if (e.key === 'Escape') {
        onClose()
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      // Restore focus on close
      if (previousActiveElement.current) {
        previousActiveElement.current.focus()
      }
    }
  }, [onClose])

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Evidence for ${req.req_id}: ${req.title}`}
      className="fixed inset-0 z-50 flex"
    >
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/60 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Panel */}
      <div
        ref={panelRef}
        tabIndex={-1}
        className="relative ml-auto w-full max-w-2xl bg-slate-950 border-l border-slate-800 flex flex-col h-full shadow-2xl"
      >
        {/* Header */}
        <div className="flex items-center gap-3 px-6 py-4 border-b border-slate-800 flex-shrink-0">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-0.5">
              <span className="text-xs font-mono text-slate-500">{req.req_id}</span>
              <StatusBadge status={req.status} size="sm" />
            </div>
            <h2 className="text-base font-semibold text-slate-100 truncate">{req.title}</h2>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800 transition-colors flex-shrink-0"
            aria-label="Close evidence panel"
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M3 3l10 10M13 3L3 13" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
            </svg>
          </button>
        </div>

        {/* Body — scrollable */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Status explanation */}
          <div className="bg-slate-900 rounded-xl border border-slate-800 p-4 space-y-2">
            <p className="section-label">Verification result</p>
            <StatusBadge status={req.status} />
            {req.reason_code && (
              <p className="text-sm text-amber-400 mt-1">{reasonLabel(req.reason_code)}</p>
            )}
            {req.explanation && (
              <p className="text-sm text-slate-400 leading-relaxed">{req.explanation}</p>
            )}
            {req.suspected_issue && (
              <p className="text-sm text-red-400 italic mt-1">{req.suspected_issue}</p>
            )}
          </div>

          {/* Conditions */}
          <div className="space-y-4">
            {req.conditions.map((cond) => {
              const links = linksByCondition.get(cond.condition_id) ?? []
              const assertLinks = links.filter((l) => l.relation === 'asserts')
              const contextLinks = links.filter((l) => l.relation !== 'asserts')

              return (
                <div key={cond.condition_id} className="card p-4 space-y-3">
                  {/* Condition header */}
                  <div className="flex items-start gap-2">
                    <ConditionStatusDot status={cond.status} />
                    <div className="flex-1 min-w-0">
                      <span className="text-xs font-mono text-slate-500">{cond.condition_id}</span>
                      {cond.explanation && (
                        <p className="text-sm text-slate-300 mt-0.5">{cond.explanation}</p>
                      )}
                    </div>
                  </div>

                  {/* Covering assertions */}
                  {assertLinks.length > 0 && (
                    <div className="space-y-2">
                      <p className="section-label">Covering assertions</p>
                      {assertLinks.map((link) => {
                        const item = evidenceMap.get(link.evidence_id)
                        if (!item) {
                          return (
                            <p key={link.evidence_id} className="text-xs text-slate-500">
                              Evidence item <code className="font-mono">{link.evidence_id}</code> not in report.
                            </p>
                          )
                        }
                        return (
                          <EvidenceItemCard
                            key={link.evidence_id}
                            item={item}
                            link={link}
                            isContext={false}
                          />
                        )
                      })}
                    </div>
                  )}

                  {/* Context evidence */}
                  {contextLinks.length > 0 && (
                    <div className="space-y-2">
                      <p className="section-label">Context evidence</p>
                      {contextLinks.map((link) => {
                        const item = evidenceMap.get(link.evidence_id)
                        if (!item) return null
                        return (
                          <EvidenceItemCard
                            key={link.evidence_id}
                            item={item}
                            link={link}
                            isContext
                          />
                        )
                      })}
                    </div>
                  )}

                  {/* Candidate IDs (no links found) */}
                  {links.length === 0 && cond.candidate_evidence_ids.length > 0 && (
                    <div>
                      <p className="section-label mb-1.5">Candidates retrieved (no validated link)</p>
                      <ul className="space-y-1">
                        {cond.candidate_evidence_ids.slice(0, 5).map((id) => (
                          <li key={id} className="font-mono text-xs text-slate-500 truncate">
                            {id}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {links.length === 0 && cond.candidate_evidence_ids.length === 0 && (
                    <p className="text-xs text-slate-600 italic">No evidence retrieved for this condition.</p>
                  )}

                  {/* Reason code */}
                  {cond.reason_code && (
                    <p className="text-xs text-amber-600">{reasonLabel(cond.reason_code)}</p>
                  )}
                </div>
              )
            })}
          </div>

          {/* Rejected claims */}
          {rejectedForReq.length > 0 && (
            <div className="space-y-2">
              <p className="section-label">Rejected model-proposed links</p>
              <p className="text-xs text-slate-500 mb-2">
                These links were proposed by the model but failed validation (invalid IDs, quote not found, etc.).
              </p>
              {rejectedForReq.map((r, i) => (
                <RejectedClaimRow key={i} claim={r} />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
