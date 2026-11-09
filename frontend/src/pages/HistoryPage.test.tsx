import { render, screen, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { HistoryPage } from './HistoryPage'
import { RouterProvider } from '../router'
import { ToastProvider } from '../components/ui/Toast'
import * as client from '../api/client'
import type { JobHistoryItem } from '../types/api'

vi.mock('../api/client', () => ({
  listJobs: vi.fn(),
}))

const mockJobs: JobHistoryItem[] = [
  {
    job_id: '11111111-2222-3333-4444-555555555555',
    created_at: '2026-11-09T14:00:00Z',
    job_source: 'bundled_example',
    exec_mode: 'docker',
    summary: {
      total_requirements: 6,
      verified_count: 3,
      failed_count: 1,
      unverified_count: 2,
      total_tests: 5,
      tests_passed: 4,
      tests_failed: 1,
    },
    duration: 1.25,
    status: 'completed',
  },
  {
    job_id: '99999999-8888-7777-6666-555555555555',
    created_at: '2026-11-09T15:00:00Z',
    job_source: 'user_upload',
    exec_mode: 'docker',
    summary: {
      total_requirements: 2,
      verified_count: 2,
      failed_count: 0,
      unverified_count: 0,
      total_tests: 2,
      tests_passed: 2,
      tests_failed: 0,
    },
    duration: 0.85,
    status: 'completed',
  },
]

describe('HistoryPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders history page header and runs table', async () => {
    vi.mocked(client.listJobs).mockResolvedValueOnce(mockJobs)

    render(
      <RouterProvider>
        <ToastProvider>
          <HistoryPage />
        </ToastProvider>
      </RouterProvider>
    )

    expect(screen.getByText('Verification Run History')).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText('11111111…')).toBeInTheDocument()
      expect(screen.getByText('99999999…')).toBeInTheDocument()
    })

    expect(screen.getByText('Demo Fixture')).toBeInTheDocument()
    expect(screen.getByText('User Upload')).toBeInTheDocument()
  })
})
