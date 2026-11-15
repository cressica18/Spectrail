/**
 * frontend/src/api/client.ts
 * ==========================
 * Typed API client for the SpecTrail FastAPI backend.
 *
 * Rules:
 * - Uses fetch() directly (no extra HTTP library dependency needed).
 * - All paths exactly match backend routes.py.
 * - Validates responses and surfaces backend error messages.
 * - Never exposes API keys, env vars, or secrets.
 * - Base URL is empty string (uses Vite proxy in dev, same-origin in prod).
 * - Provides user-friendly error messages for common failure modes.
 * - Upload code is stored in sessionStorage and sent as X-Upload-Code header.
 */

import type {
  ApiError,
  ConfigResponse,
  CreateJobResponse,
  JobHistoryItem,
  JobStatusResponse,
  Report,
  TraceResponse,
  TraceabilityGraph,
  MutationRunSummary,
} from '../types/api'

const BASE = ''  // Same-origin; Vite proxies /api → http://localhost:8000

/** Key used to persist the upload code in sessionStorage for this tab session. */
const UPLOAD_CODE_KEY = 'spectrail_upload_code'

// ---------------------------------------------------------------------------
// Upload code management
// ---------------------------------------------------------------------------

/**
 * Store the upload code in sessionStorage (tab-scoped, never persisted to disk).
 * Call this after the user enters a code.
 */
export function setUploadCode(code: string): void {
  if (code) {
    sessionStorage.setItem(UPLOAD_CODE_KEY, code)
  } else {
    sessionStorage.removeItem(UPLOAD_CODE_KEY)
  }
}

/**
 * Read the currently stored upload code (empty string if not set).
 * The code is never logged or included in error messages.
 */
export function getUploadCode(): string {
  return sessionStorage.getItem(UPLOAD_CODE_KEY) ?? ''
}

/**
 * Clear the upload code from sessionStorage.
 */
export function clearUploadCode(): void {
  sessionStorage.removeItem(UPLOAD_CODE_KEY)
}

// ---------------------------------------------------------------------------
// Error message helpers
// ---------------------------------------------------------------------------

function getUserFriendlyError(httpStatus: number, detail: string): string {
  switch (httpStatus) {
    case 400:
      return `Invalid request: ${detail}`
    case 401:
      return 'Authentication required. Please check your upload code.'
    case 403:
      return `Access denied: ${detail}`
    case 404:
      return 'Resource not found. The job may have been deleted or never existed.'
    case 409:
      return `Report not ready: ${detail}`
    case 413:
      return `File too large: ${detail}`
    case 415:
      return `Unsupported file type. Please upload a .md/.txt requirements file and a .zip archive.`
    case 429:
      return `Rate limit exceeded. Please wait before submitting another job.`
    case 500:
      return 'Server error. Please try again later or contact the administrator.'
    case 503:
      return `Service unavailable: ${detail}`
    case 0:
      return 'Network error. Please check your connection and try again.'
    default:
      return detail || `Request failed with status ${httpStatus}`
  }
}

// ---------------------------------------------------------------------------
// Core fetch helper
// ---------------------------------------------------------------------------

async function apiFetch<T>(
  path: string,
  options?: RequestInit,
  signal?: AbortSignal,
  /** Extra headers to inject (e.g. X-Upload-Code). Never logged. */
  extraHeaders?: Record<string, string>,
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    signal,
    headers: {
      Accept: 'application/json',
      ...options?.headers,
      ...extraHeaders,
    },
  })

  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const body = await res.json() as { detail?: string }
      detail = body.detail ?? detail
    } catch {
      // ignore parse failures; use status code message
    }
    const userMessage = getUserFriendlyError(res.status, detail)
    const err: ApiError = { status: res.status, detail: userMessage }
    throw err
  }

  return res.json() as Promise<T>
}

/**
 * Build the X-Upload-Code header if a code is stored in sessionStorage.
 * Returns an empty object when no code is configured (open demo mode).
 */
function uploadCodeHeader(): Record<string, string> {
  const code = getUploadCode()
  return code ? { 'X-Upload-Code': code } : {}
}

// ---------------------------------------------------------------------------
// Health & Config
// ---------------------------------------------------------------------------

export async function getHealth(signal?: AbortSignal): Promise<{ status: string }> {
  return apiFetch('/api/health', {}, signal)
}

export async function getConfig(signal?: AbortSignal): Promise<ConfigResponse> {
  return apiFetch('/api/config', {}, signal)
}

// ---------------------------------------------------------------------------
// Job creation
// ---------------------------------------------------------------------------

/**
 * Run the bundled orders_api example without an upload.
 * Sends X-Upload-Code if one is stored in sessionStorage.
 */
export async function createExampleJob(signal?: AbortSignal): Promise<CreateJobResponse> {
  return apiFetch('/api/jobs/example', { method: 'POST' }, signal, uploadCodeHeader())
}

/**
 * Upload requirements file and repo ZIP for a new verification job.
 * Sends X-Upload-Code if one is stored in sessionStorage.
 * @param requirementsFile - .md or .txt requirements file
 * @param repoZip - ZIP archive of the Python project
 * @param onProgress - optional upload progress callback (0–100)
 */
export async function createJob(
  requirementsFile: File,
  repoZip: File,
  onProgress?: (pct: number) => void,
  signal?: AbortSignal,
): Promise<CreateJobResponse> {
  const body = new FormData()
  body.append('requirements', requirementsFile)
  body.append('repo_zip', repoZip)
  const code = getUploadCode()

  // Use XMLHttpRequest for upload progress; fall back to fetch if no callback needed.
  if (onProgress) {
    return new Promise<CreateJobResponse>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${BASE}/api/jobs`)
      xhr.setRequestHeader('Accept', 'application/json')
      if (code) {
        xhr.setRequestHeader('X-Upload-Code', code)
      }

      xhr.upload.addEventListener('progress', (e) => {
        if (e.lengthComputable) {
          onProgress(Math.round((e.loaded / e.total) * 100))
        }
      })

      xhr.addEventListener('load', () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve(JSON.parse(xhr.responseText) as CreateJobResponse)
          } catch {
            reject({ status: 0, detail: 'Invalid JSON response' } satisfies ApiError)
          }
        } else {
          let detail = `HTTP ${xhr.status}`
          try {
            const parsed = JSON.parse(xhr.responseText) as { detail?: string }
            detail = parsed.detail ?? detail
          } catch { /* ignore */ }
          reject({ status: xhr.status, detail } satisfies ApiError)
        }
      })

      xhr.addEventListener('error', () => {
        reject({ status: 0, detail: 'Network error' } satisfies ApiError)
      })

      xhr.addEventListener('abort', () => {
        reject({ status: 0, detail: 'Upload cancelled' } satisfies ApiError)
      })

      if (signal) {
        signal.addEventListener('abort', () => xhr.abort())
      }

      xhr.send(body)
    })
  }

  return apiFetch(
    '/api/jobs',
    { method: 'POST', body },
    signal,
    uploadCodeHeader(),
  )
}

// ---------------------------------------------------------------------------
// Job status, report, trace, and history
// ---------------------------------------------------------------------------

export async function listJobs(
  limit = 50,
  signal?: AbortSignal,
): Promise<JobHistoryItem[]> {
  return apiFetch(`/api/jobs?limit=${limit}`, {}, signal, uploadCodeHeader())
}

export async function getJobStatus(
  jobId: string,
  signal?: AbortSignal,
): Promise<JobStatusResponse> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}`, {}, signal, uploadCodeHeader())
}

export async function cancelJob(
  jobId: string,
  signal?: AbortSignal,
): Promise<{ job_id: string; status: string; [key: string]: unknown }> {
  return apiFetch(
    `/api/jobs/${encodeURIComponent(jobId)}/cancel`,
    { method: 'POST' },
    signal,
    uploadCodeHeader(),
  )
}

export async function getJobReport(
  jobId: string,
  signal?: AbortSignal,
): Promise<Report> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}/report`, {}, signal, uploadCodeHeader())
}

export async function getJobTrace(
  jobId: string,
  signal?: AbortSignal,
): Promise<TraceResponse> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}/trace`, {}, signal, uploadCodeHeader())
}

export async function getJobTraceability(
  jobId: string,
  signal?: AbortSignal,
): Promise<TraceabilityGraph> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}/traceability`, {}, signal, uploadCodeHeader())
}

// ---------------------------------------------------------------------------
// Evaluation (optional — may 404 if no results exist yet)
// ---------------------------------------------------------------------------

export async function getLatestEvaluation(
  signal?: AbortSignal,
): Promise<Record<string, unknown>> {
  return apiFetch('/api/evaluation/latest', {}, signal)
}

// ---------------------------------------------------------------------------
// Phase 7: Mutation Testing
// ---------------------------------------------------------------------------

export async function runMutationTesting(
  jobId: string,
  signal?: AbortSignal,
): Promise<MutationRunSummary> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}/mutations/run`, { method: 'POST' }, signal, uploadCodeHeader())
}

export async function getMutationResults(
  jobId: string,
  signal?: AbortSignal,
): Promise<MutationRunSummary> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}/mutations`, {}, signal, uploadCodeHeader())
}
