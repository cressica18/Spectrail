import { render, screen, fireEvent } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import { DocsPage } from './DocsPage'
import { RouterProvider } from '../router'

describe('DocsPage', () => {
  it('renders documentation title, table of contents, and all key sections', () => {
    render(
      <RouterProvider>
        <DocsPage />
      </RouterProvider>
    )

    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/SpecTrail Architecture & Verification Guide/i)
    expect(screen.getAllByText('1. Overview & Core Philosophy').length).toBeGreaterThan(0)
    expect(screen.getAllByText('4. 5-Stage Verification Workflow').length).toBeGreaterThan(0)
    expect(screen.getAllByText('5. Deterministic Verdict Semantics').length).toBeGreaterThan(0)
    expect(screen.getAllByText('7. Docker Sandbox & Security').length).toBeGreaterThan(0)
    expect(screen.getAllByText('8. Mutation Testing Benchmark').length).toBeGreaterThan(0)
  })

  it('switches active section on sidebar click', () => {
    render(
      <RouterProvider>
        <DocsPage />
      </RouterProvider>
    )

    const workflowBtn = screen.getByRole('button', { name: /5-Stage Verification Workflow/i })
    fireEvent.click(workflowBtn)

    expect(window.location.hash).toBe('#workflow')
  })
})
