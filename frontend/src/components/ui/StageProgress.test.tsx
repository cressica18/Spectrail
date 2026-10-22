import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { StageProgress } from './StageProgress'

describe('StageProgress', () => {
  it('renders all pipeline stages', () => {
    render(<StageProgress stage="running_tests" progress={0.5} />)
    const list = screen.getByRole('list', { name: 'Pipeline stages' })
    expect(list).toBeInTheDocument()
    expect(within(list).getByText('Running tests')).toBeInTheDocument()
    expect(within(list).getByText('Uploaded')).toBeInTheDocument()
    expect(within(list).getByText('Completed')).toBeInTheDocument()
  })

  it('displays error state when stage is failed', () => {
    render(<StageProgress stage="failed" progress={0.2} error="Sandbox timeout" />)
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Sandbox timeout')
  })

  it('renders progress bar with correct percentage', () => {
    render(<StageProgress stage="indexing" progress={0.4} />)
    expect(screen.getByText('40%')).toBeInTheDocument()
  })

  it('marks 100% when completed', () => {
    render(<StageProgress stage="completed" progress={0.8} />)
    expect(screen.getByText('100%')).toBeInTheDocument()
  })
})
