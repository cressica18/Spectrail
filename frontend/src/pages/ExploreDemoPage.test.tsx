import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { ExploreDemoPage } from './ExploreDemoPage'
import { RouterProvider } from '../router'
import * as client from '../api/client'

describe('ExploreDemoPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders fixture overview and requirement rules', () => {
    render(
      <RouterProvider>
        <ExploreDemoPage />
      </RouterProvider>
    )

    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/Explore orders_api Demo/i)
    expect(screen.getByText('REQ-001:')).toBeInTheDocument()
    expect(screen.getByText('REQ-002:')).toBeInTheDocument()
    expect(screen.getByText('The Flaw in REQ-002:')).toBeInTheDocument()
  })

  it('initiates example benchmark when Run button is clicked', async () => {
    vi.spyOn(client, 'createExampleJob').mockResolvedValue({
      job_id: 'demo-run-5678',
      stage: 'running_tests',
      message: 'Running',
    })

    render(
      <RouterProvider>
        <ExploreDemoPage />
      </RouterProvider>
    )

    const runBtn = screen.getByRole('button', { name: /Run orders_api Verification/i })
    fireEvent.click(runBtn)

    await waitFor(() => {
      expect(screen.getByText(/Executing Forensic Pipeline/i)).toBeInTheDocument()
      expect(screen.getByText(/demo-run/i)).toBeInTheDocument()
    })
  })
})

