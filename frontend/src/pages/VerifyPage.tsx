import { useCallback, useEffect, useState } from 'react'
import { createJob, getConfig, setUploadCode, getUploadCode, cancelJob } from '../api/client'
import { FileUploadZone } from '../components/ui/FileUploadZone'
import { StageProgress } from '../components/ui/StageProgress'
import { useJobPoller } from '../hooks/useJobPoller'
import { Link, useNavigate } from '../router'
import type { ApiError, ConfigResponse } from '../types/api'
import { formatBytes } from '../utils/format'

const DEFAULT_MAX_ZIP = 5 * 1024 * 1024
const DEFAULT_MAX_REQ = 1024 * 1024

interface FormErrors {
  requirements?: string
  repoZip?: string
  submit?: string
}

function classifyError(err: ApiError): { message: string; isRetryable: boolean } {
  const msg = err.detail ?? ''
  switch (err.status) {
    case 400:
      return { message: `Invalid request payload: ${msg}`, isRetryable: false }
    case 401:
      return { message: 'Authentication required. Please enter a valid upload access code.', isRetryable: false }
    case 403:
      return { message: `Access denied: ${msg}`, isRetryable: false }
    case 404:
      return { message: 'Verification resource not found.', isRetryable: false }
    case 409:
      return { message: `Resource conflict: ${msg}`, isRetryable: false }
    case 413:
      return { message: `Upload payload exceeded maximum size limit: ${msg}`, isRetryable: false }
    case 415:
      return { message: `Unsupported file format: ${msg}`, isRetryable: false }
    case 429:
      return { message: 'Rate limit reached. Please wait before submitting another verification job.', isRetryable: true }
    case 500:
    case 503:
      return { message: msg || 'Server error during pipeline initialization.', isRetryable: true }
    case 0:
      return { message: 'Network unreachable. Please check connection and try again.', isRetryable: true }
    default:
      return { message: msg || `Job creation failed with status ${err.status}`, isRetryable: err.status >= 500 }
  }
}

export function VerifyPage() {
  const navigate = useNavigate()
  const [reqFile, setReqFile] = useState<File | null>(null)
  const [zipFile, setZipFile] = useState<File | null>(null)
  const [errors, setErrors] = useState<FormErrors>({})
  const [uploading, setUploading] = useState(false)
  const [uploadPct, setUploadPct] = useState(0)
  const [config, setConfig] = useState<ConfigResponse | null>(null)
  const [uploadCode, setUploadCodeState] = useState<string>(() => getUploadCode())
  const [activeJobId, setActiveJobId] = useState<string | null>(null)

  const { status } = useJobPoller(activeJobId ?? '')

  useEffect(() => {
    getConfig().then(setConfig).catch(() => {})
  }, [])

  // When job completes, automatically navigate to results page
  useEffect(() => {
    if (status?.stage === 'completed' && activeJobId) {
      navigate(`/results/${activeJobId}`)
    }
  }, [status, activeJobId, navigate])

  const handleUploadCodeChange = (code: string) => {
    setUploadCodeState(code)
    setUploadCode(code)
  }

  const maxZip = config?.limits.max_upload_size_bytes ?? DEFAULT_MAX_ZIP
  const maxReq = config?.limits.max_requirements_size_bytes ?? DEFAULT_MAX_REQ

  const validateFiles = useCallback((): FormErrors => {
    const errs: FormErrors = {}
    if (!reqFile) {
      errs.requirements = 'Requirements specification file is required (.md, .txt, or .pdf)'
    } else if (reqFile.size > maxReq) {
      errs.requirements = `Specification exceeds size limit (${formatBytes(maxReq)})`
    }
    if (!zipFile) {
      errs.repoZip = 'Repository ZIP archive is required (.zip)'
    } else if (zipFile.size > maxZip) {
      errs.repoZip = `Archive exceeds size limit (${formatBytes(maxZip)})`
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
      setActiveJobId(res.job_id)
    } catch (err) {
      const apiErr = err as ApiError
      const { message } = classifyError(apiErr)
      setErrors({ submit: message })
    } finally {
      setUploading(false)
    }
  }

  const handleResetVerification = async () => {
    if (activeJobId && status && !['completed', 'failed'].includes(status.stage)) {
      try {
        await cancelJob(activeJobId)
      } catch {
        // Non-fatal
      }
    }
    setActiveJobId(null)
    setReqFile(null)
    setZipFile(null)
    setErrors({})
    setUploadPct(0)
  }

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-10">
      {/* Header */}
      <div className="border-b border-line pb-6 flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-0.5 rounded text-[10px] font-mono font-semibold bg-cyan-950/60 border border-cyan-800/60 text-cyan-300 uppercase tracking-wider">
              Verification Intake Bay
            </span>
            <span className="text-xs font-mono text-text-muted">Direct Codebase Analysis</span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-display font-bold text-text tracking-tight">
            Verify Repository
          </h1>
          <p className="text-text-dim text-sm max-w-2xl font-sans">
            Upload a requirements specification and a Python repository ZIP. SpecTrail indexes your code, runs your tests in an isolated Docker container, and generates a deterministic proof report linking each requirement to its evidence.
          </p>
          {/* Python-only notice */}
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-line-bright bg-surface text-xs font-mono text-text-muted">
            <span className="text-teal-400">🐍</span>
            <span>Python repositories only — pytest test suite required for test execution</span>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <Link
            to="/demo"
            className="px-4 py-2 rounded-lg border border-line bg-surface hover:bg-surface-lift text-xs font-mono text-text-dim hover:text-white transition-colors"
          >
            ← Try orders_api Demo First
          </Link>
        </div>
      </div>

      {/* ───── State 1: Active In-Flight Pipeline Execution ───── */}
      {activeJobId ? (
        <div className="card p-8 bg-surface-panel/90 border-line-bright space-y-6 shadow-xl">
          <div className="flex items-center justify-between border-b border-line pb-4">
            <div className="flex items-center gap-3">
              <span className="w-2.5 h-2.5 rounded-full bg-accent animate-ping" />
              <div>
                <h2 className="text-base font-display font-bold text-text">
                  Verifying Requirements…
                </h2>
                <p className="text-xs font-mono text-text-muted">
                  Job ID: <code className="text-accent font-semibold">{activeJobId}</code>
                </p>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <button
                onClick={() => navigate(`/results/${activeJobId}`)}
                className="btn-primary px-4 py-2 text-xs font-mono font-semibold"
              >
                Go to Results View →
              </button>
              <button
                onClick={handleResetVerification}
                className="text-xs font-mono text-text-muted hover:text-text px-2 py-1"
              >
                Cancel / New
              </button>
            </div>
          </div>

          <StageProgress
            stage={status?.stage ?? 'running_tests'}
            progress={status?.progress ?? 0.5}
            error={status?.error}
            onCancel={handleResetVerification}
          />

          {status?.stage === 'failed' && (
            <div className="p-4 rounded-lg bg-failed/15 border border-failed-border text-xs font-mono text-failed">
              Pipeline Failed: {status.error || 'Verification encountered an error.'}
            </div>
          )}
        </div>
      ) : (
        /* ───── State 2: Intake Form ───── */
        <form onSubmit={handleSubmit} className="card p-6 sm:p-8 bg-surface-panel/90 border-line space-y-8" noValidate aria-label="Submit project for verification">
          {/* Upload code input — only shown when server requires it */}
          {config?.upload_code_required && (
            <div className="p-4 rounded-lg bg-surface border border-line-bright space-y-2">
              <label
                htmlFor="upload-code-input"
                className="block text-xs font-mono font-semibold text-text"
              >
                Upload Access Code Required
              </label>
              <p className="text-xs text-text-muted font-sans">
                This deployment requires an authorized access code to execute verification jobs.
              </p>
              <input
                id="upload-code-input"
                type="password"
                autoComplete="off"
                placeholder="Enter access code…"
                value={uploadCode}
                onChange={(e) => handleUploadCodeChange(e.target.value)}
                className="w-full bg-surface-panel border border-line rounded px-3 py-2 text-sm font-mono text-text placeholder-text-muted focus:outline-none focus:border-accent transition-colors"
              />
            </div>
          )}

          {/* Dual Dropzone Slots */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <FileUploadZone
              id="requirements-upload"
              slotNumber="01"
              label="Requirements Specification"
              accept=".md,.txt,.pdf"
              maxBytes={maxReq}
              file={reqFile}
              onFile={setReqFile}
              error={errors.requirements}
              hint={`Markdown (.md), plain text (.txt), or PDF specification (up to ${formatBytes(maxReq)}).`}
            />

            <FileUploadZone
              id="repo-zip-upload"
              slotNumber="02"
              label="Repository ZIP Archive"
              accept=".zip"
              maxBytes={maxZip}
              file={zipFile}
              onFile={setZipFile}
              error={errors.repoZip}
              hint={`ZIP archive containing Python source code and test suite (max ${formatBytes(maxZip)}).`}
            />
          </div>

          {/* Upload progress indicator */}
          {uploading && (
            <div className="bg-surface border border-line rounded-lg p-4 space-y-2" aria-live="polite" aria-label={`Uploading: ${uploadPct}%`}>
              <div className="flex justify-between text-xs font-mono">
                <span className="text-text font-medium">Streaming payload to sandbox…</span>
                <span className="text-accent">{uploadPct}%</span>
              </div>
              <div className="progress-track h-2">
                <div className="progress-fill" style={{ width: `${uploadPct}%` }} />
              </div>
            </div>
          )}

          {/* Error banner */}
          {errors.submit && (
            <div role="alert" className="p-4 rounded-lg bg-failed/15 border border-failed-border text-xs font-mono text-failed space-y-1">
              <span className="font-bold">Submission Error: </span>
              <span>{errors.submit}</span>
            </div>
          )}

          {/* Ingestion Constraints and Submit Button */}
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4 pt-4 border-t border-line">
            <div className="text-xs font-mono text-text-muted leading-relaxed">
              <span>Security parameters: </span>
              <span className="text-text-dim">Ephemeral disk storage • 1-hour TTL • Isolated Docker container</span>
            </div>

            <button
              id="verify-btn"
              type="submit"
              disabled={uploading || !reqFile || !zipFile}
              className="btn-primary w-full sm:w-auto px-8 py-3.5 font-mono text-xs font-semibold tracking-tight flex items-center justify-center gap-2"
              aria-busy={uploading}
            >
              {uploading ? (
                <>
                  <svg className="animate-spin h-4 w-4 text-ink" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                  </svg>
                  <span>Uploading… {uploadPct}%</span>
                </>
              ) : (
                <>
                  <span>Start Forensic Verification</span>
                  <span className="text-ink">→</span>
                </>
              )}
            </button>
          </div>
        </form>
      )}

      {/* Helpful Instructions Deck */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 pt-4">
        <div className="card p-5 bg-surface-panel/60 border-line space-y-2">
          <span className="text-xs font-mono text-accent font-semibold">1. Prepare your specification</span>
          <p className="text-xs text-text-dim leading-relaxed font-sans">
            List acceptance criteria as numbered headings or bullet points (e.g. <code className="text-accent">REQ-001</code>, <code className="text-accent">Condition 1.1</code>). Accepts Markdown, plain text, or PDF. No special format required.
          </p>
        </div>

        <div className="card p-5 bg-surface-panel/60 border-line space-y-2">
          <span className="text-xs font-mono text-teal-400 font-semibold">2. Package your Python repository</span>
          <p className="text-xs text-text-dim leading-relaxed font-sans">
            ZIP your source files and a <code className="text-text">tests/</code> folder with <code className="text-text">test_*.py</code> files. Skip build artifacts like <code className="text-text">__pycache__</code> and <code className="text-text">.venv</code>. <strong className="text-text-muted">Python + pytest only.</strong>
          </p>
        </div>

        <div className="card p-5 bg-surface-panel/60 border-line space-y-2">
          <span className="text-xs font-mono text-cyan-400 font-semibold">3. Interpret the results</span>
          <p className="text-xs text-text-dim leading-relaxed font-sans">
            Each requirement gets a <strong className="text-verified">Verified</strong>, <strong className="text-failed">Failed</strong>, or <strong className="text-unverified">Unverified</strong> verdict backed by verbatim assertion quotes and test execution traces. <Link to="/docs#verdicts" className="text-accent hover:underline">Learn about verdicts →</Link>
          </p>
        </div>
      </div>
    </div>
  )
}
