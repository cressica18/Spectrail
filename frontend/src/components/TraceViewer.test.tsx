import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { TraceViewer } from './TraceViewer'
import type { TraceEvent } from '../types/api'

describe('TraceViewer', () => {
  const sampleEvents: TraceEvent[] = [
    {
      ts: '2026-10-22T20:35:09Z',
      type: 'STAGE_START',
      stage: 'indexing',
      secret_key: 'SHOULD_BE_REDACTED',
      count: 12,
    },
    {
      ts: '2026-10-22T20:35:10Z',
      type: 'CONDITION_VERIFIED',
      stage: 'computing_status',
      condition_id: 'REQ-001.C1',
      status: 'PASSED',
    },
  ]

  it('renders collapsed initially with event count', () => {
    render(<TraceViewer events={sampleEvents} />)
    expect(screen.getByText('Execution Trace')).toBeInTheDocument()
    expect(screen.getByText(/2\s*events/)).toBeInTheDocument()
  })

  it('expands and shows sanitized event entries on click', async () => {
    const user = userEvent.setup()
    render(<TraceViewer events={sampleEvents} />)
    
    const toggleBtn = screen.getByRole('button', { name: /Execution Trace/i })
    await user.click(toggleBtn)

    expect(screen.getByText('STAGE_START')).toBeInTheDocument()
    expect(screen.getByText('CONDITION_VERIFIED')).toBeInTheDocument()

    // Expand the first event to check JSON content
    const eventBtn = screen.getByRole('button', { name: /indexing/i })
    await user.click(eventBtn)

    // Redacted secret should NOT be present in sanitized output
    expect(screen.queryByText(/SHOULD_BE_REDACTED/)).not.toBeInTheDocument()
    // Safe key should be present
    expect(screen.getByText(/"count": 12/)).toBeInTheDocument()
  })

  it('displays loading indicator', () => {
    render(<TraceViewer events={[]} isLoading={true} />)
    expect(screen.getByText('Loading trace…')).toBeInTheDocument()
  })

  it('displays error message', () => {
    render(<TraceViewer events={[]} error="Trace not found" />)
    expect(screen.getByText(/Could not load trace/)).toBeInTheDocument()
    expect(screen.getByText(/Trace not found/)).toBeInTheDocument()
  })
})
