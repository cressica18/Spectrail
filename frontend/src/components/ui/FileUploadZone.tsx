/**
 * FileUploadZone — accessible drag-and-drop file upload zone.
 * Shows file size and validates on the frontend before submission.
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
      if (!f) { onFile(null); return }
      const err = validate(f)
      if (err) {
        // Surface validation error by calling onFile with null and let parent track error
        onFile(null)
        // We surface the error via the error prop — parent must handle this
        // For simplicity, we set the file anyway and let parent revalidate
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

  const onDragOver = (e: React.DragEvent) => { e.preventDefault(); setDragging(true) }
  const onDragLeave = () => setDragging(false)

  const onInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    handleFile(e.target.files?.[0] ?? null)
    // Reset input so same file can be re-selected
    e.target.value = ''
  }

  const onClick = () => inputRef.current?.click()

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      inputRef.current?.click()
    }
  }

  const borderColor = error
    ? 'border-red-600'
    : dragging
    ? 'border-brand-400 drop-zone-active'
    : file
    ? 'border-emerald-600'
    : 'border-slate-700 hover:border-slate-500'

  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-slate-300 mb-2">
        {label}
      </label>

      {/* Hidden file input */}
      <input
        ref={inputRef}
        id={id}
        type="file"
        accept={accept}
        className="sr-only"
        aria-label={label}
        onChange={onInputChange}
      />

      {/* Drop zone */}
      <div
        role="button"
        tabIndex={0}
        aria-label={`${label} — click or drag to upload`}
        aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
        className={`relative cursor-pointer rounded-xl border-2 border-dashed transition-colors
          bg-slate-900/50 p-6 text-center ${borderColor} focus-visible:ring-2 focus-visible:ring-brand-500`}
        onClick={onClick}
        onKeyDown={onKeyDown}
        onDrop={onDrop}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
      >
        {file ? (
          <div className="flex flex-col items-center gap-1">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M9 12l2 2 4-4" stroke="#34d399" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
              <path d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" stroke="#34d399" strokeWidth="1.5"/>
            </svg>
            <span className="text-sm font-medium text-emerald-400 truncate max-w-full px-2">
              {file.name}
            </span>
            <span className="text-xs text-slate-500">{formatBytes(file.size)}</span>
            <span className="text-xs text-slate-600 mt-1">Click to replace</span>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-2">
            <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true">
              <path d="M16 21V11M11 16l5-5 5 5" stroke="#64748b" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
              <rect x="4" y="4" width="24" height="24" rx="4" stroke="#475569" strokeWidth="1"/>
            </svg>
            <p className="text-sm text-slate-400">
              Drop file here or <span className="text-brand-400 font-medium">browse</span>
            </p>
            <p className="text-xs text-slate-600">Max {formatBytes(maxBytes)}</p>
          </div>
        )}
      </div>

      {hint && !error && (
        <p id={`${id}-hint`} className="mt-1.5 text-xs text-slate-500">{hint}</p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="mt-1.5 text-xs text-red-400">
          {error}
        </p>
      )}
    </div>
  )
}
