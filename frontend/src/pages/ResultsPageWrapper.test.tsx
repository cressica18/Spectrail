import { render, screen } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import { ResultsPageWrapper } from './ResultsPageWrapper'
import { RouterProvider } from '../router'
import * as client from '../api/client'

describe('ResultsPageWrapper', () => {
  it('renders fallback card when no jobId is present in route', () => {
    window.history.pushState({}, '', '/results')
    render(
      <RouterProvider>
        <ResultsPageWrapper />
      </RouterProvider>
    )

    expect(screen.getByText('No Verification Job Specified')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Explore Demo/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Verify Repository/i })).toBeInTheDocument()
  })

  it('renders ResultsPage when valid jobId is in route', async () => {
    window.history.pushState({}, '', '/results/test-job-9999')
    vi.spyOn(client, 'getJobReport').mockReturnValue(new Promise(() => {}))
    vi.spyOn(client, 'getJobTrace').mockReturnValue(new Promise(() => {}))

    render(
      <RouterProvider>
        <ResultsPageWrapper />
      </RouterProvider>
    )

    expect(screen.getByLabelText('Loading verification report')).toBeInTheDocument()
  })
})

