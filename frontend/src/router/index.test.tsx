import { describe, it, expect } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { RouterProvider, Link, useLocation, useNavigate, matchPath } from './index'

function TestComponent() {
  const { pathname } = useLocation()
  const navigate = useNavigate()

  return (
    <div>
      <span data-testid="path">{pathname}</span>
      <Link to="/demo" activeClassName="active-link" data-testid="demo-link">
        Demo
      </Link>
      <button onClick={() => navigate('/verify')} data-testid="verify-btn">
        Go to Verify
      </button>
    </div>
  )
}

describe('Router', () => {
  it('renders with initial path and handles navigation', () => {
    window.history.pushState({}, '', '/')
    render(
      <RouterProvider>
        <TestComponent />
      </RouterProvider>
    )

    expect(screen.getByTestId('path').textContent).toBe('/')

    const demoLink = screen.getByTestId('demo-link')
    fireEvent.click(demoLink)

    expect(screen.getByTestId('path').textContent).toBe('/demo')
    expect(demoLink.className).toContain('active-link')

    const verifyBtn = screen.getByTestId('verify-btn')
    fireEvent.click(verifyBtn)

    expect(screen.getByTestId('path').textContent).toBe('/verify')
  })

  it('matches dynamic route parameters correctly', () => {
    const match1 = matchPath('/results/:jobId', '/results/abc-123')
    expect(match1.matched).toBe(true)
    expect(match1.params.jobId).toBe('abc-123')

    const match2 = matchPath('/results/:jobId', '/results')
    expect(match2.matched).toBe(false)

    const match3 = matchPath('/docs/:section', '/docs/verdicts')
    expect(match3.matched).toBe(true)
    expect(match3.params.section).toBe('verdicts')
  })
})
