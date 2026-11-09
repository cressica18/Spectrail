import { render, screen, fireEvent } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import { Navbar } from './Navbar'
import { RouterProvider } from '../../router'

describe('Navbar', () => {
  it('renders brand name and all main navigation links', () => {
    render(
      <RouterProvider>
        <Navbar />
      </RouterProvider>
    )

    expect(screen.getByText('SpecTrail')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^Home$/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^Explore Demo/i })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /Verify Repository/i }).length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: /^History$/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^Documentation$/i })).toBeInTheDocument()
  })

  it('toggles mobile menu on button click', () => {
    render(
      <RouterProvider>
        <Navbar />
      </RouterProvider>
    )

    const toggleBtn = screen.getByLabelText(/Toggle Navigation Menu/i)
    expect(screen.queryByLabelText('Mobile Navigation')).not.toBeInTheDocument()

    fireEvent.click(toggleBtn)
    expect(screen.getByLabelText('Mobile Navigation')).toBeInTheDocument()

    fireEvent.click(toggleBtn)
    expect(screen.queryByLabelText('Mobile Navigation')).not.toBeInTheDocument()
  })
})
