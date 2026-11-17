/**
 * EvidenceDrawer — Forensic Requirement Evidence Inspector Panel.
 *
 * Shows requirement definition & acceptance conditions, validated covering
 * assertions (with exact code quote & line ranges), contextual evidence
 * references, deterministically rejected model claims with reason codes,
 * and safe preformatted source code excerpts (never innerHTML).
 *
 * Focus-trapped & ESC key accessible.
 *
 * Supports both requirement-level display (existing behavior) and graph node
 * selection display (new: conditions, evidence items, tests, assertions,
 * test results, verdicts).
 */

import { useState, useEffect, useRef } from 'react'
import type {
  EvidenceItem,
  RejectedClaim,
  Report,
  RequirementVerification,
  TraceNode,
  ValidatedLink,
} from '../types/api'
import { ConditionStatusDot } from './ui/ConditionStatusDot'
import { SourceExcerpt } from './ui/SourceExcerpt'
import { StatusBadge } from './ui/StatusBadge'
import { evidenceKindLabel, lineRangeText, reasonLabel } from '../utils/format'

interface Props {
  req?: RequirementVerification
  report: Report
  node?: TraceNode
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
          <span
            className={`text-[10px] px-1.5 py-0.5 rounded font-tech font-medium flex-shrink-0
              ${item.kind === 'test'
                ? 'bg-surface-lift text-text-muted border border-line-subtle'
                : item.kind === 'symbol'
                ? 'bg-surface-lift text-text-muted border border-line-subtle'
                : 'bg-surface-lift text-text-muted border border-line'}`}
          >
            {evidenceKindLabel(item.kind)}
          </span>

          <span className="font-tech text-[11px] text-text-dim truncate font-medium" title={item.id}>
            {item.qualname ?? item.path}
            {item.start_line != null && (
              <span className="text-text-muted ml-1 font-normal">
                {lineRangeText(item.start_line, item.end_line)}
              </span>
            )}
          </span>
        </div>

        <div className="flex items-center gap-2 flex-shrink-0">
          {link && (
            <span
              className={`text-[11px] font-tech font-semibold px-2 py-0.5 rounded ${
                isContext
                  ? 'bg-surface text-text-muted border border-line-subtle'
                  : 'bg-verified-bg text-verified-soft border border-verified-border'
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
          {link?.assertion_quote && !isContext && (
            <div className="rounded-lg bg-surface border border-line p-3 space-y-1.5">
              <p className="section-label">Validated assertion quote</p>
              <pre className="text-xs font-tech text-text-dim whitespace-pre-wrap break-words leading-relaxed">
                {link.assertion_quote}
              </pre>
              {link.line_range && (
                <p className="text-[11px] font-tech text-text-muted">
                  Lines {link.line_range[0]}–{link.line_range[1]}
                </p>
              )}
            </div>
          )}

          {isContext && (
            <p className="text-xs text-text-muted italic bg-surface-panel p-2.5 rounded-lg border border-line-subtle">
              This item provides contextual evidence (implementation or documentation) — it is{' '}
              <strong className="font-medium text-text-dim">not</strong> a covering test assertion.
            </p>
          )}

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

          {item.docstring && (
            <div>
              <p className="section-label mb-1">Docstring</p>
              <pre className="text-xs text-text-dim font-tech whitespace-pre-wrap bg-surface-panel p-3 rounded-lg border border-line leading-relaxed">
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
    <div className="flex items-start gap-3 text-xs font-tech bg-failed-bg border border-failed-border rounded-lg p-3">
      <div className="flex-1 min-w-0 space-y-0.5">
        <span className="font-tech text-[11px] font-semibold text-text-dim truncate block">{claim.evidence_id}</span>
        <span className="text-failed-soft block font-tech text-xs">
          {claim.reason_code}: {claim.detail}
        </span>
      </div>
    </div>
  )
}

interface StatusConfig {
  fill: string
  text: string
  border: string
}

const STATUS_CONFIG: Record<string, StatusConfig> = {
  Verified:   { fill: 'bg-verified-bg', text: 'text-verified-soft', border: 'border-verified-border' },
  Failed:     { fill: 'bg-failed-bg', text: 'text-failed-soft', border: 'border-failed-border' },
  Unverified: { fill: 'bg-unverified-bg', text: 'text-unverified-soft', border: 'border-unverified-border' },
  PASSED:     { fill: 'bg-verified-bg', text: 'text-verified-soft', border: 'border-verified-border' },
  FAILED:     { fill: 'bg-failed-bg', text: 'text-failed-soft', border: 'border-failed-border' },
  CONFLICT:   { fill: 'bg-unverified-bg', text: 'text-unverified-soft', border: 'border-unverified-border' },
  UNRESOLVED: { fill: 'bg-unverified-bg', text: 'text-unverified-soft', border: 'border-unverified-border' },
}

function getStatusConfig(status: string | null): StatusConfig {
  if (!status) return { fill: 'bg-surface-panel', text: 'text-text-muted', border: 'border-line' }
  return STATUS_CONFIG[status] ?? { fill: 'bg-surface-panel', text: 'text-text-muted', border: 'border-line' }
}

export function EvidenceDrawer({ req, report, node, onClose }: Props) {
  const linksByCondition = new Map<string, ValidatedLink[]>()
  for (const link of report.validated_links) {
    if (!linksByCondition.has(link.condition_id)) {
      linksByCondition.set(link.condition_id, [])
    }
    linksByCondition.get(link.condition_id)!.push(link)
  }

  const conditionIds = new Set(req?.conditions.map((c) => c.condition_id) ?? [])
  const rejectedForReq = report.rejected_claims.filter((r) =>
    conditionIds.has(r.condition_id),
  )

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

  if (node) {
    return renderNodeDetail(node, onClose)
  }

  return renderRequirementView({
    req: req!,
    report,
    linksByCondition,
    rejectedForReq,
    panelRef,
    onClose,
  })
}

function renderNodeDetail(node: TraceNode, onClose: () => void): JSX.Element {
  const meta = node.metadata

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Evidence for ${node.id}`}
      className="fixed inset-0 z-50 flex"
    >
      <div
        className="absolute inset-0 bg-ink/80 backdrop-blur-sm transition-opacity cursor-pointer"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        className="relative ml-auto w-full max-w-2xl bg-surface border-l border-line flex flex-col h-full shadow-2xl z-10"
      >
        <div className="flex items-center justify-between gap-3 px-6 py-4 border-b border-line bg-surface-panel/80 flex-shrink-0">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <span className="font-tech text-[11px] font-semibold text-accent">{node.id}</span>
              {node.status && (
                <span
                  className={`px-1.5 py-0.5 rounded text-[10px] font-tech ${getStatusConfig(node.status).fill} ${getStatusConfig(node.status).text} ${getStatusConfig(node.status).border}`}
                  title={`Status: ${node.status}`}
                >
                  {node.status}
                </span>
              )}
            </div>
            <h2 className="text-base font-semibold text-text truncate">{node.label}</h2>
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
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
            <div className="bg-surface-panel rounded-xl border border-line p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <p className="section-label">Node Details</p>
              <span className="text-[10px] font-tech text-text-muted">{node.type}</span>
            </div>
            <div className="space-y-2">
              <div className="flex items-start gap-2">
                <span className="text-[10px] font-tech text-text-muted">ID:</span>
                <span className="text-[11px] font-tech text-text truncate block max-w-full">{node.id}</span>
              </div>
              <div className="flex items-start gap-2">
                <span className="text-[10px] font-tech text-text-muted">Label:</span>
                <span className="text-[11px] font-tech text-text">{node.label}</span>
              </div>
              <div className="flex items-start gap-2">
                <span className="text-[10px] font-tech text-text-muted">Status:</span>
                <span className="text-[11px] font-tech text-text">{node.status ?? '—'}</span>
              </div>
            </div>

            {Object.entries(meta).length > 0 && (
              <div className="mt-3 border-t border-line pt-3">
                <div className="space-y-1">
                  {Object.entries(meta).map(([key, value]) => {
                    const displayKey = key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
                    let displayValue: string = ''
                    if (Array.isArray(value)) {
                      displayValue = value.join(', ')
                    } else if (value === null || value === undefined) {
                      displayValue = '—'
                    } else {
                      displayValue = String(value)
                    }
                    return (
                      <div key={key} className="flex items-start gap-2">
                        <span className="text-[10px] font-tech text-text-muted flex-shrink-0">{displayKey}:</span>
                        <span className="text-[11px] font-tech text-text break-all">{displayValue}</span>
                      </div>
                    )
                  })}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

function renderRequirementView({
  req,
  report,
  linksByCondition,
  rejectedForReq,
  panelRef,
  onClose,
}: {
  req: RequirementVerification
  report: Report
  linksByCondition: Map<string, ValidatedLink[]>
  rejectedForReq: RejectedClaim[]
  panelRef: React.RefObject<HTMLDivElement>
  onClose: () => void
}) {
  const evidenceMap = new Map<string, EvidenceItem>(
    report.evidence_items.map((e) => [e.id, e]),
  )

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Evidence for ${req.req_id}: ${req.title}`}
      className="fixed inset-0 z-50 flex"
    >
      <div
        className="absolute inset-0 bg-ink/80 backdrop-blur-sm transition-opacity cursor-pointer"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        ref={panelRef}
        tabIndex={-1}
        className="relative ml-auto w-full max-w-2xl bg-surface border-l border-line flex flex-col h-full shadow-2xl z-10"
      >
        <div className="flex items-center justify-between gap-3 px-6 py-4 border-b border-line bg-surface-panel/80 flex-shrink-0">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <span className="font-tech text-[11px] font-semibold text-accent">{req.req_id}</span>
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
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          <div className="bg-surface-panel rounded-xl border border-line p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <p className="section-label">Verification Result</p>
              <StatusBadge status={req.status} size="sm" />
            </div>

            {req.reason_code && (
              <p className="text-xs font-tech font-semibold text-text-dim">{reasonLabel(req.reason_code)}</p>
            )}
            {req.explanation && (
              <p className="text-xs text-text-dim leading-relaxed">{req.explanation}</p>
            )}
            {req.suspected_issue && (
              <p className="text-xs text-text-dim italic font-tech mt-1">{req.suspected_issue}</p>
            )}
          </div>

          <div className="space-y-4">
            <p className="section-label">Acceptance Conditions &amp; Proof</p>
            {req.conditions.map((cond) => {
              const links = linksByCondition.get(cond.condition_id) ?? []
              const assertLinks = links.filter((l) => l.relation === 'asserts')
              const contextLinks = links.filter((l) => l.relation !== 'asserts')

              return (
                <div key={cond.condition_id} className="card p-4 space-y-3 bg-surface-panel">
                  <div className="flex items-start gap-2.5">
                    <ConditionStatusDot status={cond.status} />
                    <div className="flex-1 min-w-0">
                      <span className="font-tech text-[11px] font-semibold text-accent">{cond.condition_id}</span>
                      {cond.explanation && (
                        <p className="text-xs text-text-dim mt-0.5 leading-relaxed">{cond.explanation}</p>
                      )}
                    </div>
                  </div>

                  {assertLinks.length > 0 && (
                    <div className="space-y-2 mt-2">
                      <p className="section-label">Covering assertions</p>
                      {assertLinks.map((link) => {
                        const item = evidenceMap.get(link.evidence_id)
                        if (!item) {
                          return (
                            <p key={link.evidence_id} className="text-xs text-text-muted font-tech">
                              Evidence item {link.evidence_id} not in report.
                            </p>
                          )
                        }
                        return (
                          <EvidenceItemCard key={link.evidence_id} item={item} link={link} isContext={false} />
                        )
                      })}
                    </div>
                  )}

                  {contextLinks.length > 0 && (
                    <div className="space-y-2 mt-2">
                      <p className="section-label">Context evidence</p>
                      {contextLinks.map((link) => {
                        const item = evidenceMap.get(link.evidence_id)
                        if (!item) return null
                        return (
                          <EvidenceItemCard key={link.evidence_id} item={item} link={link} isContext />
                        )
                      })}
                    </div>
                  )}

                  {links.length === 0 && cond.candidate_evidence_ids.length > 0 && (
                    <div className="mt-2">
                      <p className="section-label mb-1">Candidates retrieved (no validated link)</p>
                      <ul className="space-y-1 font-tech text-[11px] text-text-muted">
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

                  {cond.reason_code && (
                    <p className="text-[11px] font-tech text-text-dim">
                      Reason: {reasonLabel(cond.reason_code)}
                    </p>
                  )}
                </div>
              )
            })}
          </div>

          {rejectedForReq.length > 0 && (
            <div className="space-y-2.5">
              <p className="section-label">Rejected model-proposed links</p>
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
