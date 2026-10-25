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
 */

import type {
  ApiError,
  ConfigResponse,
  CreateJobResponse,
  JobStatusResponse,
  Report,
  TraceResponse,
} from '../types/api'

const BASE = ''  // Same-origin; Vite proxies /api → http://localhost:8000

// ---------------------------------------------------------------------------
// Error message helpers
// ---------------------------------------------------------------------------

function getUserFriendlyError(status: number, detail: string): string {
  switch (status) {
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
      return detail || `Request failed with status ${status}`
  }
}

// ---------------------------------------------------------------------------
// Core fetch helper
// ---------------------------------------------------------------------------

async function apiFetch<T>(
  path: string,
  options?: RequestInit,
  signal?: AbortSignal,
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    signal,
    headers: {
      Accept: 'application/json',
      ...options?.headers,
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
 */
export async function createExampleJob(signal?: AbortSignal): Promise<CreateJobResponse> {
  return apiFetch('/api/jobs/example', { method: 'POST' }, signal)
}

/**
 * Upload requirements file and repo ZIP for a new verification job.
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

  // Use XMLHttpRequest for upload progress; fall back to fetch if no callback needed.
  if (onProgress) {
    return new Promise<CreateJobResponse>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${BASE}/api/jobs`)
      xhr.setRequestHeader('Accept', 'application/json')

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
            const body = JSON.parse(xhr.responseText) as { detail?: string }
            detail = body.detail ?? detail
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
  )
}

// ---------------------------------------------------------------------------
// Job status, report, and trace
// ---------------------------------------------------------------------------

export async function getJobStatus(
  jobId: string,
  signal?: AbortSignal,
): Promise<JobStatusResponse> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}`, {}, signal)
}

export async function getJobReport(
  jobId: string,
  signal?: AbortSignal,
): Promise<Report> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}/report`, {}, signal)
}

export async function getJobTrace(
  jobId: string,
  signal?: AbortSignal,
): Promise<TraceResponse> {
  return apiFetch(`/api/jobs/${encodeURIComponent(jobId)}/trace`, {}, signal)
}

// ---------------------------------------------------------------------------
// Evaluation (optional — may 404 if no results exist yet)
// ---------------------------------------------------------------------------

export async function getLatestEvaluation(
  signal?: AbortSignal,
): Promise<Record<string, unknown>> {
  return apiFetch('/api/evaluation/latest', {}, signal)
}
