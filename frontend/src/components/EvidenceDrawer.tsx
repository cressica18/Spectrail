/**
 * EvidenceDrawer — Forensic Requirement Evidence Inspector Panel.
 *
 * Shows:
 * - Requirement definition & acceptance conditions
 * - Validated covering assertions (with exact code quote & line ranges)
 * - Contextual evidence references
 * - Deterministically rejected model claims with reason codes
 * - Safe preformatted source code excerpts (never innerHTML)
 *
 * Focus-trapped & ESC key accessible.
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
    <div className="card overflow-hidden bg-surface-panel border-line">
      <button
        className="w-full flex items-center justify-between gap-3 px-3.5 py-2.5 text-left hover:bg-surface-lift transition-colors"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
      >
        <div className="flex items-center gap-2.5 min-w-0 flex-1">
          {/* Kind badge */}
          <span
            className={`text-[10px] px-1.5 py-0.5 rounded font-mono font-semibold uppercase flex-shrink-0
              ${item.kind === 'test'
                ? 'bg-blue-950/60 text-blue-300 border border-blue-800/40'
                : item.kind === 'symbol'
                ? 'bg-purple-950/60 text-purple-300 border border-purple-800/40'
                : 'bg-surface-lift text-text-muted border border-line'}`}
          >
            {evidenceKindLabel(item.kind)}
          </span>

          <span className="font-mono text-xs text-text truncate font-medium" title={item.id}>
            {item.qualname ?? item.path}
            {item.start_line != null && (
              <span className="text-text-muted ml-1 font-normal">
                {lineRangeText(item.start_line, item.end_line)}
              </span>
            )}
          </span>
        </div>

        <div className="flex items-center gap-2 flex-shrink-0">
          {/* Relation label */}
          {link && (
            <span
              className={`text-[11px] font-mono font-semibold px-2 py-0.5 rounded ${
                isContext
                  ? 'bg-surface text-text-muted border border-line-subtle'
                  : 'bg-emerald-950/50 text-emerald-400 border border-emerald-800/40'
              }`}
              title={isContext ? 'Contextual reference — not a covering assertion' : 'Assertion validated by the pipeline'}
            >
              {isContext ? 'context' : 'asserts ✓'}
            </span>
          )}

          <span className="text-text-muted text-xs">{expanded ? '▲' : '▼'}</span>
        </div>
      </button>

      {expanded && (
        <div className="border-t border-line p-4 space-y-3 bg-surface">
          {/* Validated assertion quote */}
          {link?.assertion_quote && !isContext && (
            <div className="rounded-lg bg-emerald-950/30 border border-emerald-500/30 p-3 space-y-1.5">
              <p className="section-label text-emerald-400">Validated assertion quote</p>
              <pre className="text-xs font-mono text-emerald-200 whitespace-pre-wrap break-words leading-relaxed">
                {link.assertion_quote}
              </pre>
              {link.line_range && (
                <p className="text-[11px] font-mono text-emerald-400/80">
                  Lines {link.line_range[0]}–{link.line_range[1]}
                </p>
              )}
            </div>
          )}

          {/* Contextual notice */}
          {isContext && (
            <p className="text-xs text-text-muted italic bg-surface-panel p-2.5 rounded-lg border border-line-subtle">
              This item provides contextual evidence (implementation or documentation) — it is{' '}
              <strong className="font-medium text-text-dim">not</strong> a covering test assertion.
            </p>
          )}

          {/* Source excerpt */}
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
            <p className="text-xs text-text-muted">Source content not available.</p>
          )}

          {/* Docstring if present */}
          {item.docstring && (
            <div>
              <p className="section-label mb-1">Docstring</p>
              <pre className="text-xs text-text-dim font-mono whitespace-pre-wrap bg-surface-panel p-3 rounded-lg border border-line leading-relaxed">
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
    <div className="flex items-start gap-3 text-xs bg-rose-950/20 border border-rose-500/30 rounded-lg p-3">
      <div className="flex-1 min-w-0 space-y-0.5">
        <span className="font-mono text-text-dim truncate block text-[11px] font-semibold">{claim.evidence_id}</span>
        <span className="text-rose-400 block font-mono text-xs">
          {claim.reason_code}: {claim.detail}
        </span>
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
      {/* Dark backdrop */}
      <div
        className="absolute inset-0 bg-ink/80 backdrop-blur-sm transition-opacity"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Forensic Panel */}
      <div
        ref={panelRef}
        tabIndex={-1}
        className="relative ml-auto w-full max-w-2xl bg-surface border-l border-line flex flex-col h-full shadow-2xl z-10"
      >
        {/* Header */}
        <div className="flex items-center justify-between gap-3 px-6 py-4 border-b border-line bg-surface-panel/80 flex-shrink-0">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs font-mono font-bold text-accent">{req.req_id}</span>
              <StatusBadge status={req.status} size="sm" />
            </div>
            <h2 className="text-base font-semibold text-text truncate">{req.title}</h2>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg text-text-muted hover:text-text hover:bg-surface-lift transition-colors flex-shrink-0"
            aria-label="Close evidence panel"
          >
            <svg width="18" height="18" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M3 3l10 10M13 3L3 13" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
            </svg>
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Status Explanation Card */}
          <div className="bg-surface-panel rounded-xl border border-line p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <p className="section-label">Verification Result</p>
              <StatusBadge status={req.status} size="sm" />
            </div>

            {req.reason_code && (
              <p className="text-xs font-mono text-amber-400 font-semibold">{reasonLabel(req.reason_code)}</p>
            )}
            {req.explanation && (
              <p className="text-xs text-text-dim leading-relaxed">{req.explanation}</p>
            )}
            {req.suspected_issue && (
              <p className="text-xs text-rose-400 italic mt-1 font-mono">{req.suspected_issue}</p>
            )}
          </div>

          {/* Conditions List */}
          <div className="space-y-4">
            <p className="section-label">Acceptance Conditions & Proof</p>
            {req.conditions.map((cond) => {
              const links = linksByCondition.get(cond.condition_id) ?? []
              const assertLinks = links.filter((l) => l.relation === 'asserts')
              const contextLinks = links.filter((l) => l.relation !== 'asserts')

              return (
                <div key={cond.condition_id} className="card p-4 space-y-3 bg-surface-panel">
                  {/* Condition Header */}
                  <div className="flex items-start gap-2.5">
                    <ConditionStatusDot status={cond.status} />
                    <div className="flex-1 min-w-0">
                      <span className="text-xs font-mono font-semibold text-accent">{cond.condition_id}</span>
                      {cond.explanation && (
                        <p className="text-xs text-text-dim mt-0.5 leading-relaxed">{cond.explanation}</p>
                      )}
                    </div>
                  </div>

                  {/* Covering Assertions */}
                  {assertLinks.length > 0 && (
                    <div className="space-y-2 mt-2">
                      <p className="section-label text-emerald-400">Covering assertions</p>
                      {assertLinks.map((link) => {
                        const item = evidenceMap.get(link.evidence_id)
                        if (!item) {
                          return (
                            <p key={link.evidence_id} className="text-xs text-text-muted font-mono">
                              Evidence item {link.evidence_id} not in report.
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

                  {/* Context Evidence */}
                  {contextLinks.length > 0 && (
                    <div className="space-y-2 mt-2">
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

                  {/* Candidate IDs */}
                  {links.length === 0 && cond.candidate_evidence_ids.length > 0 && (
                    <div className="mt-2">
                      <p className="section-label mb-1">Candidates retrieved (no validated link)</p>
                      <ul className="space-y-1 font-mono text-[11px] text-text-muted">
                        {cond.candidate_evidence_ids.slice(0, 5).map((id) => (
                          <li key={id} className="truncate">
                            · {id}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {links.length === 0 && cond.candidate_evidence_ids.length === 0 && (
                    <p className="text-xs text-text-muted italic">No evidence retrieved for this condition.</p>
                  )}

                  {/* Reason code */}
                  {cond.reason_code && (
                    <p className="text-[11px] font-mono text-amber-400 font-medium">
                      Reason: {reasonLabel(cond.reason_code)}
                    </p>
                  )}
                </div>
              )
            })}
          </div>

          {/* Rejected Claims */}
          {rejectedForReq.length > 0 && (
            <div className="space-y-2.5">
              <p className="section-label text-rose-400">Rejected model-proposed links</p>
              <p className="text-xs text-text-muted leading-relaxed">
                These candidate links were proposed by the model but failed deterministic validation (invalid IDs, quote not found, or constraint mismatch).
              </p>
              <div className="space-y-2">
                {rejectedForReq.map((r, i) => (
                  <RejectedClaimRow key={i} claim={r} />
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
