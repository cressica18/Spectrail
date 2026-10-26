/**
 * LandingPage — requirements upload form and example job launcher.
 *
 * File validation:
 * - Requirements: .md or .txt, max 1 MB
 * - Repo ZIP: .zip, max 5 MB
 * These limits come from backend DEFAULT_LIMITS and are enforced on the
 * server too; this is client-side UX only.
 */

import { useCallback, useEffect, useState } from 'react'
import { createExampleJob, createJob, getConfig } from '../api/client'
import { FileUploadZone } from '../components/ui/FileUploadZone'
import type { ApiError, ConfigResponse } from '../types/api'
import { formatBytes } from '../utils/format'

// Conservative defaults; overridden by /api/config
const DEFAULT_MAX_ZIP = 5 * 1024 * 1024
const DEFAULT_MAX_REQ = 1024 * 1024

interface Props {
  onJobCreated: (jobId: string) => void
  onPrivacyPolicy: () => void
}

interface FormErrors {
  requirements?: string
  repoZip?: string
  submit?: string
}

function classifyError(err: ApiError): { message: string; isRetryable: boolean } {
  const msg = err.detail ?? ''
  switch (err.status) {
    case 400:
      return { message: `Invalid request: ${msg}`, isRetryable: false }
    case 401:
      return { message: 'Authentication required. Please check your upload code.', isRetryable: false }
    case 403:
      return { message: `Access denied: ${msg}`, isRetryable: false }
    case 404:
      return { message: 'Resource not found.', isRetryable: false }
    case 409:
      return { message: `Conflict: ${msg}`, isRetryable: false }
    case 413:
      return { message: `File too large: ${msg}`, isRetryable: false }
    case 415:
      return { message: `Unsupported file type: ${msg}`, isRetryable: false }
    case 429:
      return { message: `Rate limit exceeded. Please wait before submitting another job.`, isRetryable: true }
    case 500:
    case 503:
      return { message: msg || 'Server error. Please try again later.', isRetryable: true }
    case 0:
      return { message: 'Network error. Please check your connection and try again.', isRetryable: true }
    default:
      return { message: msg || `Request failed with status ${err.status}`, isRetryable: err.status >= 500 }
  }
}

export function LandingPage({ onJobCreated, onPrivacyPolicy }: Props) {
  const [reqFile, setReqFile] = useState<File | null>(null)
  const [zipFile, setZipFile] = useState<File | null>(null)
  const [errors, setErrors] = useState<FormErrors>({})
  const [uploading, setUploading] = useState(false)
  const [uploadPct, setUploadPct] = useState(0)
  const [exampleLoading, setExampleLoading] = useState(false)
  const [config, setConfig] = useState<ConfigResponse | null>(null)

  // Load config for limits and exec mode banner
  useEffect(() => {
    getConfig().then(setConfig).catch(() => {})
  }, [])

  const maxZip = config?.limits.max_upload_size_bytes ?? DEFAULT_MAX_ZIP
  const maxReq = config?.limits.max_requirements_size_bytes ?? DEFAULT_MAX_REQ

  const validateFiles = useCallback((): FormErrors => {
    const errs: FormErrors = {}
    if (!reqFile) {
      errs.requirements = 'Requirements file is required'
    } else if (reqFile.size > maxReq) {
      errs.requirements = `File too large (max ${formatBytes(maxReq)})`
    }
    if (!zipFile) {
      errs.repoZip = 'Repository ZIP is required'
    } else if (zipFile.size > maxZip) {
      errs.repoZip = `File too large (max ${formatBytes(maxZip)})`
    }
    return errs
  }, [reqFile, zipFile, maxZip, maxReq])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const errs = validateFiles()
    if (Object.keys(errs).length) {
      setErrors(errs)
      return
    }
    setErrors({})
    setUploading(true)
    setUploadPct(0)
    try {
      const res = await createJob(reqFile!, zipFile!, (pct) => setUploadPct(pct))
      onJobCreated(res.job_id)
    } catch (err) {
      const apiErr = err as ApiError
      const { message } = classifyError(apiErr)
      setErrors({ submit: message })
    } finally {
      setUploading(false)
    }
  }

  const handleExample = async () => {
    setExampleLoading(true)
    setErrors({})
    try {
      const res = await createExampleJob()
      onJobCreated(res.job_id)
    } catch (err) {
      const apiErr = err as ApiError
      const { message } = classifyError(apiErr)
      setErrors({ submit: message })
    } finally {
      setExampleLoading(false)
    }
  }

  const execMode = config?.exec_mode ?? 'disabled'
  const execModeColor =
    execMode === 'docker' ? 'text-emerald-400 bg-emerald-950 opacity-30 border-emerald-800 opacity-50'
    : execMode === 'trusted_only' ? 'text-amber-400 bg-amber-950 opacity-30 border-amber-800 opacity-50'
    : 'text-slate-400 bg-slate-950 opacity-50 border-slate-700 opacity-50'

  return (
    <main id="main-content" className="min-h-screen bg-slate-950 flex flex-col">
      {/* Header */}
      <header className="border-b border-slate-800 opacity-60 bg-slate-950 opacity-80 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <svg width="28" height="28" viewBox="0 0 32 32" fill="none" aria-hidden="true">
              <rect width="32" height="32" rx="8" fill="#1a47d6"/>
              <path d="M8 10h10M8 15h14M8 20h8" stroke="white" strokeWidth="2" strokeLinecap="round"/>
              <circle cx="24" cy="20" r="5" fill="none" stroke="#8ab1ff" strokeWidth="2"/>
              <path d="M22 20l1.5 1.5L26 18.5" stroke="#8ab1ff" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
            <span className="font-bold text-lg text-slate-100 tracking-tight">SpecTrail</span>
          </div>
          {config && (
            <span className={`text-xs font-mono px-2.5 py-1 rounded-full border ${execModeColor}`}>
              exec: {execMode}
            </span>
          )}
        </div>
      </header>

      <div className="flex-1 flex flex-col items-center justify-center px-4 sm:px-6 py-16">
        <div className="w-full max-w-2xl space-y-10">
          {/* Hero */}
          <div className="text-center space-y-4">
            <h1 className="text-4xl sm:text-5xl font-bold text-slate-100 tracking-tight leading-tight">
              Requirements{' '}
              <span className="bg-gradient-to-r from-brand-400 to-blue-400 bg-clip-text text-transparent">
                Verification
              </span>
            </h1>
            <p className="text-slate-400 text-lg leading-relaxed max-w-xl mx-auto">
              SpecTrail links your written specifications to source code and test evidence,
              then deterministically reports <span className="text-emerald-400 font-medium">Verified</span>,{' '}
              <span className="text-red-400 font-medium">Failed</span>, or{' '}
              <span className="text-amber-400 font-medium">Unverified</span>.
            </p>

            {/* Status semantics callout */}
            <div className="grid grid-cols-3 gap-3 mt-6 text-left">
              {[
                { status: 'Verified', color: 'emerald', desc: 'Validated assertion evidence + passing test' },
                { status: 'Failed', color: 'red', desc: 'Assertion failure at the linked assertion range' },
                { status: 'Unverified', color: 'amber', desc: 'Insufficient or ambiguous evidence' },
              ].map(({ status, color, desc }) => (
                <div key={status} className={`bg-${color}-950/30 border border-${color}-900/40 rounded-xl p-3`}>
                  <p className={`text-xs font-semibold text-${color}-400 mb-1`}>{status}</p>
                  <p className="text-xs text-slate-500">{desc}</p>
                </div>
              ))}
            </div>
          </div>

          {/* Example project shortcut */}
          <div className="relative">
            <div className="absolute inset-0 flex items-center" aria-hidden="true">
              <div className="w-full border-t border-slate-800" />
            </div>
            <div className="relative flex justify-center">
              <span className="px-3 text-xs text-slate-500 bg-slate-950">or try the built-in example</span>
            </div>
          </div>

          <button
            id="run-example-btn"
            type="button"
            onClick={handleExample}
            disabled={exampleLoading || uploading}
            className="w-full flex items-center justify-center gap-3 px-6 py-4 rounded-xl
              border-2 border-dashed border-slate-700 hover:border-brand-600 hover:bg-brand-950 hover:opacity-20
              transition-colors text-slate-300 hover:text-slate-100 disabled:opacity-50 disabled:cursor-not-allowed"
            aria-busy={exampleLoading}
          >
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="M4 4h4v4H4V4zM4 12h4v4H4v-4zM12 4h4v4h-4V4zM12 12l2 1.5L16 10" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
            <div className="text-left">
              <p className="font-medium text-sm">
                {exampleLoading ? 'Starting example…' : 'Run bundled orders_api example'}
              </p>
              <p className="text-xs text-slate-500">6 requirements · Python FastAPI · Known outcomes</p>
            </div>
          </button>

          {/* Divider */}
          <div className="relative">
            <div className="absolute inset-0 flex items-center" aria-hidden="true">
              <div className="w-full border-t border-slate-800" />
            </div>
            <div className="relative flex justify-center">
              <span className="px-3 text-xs text-slate-500 bg-slate-950">or verify your own project</span>
            </div>
          </div>

          {/* Upload form */}
          <form onSubmit={handleSubmit} className="space-y-5" noValidate aria-label="Submit project for verification">
            <FileUploadZone
              id="requirements-upload"
              label="Requirements file"
              accept=".md,.txt"
              maxBytes={maxReq}
              file={reqFile}
              onFile={setReqFile}
              error={errors.requirements}
              hint="Markdown (.md) or plain text (.txt) · Max 1 MB"
            />

            <FileUploadZone
              id="repo-zip-upload"
              label="Repository ZIP archive"
              accept=".zip"
              maxBytes={maxZip}
              file={zipFile}
              onFile={setZipFile}
              error={errors.repoZip}
              hint={`ZIP archive of your Python project · Max ${formatBytes(maxZip)} compressed · Allowed: .py .md .txt .toml .cfg .ini .json`}
            />

            {/* Upload progress */}
            {uploading && (
              <div aria-live="polite" aria-label={`Uploading: ${uploadPct}%`}>
                <div className="flex justify-between text-xs text-slate-500 mb-1">
                  <span>Uploading…</span>
                  <span className="font-mono">{uploadPct}%</span>
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${uploadPct}%` }} />
                </div>
              </div>
            )}

            {/* Submit error */}
            {errors.submit && (
              <div role="alert" className="bg-red-900 opacity-30 border border-red-800 opacity-50 rounded-lg p-4 text-sm text-red-300">
                {errors.submit}
              </div>
            )}

            <button
              id="verify-btn"
              type="submit"
              disabled={uploading || exampleLoading || !reqFile || !zipFile}
              className="w-full py-3.5 px-6 bg-brand-600 hover:bg-brand-500 disabled:opacity-50
                disabled:cursor-not-allowed text-white font-semibold rounded-xl transition-colors
                focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400 focus-visible:ring-offset-2
                focus-visible:ring-offset-slate-950"
              aria-busy={uploading}
            >
              {uploading ? `Uploading… ${uploadPct}%` : 'Start verification'}
            </button>
          </form>

          {/* Limits note */}
          <p className="text-xs text-slate-500 text-center leading-relaxed">
            Archives are extracted in an isolated sandbox. Max 5 MB compressed · 300 files · 10 directory levels.
            No data is retained after the verification session.
          </p>

          {/* Privacy policy link */}
          <p className="text-center text-xs text-slate-500 mt-6">
            <button
              onClick={onPrivacyPolicy}
              className="text-brand-400 hover:text-brand-300 hover:underline focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-brand-400 rounded"
            >
              Privacy Policy
            </button>
          </p>
        </div>
      </div>
    </main>
  )
}
