import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ProgressPage } from './ProgressPage'
import * as hooks from '../hooks/useJobPoller'

describe('ProgressPage', () => {
  beforeEach(() => {
    vi.spyOn(hooks, 'useJobPoller').mockImplementation(() => ({
      status: null,
      error: null,
      isPolling: true,
    }))
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders connecting state initially', () => {
    render(<ProgressPage jobId="test-job-id" onComplete={vi.fn()} onFailed={vi.fn()} onReset={vi.fn()} />)

    expect(screen.getByText('Connecting to verification service…')).toBeInTheDocument()
  })

  it('renders connection error when polling fails', () => {
    vi.spyOn(hooks, 'useJobPoller').mockImplementation(() => ({
      status: null,
      error: { status: 0, detail: 'Network error' },
      isPolling: false,
    }))

    render(<ProgressPage jobId="test-job-id" onComplete={vi.fn()} onFailed={vi.fn()} onReset={vi.fn()} />)

    expect(screen.getByRole('alert')).toBeInTheDocument()
    expect(screen.getByText('Connection error')).toBeInTheDocument()
    expect(screen.getByText('Network error')).toBeInTheDocument()
  })

  it('renders pipeline stages when status is available', () => {
    vi.spyOn(hooks, 'useJobPoller').mockImplementation(() => ({
      status: { jobId: 'test-job-id', stage: 'indexing', progress: 0.3, error: null, hasReport: false },
      error: null,
      isPolling: true,
    }))

    render(<ProgressPage jobId="test-job-id" onComplete={vi.fn()} onFailed={vi.fn()} onReset={vi.fn()} />)

    // StageProgress renders the stage label in the progress bar area
    expect(screen.getByText('30%')).toBeInTheDocument()
    // Check that the progress bar shows the current stage
    const progressBarLabel = screen.getByText(/Indexing repository…/)
    expect(progressBarLabel).toBeInTheDocument()
  })

  it('renders pipeline failure error when job fails', () => {
    vi.spyOn(hooks, 'useJobPoller').mockImplementation(() => ({
      status: { jobId: 'test-job-id', stage: 'failed', progress: 0.5, error: 'Sandbox timeout', hasReport: false },
      error: null,
      isPolling: false,
    }))

    render(<ProgressPage jobId="test-job-id" onComplete={vi.fn()} onFailed={vi.fn()} onReset={vi.fn()} />)

    // Should show the pipeline failure alert (not the stage error)
    const alerts = screen.getAllByRole('alert')
    expect(alerts.length).toBeGreaterThanOrEqual(1)
    // The first alert should be the pipeline failure
    expect(alerts[0]).toHaveTextContent('Verification failed')
    expect(alerts[0]).toHaveTextContent('Sandbox timeout')
  })

  it('calls onComplete when stage is completed', async () => {
    const onComplete = vi.fn()
    vi.spyOn(hooks, 'useJobPoller').mockImplementation(() => ({
      status: { jobId: 'test-job-id', stage: 'completed', progress: 1.0, error: null, hasReport: true },
      error: null,
      isPolling: false,
    }))

    render(<ProgressPage jobId="test-job-id" onComplete={onComplete} onFailed={vi.fn()} onReset={vi.fn()} />)

    await waitFor(() => {
      expect(onComplete).toHaveBeenCalledTimes(1)
    })
  })

  it('calls onFailed when stage is failed', async () => {
    const onFailed = vi.fn()
    vi.spyOn(hooks, 'useJobPoller').mockImplementation(() => ({
      status: { jobId: 'test-job-id', stage: 'failed', progress: 0.5, error: 'Pipeline error', hasReport: false },
      error: null,
      isPolling: false,
    }))

    render(<ProgressPage jobId="test-job-id" onComplete={vi.fn()} onFailed={onFailed} onReset={vi.fn()} />)

    await waitFor(() => {
      expect(onFailed).toHaveBeenCalledWith('Pipeline error')
    })
  })
})