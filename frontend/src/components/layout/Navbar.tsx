import { useState, useEffect } from 'react'
import { Link, useLocation } from '../../router'

interface NavItem {
  name: string
  href: string
  badge?: string
}

const NAV_ITEMS: NavItem[] = [
  { name: 'Home', href: '/' },
  { name: 'Explore Demo', href: '/demo', badge: 'orders_api' },
  { name: 'Verify Repository', href: '/verify' },
  { name: 'History', href: '/history' },
  { name: 'Documentation', href: '/docs' },
]

export function Navbar() {
  const { pathname } = useLocation()
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  // Close mobile menu on route change
  useEffect(() => {
    setMobileMenuOpen(false)
  }, [pathname])

  // Close on ESC
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileMenuOpen(false)
    }
    if (mobileMenuOpen) {
      window.addEventListener('keydown', handleKeyDown)
    }
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [mobileMenuOpen])

  return (
    <header className="border-b border-line bg-ink/90 backdrop-blur-md sticky top-0 z-40 transition-colors">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        {/* Brand Logo */}
        <div className="flex items-center gap-8">
          <Link
            to="/"
            className="flex items-center gap-3 group focus:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded-lg p-1 -m-1"
            aria-label="SpecTrail Logo"
          >
            <div className="w-9 h-9 rounded-lg bg-surface border border-line-bright flex items-center justify-center text-accent shadow-sm group-hover:border-accent/40 group-hover:shadow-[0_0_15px_rgba(56,189,248,0.2)] transition-all">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true" className="text-accent">
                <rect x="3" y="3" width="18" height="18" rx="4" stroke="currentColor" strokeWidth="1.75" />
                <path d="M7 8h10M7 12h6M7 16h8" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
                <circle cx="16" cy="14" r="3" stroke="currentColor" strokeWidth="1.5" />
                <path d="M15 14l1 1 2-2" stroke="currentColor" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
            <div className="flex flex-col">
              <div className="flex items-center gap-2">
                <span className="font-display font-bold text-base tracking-tight text-text group-hover:text-white transition-colors">
                  SpecTrail
                </span>
                <span className="hidden md:inline-flex items-center px-1.5 py-0.2 rounded font-mono text-[9px] uppercase tracking-wider bg-surface-lift border border-line-subtle text-accent/90">
                  v0.2
                </span>
              </div>
              <span className="hidden sm:block text-[11px] font-mono text-text-muted leading-none">
                Deterministic Verifier
              </span>
            </div>
          </Link>

          {/* Desktop Nav Links */}
          <nav className="hidden md:flex items-center gap-1" aria-label="Main Navigation">
            {NAV_ITEMS.map((item) => {
              const isActive =
                item.href === '/' ? pathname === '/' : pathname.startsWith(item.href)
              return (
                <Link
                  key={item.href}
                  to={item.href}
                  className={`relative px-3.5 py-2 rounded-md text-xs font-mono font-medium transition-all flex items-center gap-2 ${
                    isActive
                      ? 'text-white bg-surface-lift/80 border border-line-bright shadow-sm'
                      : 'text-text-dim hover:text-text hover:bg-surface-panel/60'
                  }`}
                >
                  <span>{item.name}</span>
                  {item.badge && (
                    <span className="text-[10px] px-1.5 py-0.2 rounded bg-accent/10 border border-accent/20 text-accent font-mono">
                      {item.badge}
                    </span>
                  )}
                  {isActive && (
                    <span
                      className="absolute bottom-0 left-2 right-2 h-[2px] bg-accent rounded-full shadow-[0_0_8px_#38bdf8]"
                      aria-hidden="true"
                    />
                  )}
                </Link>
              )
            })}
          </nav>
        </div>

        {/* Right Action Bay */}
        <div className="flex items-center gap-3">
          {/* Status Indicator */}
          <div className="hidden lg:flex items-center gap-2 px-2.5 py-1 rounded-md border border-line-subtle bg-surface-panel text-[11px] font-mono text-text-muted">
            <span className="w-2 h-2 rounded-full bg-verified animate-pulse" />
            <span>Deterministic Engine</span>
          </div>

          <Link
            to="/verify"
            className="hidden sm:inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-accent text-ink font-mono text-xs font-semibold hover:bg-accent-hover transition-all shadow-[0_0_15px_rgba(56,189,248,0.25)] hover:shadow-[0_0_20px_rgba(56,189,248,0.4)] focus:outline-none focus:ring-2 focus:ring-accent"
          >
            <span>Verify Repository</span>
            <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
              <path fillRule="evenodd" d="M1 8a.75.75 0 0 1 .75-.75h11.69L9.22 3.03a.75.75 0 1 1 1.06-1.06l5.5 5.5a.75.75 0 0 1 0 1.06l-5.5 5.5a.75.75 0 1 1-1.06-1.06l4.22-4.22H1.75A.75.75 0 0 1 1 8z" clipRule="evenodd" />
            </svg>
          </Link>

          {/* Mobile menu button */}
          <button
            type="button"
            onClick={() => setMobileMenuOpen((o) => !o)}
            className="md:hidden p-2 rounded-md text-text-dim hover:text-white hover:bg-surface-lift border border-transparent hover:border-line focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            aria-expanded={mobileMenuOpen}
            aria-label="Toggle Navigation Menu"
          >
            {mobileMenuOpen ? (
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            ) : (
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <line x1="4" y1="7" x2="20" y2="7" />
                <line x1="4" y1="12" x2="20" y2="12" />
                <line x1="4" y1="17" x2="20" y2="17" />
              </svg>
            )}
          </button>
        </div>
      </div>

      {/* Mobile Drawer Menu */}
      {mobileMenuOpen && (
        <div className="md:hidden border-b border-line bg-ink-soft/95 backdrop-blur-xl px-4 pt-3 pb-6 space-y-3 animate-fadeIn">
          <nav className="flex flex-col gap-1" aria-label="Mobile Navigation">
            {NAV_ITEMS.map((item) => {
              const isActive =
                item.href === '/' ? pathname === '/' : pathname.startsWith(item.href)
              return (
                <Link
                  key={item.href}
                  to={item.href}
                  className={`px-3.5 py-2.5 rounded-lg text-sm font-mono font-medium flex items-center justify-between transition-colors ${
                    isActive
                      ? 'bg-surface-lift text-accent border border-accent/30 font-semibold'
                      : 'text-text-dim hover:text-white hover:bg-surface'
                  }`}
                >
                  <span>{item.name}</span>
                  {item.badge && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-accent/10 border border-accent/20 text-accent font-mono">
                      {item.badge}
                    </span>
                  )}
                </Link>
              )
            })}
          </nav>

          <div className="pt-2 border-t border-line/60 flex flex-col gap-2">
            <Link
              to="/verify"
              className="w-full py-2.5 px-4 rounded-lg bg-accent text-ink font-mono text-xs font-semibold text-center hover:bg-accent-hover transition-colors"
            >
              Start Repository Verification →
            </Link>
            <div className="flex items-center justify-between px-2 pt-1 text-[11px] font-mono text-text-muted">
              <span>Status: Proof Engine Ready</span>
              <span className="w-2 h-2 rounded-full bg-verified" />
            </div>
          </div>
        </div>
      )}
    </header>
  )
}
