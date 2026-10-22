/**
 * frontend/src/hooks/useJobPoller.ts
 * ===================================
 * Bounded polling hook for SpecTrail job status.
 *
 * - Polls GET /api/jobs/{jobId} every POLL_INTERVAL_MS.
 * - Stops when the job reaches a terminal state (completed | failed).
 * - Stops after MAX_POLLS to prevent runaway loops.
 * - Cleans up on unmount via AbortController.
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { getJobStatus } from '../api/client'
import type { ApiError, JobStatusResponse } from '../types/api'
import { TERMINAL_STAGES } from '../types/api'

const POLL_INTERVAL_MS = 1500
const MAX_POLLS = 200 // ~5 minutes at 1.5 s intervals

interface UseJobPollerResult {
  status: JobStatusResponse | null
  error: ApiError | null
  isPolling: boolean
}

export function useJobPoller(jobId: string | null): UseJobPollerResult {
  const [status, setStatus] = useState<JobStatusResponse | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [isPolling, setIsPolling] = useState(false)
  const pollCount = useRef(0)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const poll = useCallback(async () => {
    if (!jobId) return

    abortRef.current = new AbortController()
    try {
      const result = await getJobStatus(jobId, abortRef.current.signal)
      setStatus(result)
      setError(null)
      pollCount.current += 1

      const isTerminal = TERMINAL_STAGES.has(result.stage)
      const exceededMax = pollCount.current >= MAX_POLLS

      if (!isTerminal && !exceededMax) {
        timerRef.current = setTimeout(poll, POLL_INTERVAL_MS)
      } else {
        setIsPolling(false)
      }
    } catch (err) {
      // Ignore AbortError (unmount cleanup)
      if (err instanceof DOMException && err.name === 'AbortError') return
      const apiErr = err as ApiError
      setError(apiErr)
      setIsPolling(false)
    }
  }, [jobId])

  useEffect(() => {
    if (!jobId) return

    // Reset state when jobId changes
    setStatus(null)
    setError(null)
    pollCount.current = 0
    setIsPolling(true)

    poll()

    return () => {
      abortRef.current?.abort()
      if (timerRef.current) clearTimeout(timerRef.current)
    }
  }, [jobId, poll])

  return { status, error, isPolling }
}
