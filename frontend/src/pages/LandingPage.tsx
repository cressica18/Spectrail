/**
 * LandingPage — SpecTrail Forensic Requirements Verification Console.
 *
 * Provides:
 * - Technical editorial hero with clear 5-stage verification context
 * - Prominently featured Evidence Investigation Map
 * - High-visibility bundled example launcher (orders_api golden dataset)
 * - Refined dual-slot drag-and-drop project intake bay
 * - Deterministic proof semantics guide (Verified / Failed / Unverified)
 */

import { useCallback, useEffect, useState } from 'react'
import { createExampleJob, createJob, getConfig, setUploadCode, getUploadCode } from '../api/client'
import { FileUploadZone } from '../components/ui/FileUploadZone'
import { EvidenceFlowVisualization } from '../components/EvidenceFlowVisualization'
import type { ApiError, ConfigResponse } from '../types/api'
import { formatBytes } from '../utils/format'

const DEFAULT_MAX_ZIP = 5 * 1024 * 1024
const DEFAULT_MAX_REQ = 1024 * 1024

interface Props {
  onJobCreated: (jobId: string) => void
  onPrivacyPolicy: () => void
  initialError?: string | null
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
      return { message: `Invalid request payload: ${msg}`, isRetryable: false }
    case 401:
      return { message: 'Authentication required. Please check your upload access code.', isRetryable: false }
    case 403:
      return { message: `Access denied: ${msg}`, isRetryable: false }
    case 404:
      return { message: 'Verification resource not found.', isRetryable: false }
    case 409:
      return { message: `Resource conflict: ${msg}`, isRetryable: false }
    case 413:
      return { message: `Upload payload exceeded limit: ${msg}`, isRetryable: false }
    case 415:
      return { message: `Unsupported file format: ${msg}`, isRetryable: false }
    case 429:
      return { message: 'Rate limit reached. Please wait before submitting another job.', isRetryable: true }
    case 500:
    case 503:
      return { message: msg || 'Server error during pipeline initialization.', isRetryable: true }
    case 0:
      return { message: 'Network unreachable. Please check connection and try again.', isRetryable: true }
    default:
      return { message: msg || `Job creation failed with status ${err.status}`, isRetryable: err.status >= 500 }
  }
}

export function LandingPage({ onJobCreated, onPrivacyPolicy, initialError }: Props) {
  const [reqFile, setReqFile] = useState<File | null>(null)
  const [zipFile, setZipFile] = useState<File | null>(null)
  const [errors, setErrors] = useState<FormErrors>(initialError ? { submit: initialError } : {})
  const [uploading, setUploading] = useState(false)
  const [uploadPct, setUploadPct] = useState(0)
  const [exampleLoading, setExampleLoading] = useState(false)
  const [config, setConfig] = useState<ConfigResponse | null>(null)
  // Upload code: shown only when server requires it (upload_code_required: true)
  const [uploadCode, setUploadCodeState] = useState<string>(() => getUploadCode())

  useEffect(() => {
    getConfig().then(setConfig).catch(() => {})
  }, [])

  // Sync upload code to sessionStorage whenever it changes
  const handleUploadCodeChange = (code: string) => {
    setUploadCodeState(code)
    setUploadCode(code)
  }

  const maxZip = config?.limits.max_upload_size_bytes ?? DEFAULT_MAX_ZIP
  const maxReq = config?.limits.max_requirements_size_bytes ?? DEFAULT_MAX_REQ

  const validateFiles = useCallback((): FormErrors => {
    const errs: FormErrors = {}
    if (!reqFile) {
      errs.requirements = 'Requirements specification file is required (.md or .txt)'
    } else if (reqFile.size > maxReq) {
      errs.requirements = `Specification exceeds limit (${formatBytes(maxReq)})`
    }
    if (!zipFile) {
      errs.repoZip = 'Repository ZIP archive is required (.zip)'
    } else if (zipFile.size > maxZip) {
      errs.repoZip = `Archive exceeds limit (${formatBytes(maxZip)})`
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

  return (
    <main id="main-content" className="min-h-screen bg-ink flex flex-col relative text-text">
      {/* Subtle topographic background motion */}
      <div className="bg-motion" aria-hidden="true">
        <div className="topo-motion" />
      </div>
      {/* Fine grain texture for surface depth */}
      <div className="grain-overlay" aria-hidden="true" />

      {/* Engineering Navigation Bar */}
      <header className="border-b border-line bg-ink/90 backdrop-blur-md sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3.5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            {/* Precision Logo Mark */}
            <div className="w-8 h-8 rounded-lg bg-surface border border-line flex items-center justify-center text-accent">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true" className="text-accent">
                <rect x="3" y="3" width="18" height="18" rx="4" stroke="currentColor" strokeWidth="1.75" />
                <path d="M7 8h10M7 12h6M7 16h8" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
                <circle cx="16" cy="14" r="3" stroke="currentColor" strokeWidth="1.5" />
                <path d="M15 14l1 1 2-2" stroke="currentColor" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
            <div>
              <span className="font-display font-bold text-base tracking-tight text-text">SpecTrail</span>
              <span className="hidden sm:inline-block ml-2 font-tech text-[10px] px-2 py-0.5 rounded border border-line-subtle bg-surface-lift text-text-muted">
                Deterministic Verifier
              </span>
            </div>
          </div>

          <div className="flex items-center gap-4 text-xs font-tech">
            <span className="hidden md:flex items-center gap-1.5 text-text-muted">
              <span className="w-1.5 h-1.5 rounded-full bg-text-faint" />
              <span>Analysis Ready</span>
            </span>
            <button
              onClick={onPrivacyPolicy}
              className="text-text-muted hover:text-text transition-colors py-1 px-2 rounded hover:bg-surface-lift"
            >
              Privacy Policy
            </button>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <div className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-10 sm:py-14 space-y-12 z-10">
        {/* Editorial Hero */}
        <div className="space-y-6 max-w-3xl">
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-md border border-line bg-surface font-mono text-[11px] text-text-dim">
            <span className="text-accent font-bold">ST-PIPELINE</span>
            <span className="text-text-muted">/</span>
            <span>Requirements → Code AST → Pytest → Evidence → Verdict</span>
          </div>

          <h1 className="text-3xl sm:text-5xl font-display font-bold text-text tracking-tight leading-[1.12]">
            Verify requirements against{' '}
            <span className="text-accent underline decoration-accent/30 underline-offset-8">
              source code and test evidence
            </span>
          </h1>

          <p className="text-text-dim text-base sm:text-lg leading-relaxed">
            SpecTrail eliminates hallucinated confidence. Written specifications are extracted into acceptance criteria, linked directly to AST symbols, verified with network-isolated test suites, and evaluated using strict deterministic proof gates.
          </p>

          {/* Technical Metric Chips */}
          <div className="flex items-center gap-2 flex-wrap pt-1 text-xs font-mono text-text-muted">
            <span className="px-2.5 py-1 rounded-md border border-line bg-surface-panel">
              Python 3.11 AST Inspector
            </span>
            <span className="px-2.5 py-1 rounded-md border border-line bg-surface-panel">
              Isolated Docker Runner
            </span>
            <span className="px-2.5 py-1 rounded-md border border-line bg-surface-panel">
              Exact Line Quote Match
            </span>
            <span className="px-2.5 py-1 rounded-md border border-line bg-surface-panel text-accent">
              0% Hallucinated Verdicts
            </span>
          </div>
        </div>

        {/* Quickstart Hero Action Card: orders_api */}
        <div className="card p-5 sm:p-6 border-line surface-card-hover">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-5">
            <div className="space-y-1.5 max-w-xl">
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded text-[10px] font-tech font-medium bg-surface-lift border border-line-subtle text-text-muted">
                  Quickstart Benchmark
                </span>
                <span className="text-xs font-tech text-text-muted">Python FastAPI Suite</span>
              </div>
              <h2 className="text-lg font-display font-bold text-text">
                Run bundled orders_api example
              </h2>
              <p className="text-xs text-text-muted leading-relaxed">
                6 requirements, 5 test cases, and 1 intentional payment guard defect (REQ-002 fails at line 84 because unpaid orders are shipped without payment authorization check).
              </p>
            </div>

            <button
              id="run-example-btn"
              type="button"
              onClick={handleExample}
              disabled={exampleLoading || uploading}
              className="btn-primary flex-shrink-0 w-full sm:w-auto px-6 py-3 font-tech text-[11px] font-semibold tracking-tight"
              aria-busy={exampleLoading}
            >
              {exampleLoading ? (
                <>
                  <svg className="animate-spin -ml-1 mr-2 h-4 w-4 text-ink" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                  </svg>
                  <span>Initializing Pipeline…</span>
                </>
              ) : (
                <>
                  <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
                    <path d="M4 2.5l9 5.5-9 5.5V2.5z" />
                  </svg>
                  <span>Run bundled orders_api example</span>
                </>
              )}
            </button>
          </div>
        </div>

        {/* Evidence Investigation Map (Centerpiece) */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <p className="section-label">Architecture Visualization</p>
              <h2 className="text-xl font-display font-bold text-text">Evidence Investigation Map</h2>
            </div>
            <span className="text-xs font-tech text-text-muted hidden sm:inline-block">
              Interactive Signal Traversal
            </span>
          </div>

          <EvidenceFlowVisualization
            ariaLabel="SpecTrail evidence-tracing flow: Requirements to Source Code to Tests to Evidence to Verification"
          />
        </section>

        {/* Deterministic Verdict Semantics Guide */}
        <section className="space-y-4">
          <div className="border-b border-line pb-2">
            <p className="section-label">Evaluation Gates</p>
            <h2 className="text-lg font-display font-bold text-text">Deterministic Verification Semantics</h2>
          </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* Verified */}
            <div className="card p-4 sm:p-5 border-line surface-card space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-tech text-[11px] font-semibold text-verified-soft flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full" style={{ backgroundColor: '#78C8B0' }} />
                  Verified
                </span>
                <span className="text-[11px] font-tech text-text-muted bg-surface-lift border border-line-subtle px-2 py-0.5 rounded">
                  Proof Verified
                </span>
              </div>
              <p className="text-xs text-text-dim leading-relaxed">
                Requires confirmed AST symbol link, validated test assertion quote, and passing pytest outcome. Model suggestions are never treated as authoritative without proof.
              </p>
            </div>

            {/* Failed */}
            <div className="card p-4 sm:p-5 border-line surface-card space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-tech text-[11px] font-semibold text-failed-soft flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full" style={{ backgroundColor: '#D991A5' }} />
                  Failed
                </span>
                <span className="text-[11px] font-tech text-text-muted bg-surface-lift border border-line-subtle px-2 py-0.5 rounded">
                  Defect Detected
                </span>
              </div>
              <p className="text-xs text-text-dim leading-relaxed">
                Concrete assertion failure pinpointed to exact file and line number in the linked test suite. The defect is documented with actual pytest trace diffs.
              </p>
            </div>

            {/* Unverified */}
            <div className="card p-4 sm:p-5 border-line surface-card space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-tech text-[11px] font-semibold text-unverified-soft flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full" style={{ backgroundColor: '#B4A5E8' }} />
                  Unverified
                </span>
                <span className="text-[11px] font-tech text-text-muted bg-surface-lift border border-line-subtle px-2 py-0.5 rounded">
                  Missing Proof
                </span>
              </div>
              <p className="text-xs text-text-dim leading-relaxed">
                Assigned when evidence is insufficient, tests are missing, timeouts occur, or ambiguity blocks verification. Categorized with machine-readable reason codes.
              </p>
            </div>
          </div>
        </section>

        {/* Custom Project Upload Workspace */}
        <section className="card p-6 sm:p-8 bg-surface border-line space-y-6">
          <div className="border-b border-line pb-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <p className="section-label">Mount Custom Files</p>
              <h2 className="text-xl font-display font-bold text-text">Verify Your Own Repository</h2>
            </div>
            <span className="text-xs font-mono text-text-muted">
              Ephemeral execution · Discarded after TTL
            </span>
          </div>

          <form onSubmit={handleSubmit} className="space-y-6" noValidate aria-label="Submit project for verification">
            {/* Upload code input — only shown when server requires it */}
            {config?.upload_code_required && (
              <div className="surface-card p-4 space-y-2 border border-line-bright">
                <label
                  htmlFor="upload-code-input"
                  className="block text-xs font-tech font-semibold text-text"
                >
                  Access Code Required
                </label>
                <p className="text-xs text-text-muted">
                  This demo requires an access code to submit jobs. Enter the code you received.
                </p>
                <input
                  id="upload-code-input"
                  type="password"
                  autoComplete="off"
                  placeholder="Enter access code…"
                  value={uploadCode}
                  onChange={(e) => handleUploadCodeChange(e.target.value)}
                  className="w-full bg-surface border border-line rounded px-3 py-2 text-sm font-tech text-text placeholder-text-muted focus:outline-none focus:border-accent transition-colors"
                />
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              <FileUploadZone
                id="requirements-upload"
                slotNumber="01"
                label="Requirements Specification"
                accept=".md,.txt"
                maxBytes={maxReq}
                file={reqFile}
                onFile={setReqFile}
                error={errors.requirements}
                hint="Markdown (.md) or plain text (.txt) describing functional requirements."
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
                hint={`ZIP archive of your Python project. Max ${formatBytes(maxZip)} compressed.`}
              />
            </div>

            {/* Upload progress indicator */}
            {uploading && (
              <div className="bg-surface-panel border border-line rounded-lg p-4 space-y-2" aria-live="polite" aria-label={`Uploading: ${uploadPct}%`}>
                <div className="flex justify-between text-xs font-mono">
                  <span className="text-text font-medium">Streaming payload for verification…</span>
                  <span className="text-accent">{uploadPct}%</span>
                </div>
                <div className="progress-track h-2">
                  <div className="progress-fill" style={{ width: `${uploadPct}%` }} />
                </div>
              </div>
            )}

            {/* Error banner */}
            {errors.submit && (
              <div role="alert" className="p-4 rounded-lg bg-rose-950/20 border border-rose-500/40 text-xs font-mono text-rose-300 space-y-1">
                <span className="font-bold text-rose-400">Submission Error: </span>
                <span>{errors.submit}</span>
              </div>
            )}

            {/* Action Bar */}
            <div className="flex flex-col sm:flex-row items-center justify-between gap-4 pt-2">
              <div className="text-[11px] font-mono text-text-muted leading-relaxed">
                <span>Ingestion limits: </span>
                <span className="text-text-dim">5 MB archive · 300 files · 10 depth levels · analysis-only</span>
              </div>

              <button
                id="verify-btn"
                type="submit"
                disabled={uploading || exampleLoading || !reqFile || !zipFile}
                className="btn-primary w-full sm:w-auto px-7 py-3 font-tech text-[11px] font-semibold tracking-tight"
                aria-busy={uploading}
              >
                {uploading ? `Uploading… ${uploadPct}%` : 'Start Forensic Verification →'}
              </button>
            </div>
          </form>
        </section>

        {/* Footer */}
        <footer className="border-t border-line pt-6 pb-12 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs font-mono text-text-muted">
          <div>
            <span>SpecTrail v0.2.0 · Deterministic Requirements Verification Engine</span>
          </div>
          <div className="flex items-center gap-4">
            <button
              onClick={onPrivacyPolicy}
              className="hover:text-text transition-colors"
            >
              Privacy Policy
            </button>
            <span>·</span>
            <span>Deterministic Analysis</span>
          </div>
        </footer>
      </div>
    </main>
  )
}