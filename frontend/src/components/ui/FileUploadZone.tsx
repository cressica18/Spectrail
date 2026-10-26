/**
 * FileUploadZone — Refined, tactile drag-and-drop file intake bay.
 * Replaces generic oversized dashed boxes with an engineered, accessible slot.
 */

import { useCallback, useRef, useState } from 'react'
import { formatBytes } from '../../utils/format'

interface Props {
  label: string
  accept: string
  maxBytes: number
  file: File | null
  onFile: (f: File | null) => void
  error?: string | null
  id: string
  hint?: string
  slotNumber?: string
}

export function FileUploadZone({
  label,
  accept,
  maxBytes,
  file,
  onFile,
  error,
  id,
  hint,
  slotNumber,
}: Props) {
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  const validate = useCallback(
    (f: File): string | null => {
      if (f.size > maxBytes) {
        return `File too large: ${formatBytes(f.size)} (max ${formatBytes(maxBytes)})`
      }
      return null
    },
    [maxBytes],
  )

  const handleFile = useCallback(
    (f: File | null) => {
      if (!f) {
        onFile(null)
        return
      }
      const err = validate(f)
      if (err) {
        onFile(null)
      }
      onFile(f)
    },
    [onFile, validate],
  )

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault()
      setDragging(false)
      const f = e.dataTransfer.files[0]
      if (f) handleFile(f)
    },
    [handleFile],
  )

  const onDragOver = (e: React.DragEvent) => {
    e.preventDefault()
    setDragging(true)
  }

  const onDragLeave = () => setDragging(false)

  const onInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    handleFile(e.target.files?.[0] ?? null)
    e.target.value = ''
  }

  const onClick = () => inputRef.current?.click()

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      inputRef.current?.click()
    }
  }

  const handleRemove = (e: React.MouseEvent) => {
    e.stopPropagation()
    onFile(null)
    if (inputRef.current) inputRef.current.value = ''
  }

  // Extensions list for visual badges
  const extensionBadges = accept.split(',').map((ext) => ext.trim())

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <label htmlFor={id} className="text-xs font-mono font-medium text-text-dim flex items-center gap-2">
          {slotNumber && (
            <span className="text-accent font-semibold">{slotNumber}</span>
          )}
          <span>{label}</span>
        </label>
        <span className="text-[11px] font-mono text-text-muted">
          Limit: {formatBytes(maxBytes)}
        </span>
      </div>

      {/* Hidden native input */}
      <input
        ref={inputRef}
        id={id}
        type="file"
        accept={accept}
        className="sr-only"
        aria-label={label}
        onChange={onInputChange}
      />

      {/* Tactile Drop Zone */}
      <div
        role="button"
        tabIndex={0}
        aria-label={`${label} — click or drag to upload`}
        aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
        onClick={onClick}
        onKeyDown={onKeyDown}
        onDrop={onDrop}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        className={`relative rounded-xl border transition-all duration-200 p-4 sm:p-5 cursor-pointer outline-none
          ${error
            ? 'bg-rose-950/20 border-rose-500/50 hover:border-rose-500'
            : dragging
            ? 'bg-accent-dim/15 border-accent shadow-lg shadow-accent/10'
            : file
            ? 'bg-surface border-line-bright hover:border-text-dim'
            : 'bg-surface-panel border-line hover:border-line-bright hover:bg-surface'
          }`}
      >
        {file ? (
          /* Selected File View */
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <div className="w-10 h-10 rounded-lg bg-emerald-500/10 border border-emerald-500/25 flex items-center justify-center flex-shrink-0 text-emerald-400">
                <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                  <path d="M4 4a2 2 0 012-2h5.586a1 1 0 01.707.293l3.414 3.414a1 1 0 01.293.707V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4z" stroke="currentColor" strokeWidth="1.5" />
                  <path d="M7 11.5l2 2 4.5-4.5" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </div>

              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-text truncate max-w-[240px] sm:max-w-md">
                    {file.name}
                  </span>
                  <span className="inline-flex items-center px-1.5 py-0.2 rounded text-[10px] font-mono font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                    Ready
                  </span>
                </div>
                <div className="flex items-center gap-2 text-[11px] font-mono text-text-muted mt-0.5">
                  <span>{formatBytes(file.size)}</span>
                  <span>·</span>
                  <span className="text-accent/90">Click to change</span>
                </div>
              </div>
            </div>

            <button
              type="button"
              onClick={handleRemove}
              className="p-1.5 rounded-md text-text-muted hover:text-rose-400 hover:bg-rose-950/30 transition-colors"
              aria-label={`Remove file ${file.name}`}
              title="Remove file"
            >
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M3 3l10 10M13 3L3 13" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
            </button>
          </div>
        ) : (
          /* Empty Intake View */
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-3.5">
              <div className={`w-10 h-10 rounded-lg flex items-center justify-center flex-shrink-0 transition-colors
                ${dragging
                  ? 'bg-accent/20 text-accent border border-accent/40'
                  : 'bg-surface-lift border border-line text-text-dim'}`}
              >
                <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                  <path d="M10 13V5M6 9l4-4 4 4" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
                  <path d="M3 14v1a2 2 0 002 2h10a2 2 0 002-2v-1" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                </svg>
              </div>

              <div>
                <p className="text-xs text-text font-medium flex items-center gap-1.5">
                  <span>Drop file here or</span>
                  <span className="text-accent font-semibold underline underline-offset-2">browse</span>
                </p>
                <p className="text-[11px] text-text-muted mt-0.5">
                  Drag and drop to mount into verification sandbox
                </p>
              </div>
            </div>

            <div className="flex items-center gap-1.5 flex-wrap justify-end">
              {extensionBadges.map((ext) => (
                <span
                  key={ext}
                  className="px-2 py-0.5 rounded text-[10px] font-mono uppercase font-medium bg-surface-lift border border-line-subtle text-text-dim"
                >
                  {ext.replace('.', '')}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      {hint && !error && (
        <p id={`${id}-hint`} className="text-[11px] text-text-muted leading-relaxed">
          {hint}
        </p>
      )}

      {error && (
        <p id={`${id}-error`} role="alert" className="text-xs text-rose-400 flex items-center gap-1.5 mt-1">
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <circle cx="8" cy="8" r="7" stroke="currentColor" strokeWidth="1.5" />
            <path d="M8 4.5v4.5M8 11.5v.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
          <span>{error}</span>
        </p>
      )}
    </div>
  )
}
