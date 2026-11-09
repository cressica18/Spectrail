import { Link } from '../../router'

export function Footer() {
  return (
    <footer className="border-t border-line bg-ink-soft/80 backdrop-blur-md relative z-10 text-xs font-mono text-text-muted">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 lg:py-16">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-8 lg:gap-12">
          {/* Col 1: Brand & Overview */}
          <div className="md:col-span-1 space-y-4">
            <Link to="/" className="flex items-center gap-3 group">
              <div className="w-8 h-8 rounded-lg bg-surface border border-line flex items-center justify-center text-accent">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true" className="text-accent">
                  <rect x="3" y="3" width="18" height="18" rx="4" stroke="currentColor" strokeWidth="1.75" />
                  <path d="M7 8h10M7 12h6M7 16h8" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
                  <circle cx="16" cy="14" r="3" stroke="currentColor" strokeWidth="1.5" />
                  <path d="M15 14l1 1 2-2" stroke="currentColor" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </div>
              <span className="font-display font-bold text-base tracking-tight text-text">SpecTrail</span>
            </Link>
            <p className="text-text-dim text-xs leading-relaxed font-sans">
              AI-assisted, deterministic software requirements verification. Links written specifications directly to AST symbols, tests, and execution proof.
            </p>
            <div className="flex items-center gap-2 text-[11px] text-accent font-mono pt-1">
              <span className="w-2 h-2 rounded-full bg-verified animate-pulse" />
              <span>0% Hallucinated Verdicts</span>
            </div>
          </div>

          {/* Col 2: Navigation */}
          <div className="space-y-3">
            <p className="text-[11px] uppercase tracking-wider font-semibold text-text">Platform</p>
            <ul className="space-y-2">
              <li>
                <Link to="/" className="hover:text-text transition-colors">
                  Home Overview
                </Link>
              </li>
              <li>
                <Link to="/demo" className="hover:text-text transition-colors flex items-center gap-1.5">
                  <span>Explore Demo</span>
                  <span className="text-[9px] px-1.5 py-0.2 rounded bg-accent/10 border border-accent/20 text-accent">Benchmark</span>
                </Link>
              </li>
              <li>
                <Link to="/verify" className="hover:text-text transition-colors">
                  Verify Repository
                </Link>
              </li>
              <li>
                <Link to="/docs" className="hover:text-text transition-colors">
                  Documentation Hub
                </Link>
              </li>
            </ul>
          </div>

          {/* Col 3: Technical Docs & Guides */}
          <div className="space-y-3">
            <p className="text-[11px] uppercase tracking-wider font-semibold text-text">Documentation</p>
            <ul className="space-y-2">
              <li>
                <Link to="/docs#workflow" className="hover:text-text transition-colors">
                  5-Stage Verification Flow
                </Link>
              </li>
              <li>
                <Link to="/docs#verdicts" className="hover:text-text transition-colors">
                  Proof Semantics Guide
                </Link>
              </li>
              <li>
                <Link to="/docs#evidence" className="hover:text-text transition-colors">
                  AST Verbatim Quotation
                </Link>
              </li>
              <li>
                <Link to="/docs#security" className="hover:text-text transition-colors">
                  Docker Sandbox Isolation
                </Link>
              </li>
              <li>
                <Link to="/docs#mutation" className="hover:text-text transition-colors">
                  Mutation Testing Engine
                </Link>
              </li>
            </ul>
          </div>

          {/* Col 4: Trust, Security & Privacy */}
          <div className="space-y-3">
            <p className="text-[11px] uppercase tracking-wider font-semibold text-text">Security & Governance</p>
            <ul className="space-y-2">
              <li>
                <Link to="/privacy" className="hover:text-text transition-colors">
                  Privacy Policy & Disclosures
                </Link>
              </li>
              <li>
                <span className="text-text-dim block">Ephemeral Disk Storage (1-hr TTL)</span>
              </li>
              <li>
                <span className="text-text-dim block">Network-Locked Containers</span>
              </li>
              <li>
                <span className="text-text-dim block">HMAC-Protected Job Access</span>
              </li>
            </ul>
          </div>
        </div>

        {/* Bottom Bar */}
        <div className="mt-12 pt-6 border-t border-line flex flex-col sm:flex-row items-center justify-between gap-4 text-xs font-mono text-text-muted">
          <div className="flex items-center gap-3">
            <span>SpecTrail v0.2.0</span>
            <span>·</span>
            <span>Deterministic Engineering Console</span>
          </div>

          <div className="flex items-center gap-4">
            <Link to="/privacy" className="hover:text-text transition-colors">
              Privacy Policy
            </Link>
            <span>·</span>
            <Link to="/docs" className="hover:text-text transition-colors">
              Docs
            </Link>
            <span>·</span>
            <span className="text-text-faint">FastAPI + LangGraph + Docker</span>
          </div>
        </div>
      </div>
    </footer>
  )
}

