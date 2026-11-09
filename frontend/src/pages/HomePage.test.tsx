import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { HomePage } from './HomePage'
import { RouterProvider } from '../router'
import * as client from '../api/client'

describe('HomePage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders hero title, proof semantics, and CTAs', () => {
    render(
      <RouterProvider>
        <HomePage />
      </RouterProvider>
    )

    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/Verify requirements against/i)
    expect(screen.getByRole('link', { name: /Explore Golden Demo/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Verify Your Repository/i })).toBeInTheDocument()
    expect(screen.getByText('Evidence Investigation Map')).toBeInTheDocument()
    expect(screen.getByText('The Three Verdict Semantics')).toBeInTheDocument()
  })

  it('triggers bundled orders_api example on quickstart button click', async () => {
    const mockLaunch = vi.spyOn(client, 'createExampleJob').mockResolvedValue({
      job_id: 'benchmark-1234',
      stage: 'completed',
      message: 'Done',
    })

    render(
      <RouterProvider>
        <HomePage />
      </RouterProvider>
    )

    const btn = screen.getByRole('button', { name: /Run Benchmark/i })
    fireEvent.click(btn)

    expect(mockLaunch).toHaveBeenCalledTimes(1)
    await waitFor(() => {
      expect(window.location.pathname).toBe('/results/benchmark-1234')
    })
  })

  it('displays error message if benchmark launch fails', async () => {
    vi.spyOn(client, 'createExampleJob').mockRejectedValue({
      status: 500,
      detail: 'Failed to start container',
    })

    render(
      <RouterProvider>
        <HomePage />
      </RouterProvider>
    )

    const btn = screen.getByRole('button', { name: /Run Benchmark/i })
    fireEvent.click(btn)

    await waitFor(() => {
      expect(screen.getByText(/Benchmark Error: Failed to start container/i)).toBeInTheDocument()
    })
  })
})

