import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { StatusBadge } from './StatusBadge'

describe('StatusBadge', () => {
  it('renders Verified status with correct accessibility role and label', () => {
    render(<StatusBadge status="Verified" />)
    const badge = screen.getByRole('status')
    expect(badge).toHaveTextContent('Verified')
    expect(badge).toHaveAttribute('aria-label', 'Status: Verified')
    expect(badge.className).toContain('verified')
  })

  it('renders Failed status with correct accessibility role and label', () => {
    render(<StatusBadge status="Failed" />)
    const badge = screen.getByRole('status')
    expect(badge).toHaveTextContent('Failed')
    expect(badge).toHaveAttribute('aria-label', 'Status: Failed')
    expect(badge.className).toContain('failed')
  })

  it('renders Unverified status with correct accessibility role and label', () => {
    render(<StatusBadge status="Unverified" />)
    const badge = screen.getByRole('status')
    expect(badge).toHaveTextContent('Unverified')
    expect(badge).toHaveAttribute('aria-label', 'Status: Unverified')
    expect(badge.className).toContain('unverified')
  })

  it('renders small size when specified', () => {
    render(<StatusBadge status="Verified" size="sm" />)
    const badge = screen.getByRole('status')
    expect(badge.className).toContain('px-2')
  })
})
