import { useState } from 'react'
import { Link, useNavigate } from '../router'
import { EvidenceFlowVisualization } from '../components/EvidenceFlowVisualization'
import { createExampleJob } from '../api/client'

export function HomePage() {
  const navigate = useNavigate()
  const [exampleLoading, setExampleLoading] = useState(false)
  const [exampleError, setExampleError] = useState<string | null>(null)

  const handleLaunchExample = async () => {
    setExampleLoading(true)
    setExampleError(null)
    try {
      const res = await createExampleJob()
      navigate(`/results/${res.job_id}`)
    } catch (err: unknown) {
      const msg = err && typeof err === 'object' && 'detail' in err ? String(err.detail) : 'Failed to launch benchmark'
      setExampleError(msg)
      setExampleLoading(false)
    }
  }

  return (
    <div className="space-y-20 pb-20">
      {/* ───── Hero Section ───── */}
      <section className="relative pt-12 sm:pt-20 pb-8 px-4 sm:px-6 lg:px-8 max-w-7xl mx-auto">
        <div className="text-center max-w-4xl mx-auto space-y-6">
          {/* Signal Pill */}
          <div className="inline-flex items-center gap-2.5 px-3.5 py-1.5 rounded-full border border-accent/25 bg-surface-panel/90 text-xs font-mono text-text-dim backdrop-blur-md shadow-[0_0_15px_rgba(56,189,248,0.08)]">
            <span className="w-2 h-2 rounded-full bg-accent animate-pulse" />
            <span className="text-accent font-semibold">ST-PIPELINE v0.2</span>
            <span className="text-line-bright">|</span>
            <span>Zero Hallucinated Verdicts • Deterministic Evidence</span>
          </div>

          {/* Main Headline */}
          <h1 className="text-4xl sm:text-6xl lg:text-7xl font-display font-bold text-text tracking-tight leading-[1.1]">
            Verify requirements against{' '}
            <span className="bg-gradient-to-r from-accent via-cyan-300 to-teal-300 bg-clip-text text-transparent">
              source code and tests
            </span>
          </h1>

          {/* Subtitle */}
          <p className="text-text-dim text-lg sm:text-xl max-w-2xl mx-auto font-sans leading-relaxed">
            SpecTrail connects natural-language specifications directly to AST symbols, runs tests in isolated Docker containers, and generates deterministic proof of software compliance.
          </p>

          {/* Primary Action Buttons */}
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4 pt-4">
            <Link
              to="/demo"
              className="w-full sm:w-auto px-7 py-3.5 rounded-xl bg-accent text-ink font-mono text-sm font-semibold hover:bg-accent-hover transition-all shadow-[0_0_25px_rgba(56,189,248,0.3)] hover:shadow-[0_0_35px_rgba(56,189,248,0.5)] flex items-center justify-center gap-2"
            >
              <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
                <path d="M4 2.5l9 5.5-9 5.5V2.5z" />
              </svg>
              <span>Explore Golden Demo</span>
            </Link>

            <Link
              to="/verify"
              className="w-full sm:w-auto px-7 py-3.5 rounded-xl bg-surface border border-line-bright text-text font-mono text-sm font-semibold hover:bg-surface-lift hover:border-accent/40 transition-all flex items-center justify-center gap-2 shadow-sm"
            >
              <span>Verify Your Repository</span>
              <span className="text-accent">→</span>
            </Link>
          </div>

          {/* Value Badges */}
          <div className="pt-6 flex flex-wrap items-center justify-center gap-2 sm:gap-3 text-xs font-mono text-text-muted">
            <span className="px-3 py-1 rounded-md border border-line bg-surface-panel/80">
              Python 3.11+ · AST Analysis
            </span>
            <span className="px-3 py-1 rounded-md border border-line bg-surface-panel/80">
              Isolated Docker Sandbox
            </span>
            <span className="px-3 py-1 rounded-md border border-line bg-surface-panel/80">
              Verbatim Assertion Quotes
            </span>
            <span className="px-3 py-1 rounded-md border border-line bg-surface-panel/80 text-accent">
              Deterministic Verdicts
            </span>
          </div>
        </div>

        {/* ── What you need ── */}
        <div className="mt-10 max-w-3xl mx-auto grid grid-cols-1 sm:grid-cols-3 gap-4">
          {[
            {
              step: '1',
              color: 'text-accent',
              title: 'Requirements doc',
              body: 'Plain text, Markdown, or PDF listing the requirements you want verified.',
            },
            {
              step: '2',
              color: 'text-teal-400',
              title: 'Python repository ZIP',
              body: 'Source code + pytest test files. SpecTrail currently supports Python projects only.',
            },
            {
              step: '3',
              color: 'text-cyan-400',
              title: 'That\'s it',
              body: 'SpecTrail runs your tests in an isolated Docker container and generates a proof report.',
            },
          ].map(({ step, color, title, body }) => (
            <div key={step} className="flex gap-3">
              <span className={`flex-shrink-0 w-6 h-6 rounded-full border border-current flex items-center justify-center font-mono text-xs font-bold ${color}`}>
                {step}
              </span>
              <div>
                <p className={`text-xs font-mono font-semibold ${color}`}>{title}</p>
                <p className="text-[11px] text-text-muted font-sans leading-relaxed mt-0.5">{body}</p>
              </div>
            </div>
          ))}
        </div>

        {/* Quickstart Benchmark Banner */}
        <div className="mt-14 max-w-4xl mx-auto card p-6 bg-surface-panel/90 border-line-bright shadow-lg backdrop-blur-md">
          <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-5">
            <div className="space-y-1.5">
              <div className="flex items-center gap-2">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-accent/10 border border-accent/20 text-accent font-semibold uppercase">
                  Included Benchmark
                </span>
                <span className="text-xs font-mono text-text-muted">No files needed</span>
              </div>
              <h2 className="text-lg font-display font-bold text-text">
                Try the bundled <code className="text-accent">orders_api</code> demo
              </h2>
              <p className="text-xs text-text-dim leading-relaxed max-w-xl">
                A pre-loaded FastAPI service with 6 requirements, 5 tests, and an intentional defect in <code className="text-failed">REQ-002</code> — shipping unpaid orders without an authorization check. Run in one click to see how SpecTrail detects and reports it.
              </p>
            </div>

            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 w-full md:w-auto">
              <button
                type="button"
                onClick={handleLaunchExample}
                disabled={exampleLoading}
                className="btn-primary px-5 py-2.5 font-mono text-xs font-semibold whitespace-nowrap flex items-center justify-center gap-2"
              >
                {exampleLoading ? (
                  <>
                    <svg className="animate-spin h-3.5 w-3.5 text-ink" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                    </svg>
                    <span>Running…</span>
                  </>
                ) : (
                  <>
                    <svg width="13" height="13" viewBox="0 0 16 16" fill="currentColor">
                      <path d="M4 2.5l9 5.5-9 5.5V2.5z" />
                    </svg>
                    <span>Run Benchmark Now</span>
                  </>
                )}
              </button>

              <Link
                to="/demo"
                className="px-4 py-2.5 rounded-lg border border-line bg-surface hover:bg-surface-lift text-xs font-mono text-text-dim hover:text-white transition-colors text-center"
              >
                See what to expect →
              </Link>
            </div>
          </div>

          {exampleError && (
            <div className="mt-4 p-3 rounded bg-failed-bg border border-failed-border text-xs font-mono text-failed">
              Benchmark Error: {exampleError}
            </div>
          )}
        </div>
      </section>

      {/* ───── Evidence Investigation Map (Interactive Centerpiece) ───── */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2 border-b border-line pb-4">
          <div>
            <p className="section-label">Architecture Visualization</p>
            <h2 className="text-2xl sm:text-3xl font-display font-bold text-text">
              Evidence Investigation Map
            </h2>
          </div>
          <span className="text-xs font-mono text-text-muted">
            5-Stage Verification Pipeline with Live Flow Traversal
          </span>
        </div>

        <EvidenceFlowVisualization ariaLabel="SpecTrail architecture: Ingestion to AST to Test Execution to Evidence Linking to Verdict" />
      </section>

      {/* ───── Core Capabilities Grid ───── */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-8">
        <div className="text-center max-w-2xl mx-auto space-y-2">
          <p className="section-label">Engineering Precision</p>
          <h2 className="text-2xl sm:text-3xl font-display font-bold text-text">
            Engineered for High-Assurance Software
          </h2>
          <p className="text-text-dim text-sm">
            Standard AI coding tools guess whether requirements are met. SpecTrail delivers mathematical proof based on static AST symbols and containerized test execution.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {/* Card 1 */}
          <div className="card p-6 bg-surface-panel/80 border-line hover:border-accent/40 transition-all space-y-3">
            <div className="w-10 h-10 rounded-lg bg-surface border border-line flex items-center justify-center text-accent">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
                <line x1="16" y1="13" x2="8" y2="13" />
                <line x1="16" y1="17" x2="8" y2="17" />
                <polyline points="10 9 9 9 8 9" />
              </svg>
            </div>
            <h3 className="text-base font-display font-bold text-text">AST-Verbatim Quotation</h3>
            <p className="text-xs text-text-dim leading-relaxed">
              Every requirement condition is validated against actual Python AST tokens. Links quoting non-existent code or hallucinated lines are automatically rejected.
            </p>
          </div>

          {/* Card 2 */}
          <div className="card p-6 bg-surface-panel/80 border-line hover:border-accent/40 transition-all space-y-3">
            <div className="w-10 h-10 rounded-lg bg-surface border border-line flex items-center justify-center text-teal-400">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                <rect x="2" y="2" width="20" height="20" rx="5" />
                <path d="M12 7v10M7 12h10" />
              </svg>
            </div>
            <h3 className="text-base font-display font-bold text-text">Isolated Docker Sandboxing</h3>
            <p className="text-xs text-text-dim leading-relaxed">
              Untrusted repositories execute inside locked-down Docker containers with network disabled (<code className="text-accent">--network none</code>), read-only root filesystems, and strict memory limits.
            </p>
          </div>

          {/* Card 3 */}
          <div className="card p-6 bg-surface-panel/80 border-line hover:border-accent/40 transition-all space-y-3">
            <div className="w-10 h-10 rounded-lg bg-surface border border-line flex items-center justify-center text-cyan-400">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                <circle cx="12" cy="12" r="10" />
                <path d="M12 6v6l4 2" />
              </svg>
            </div>
            <h3 className="text-base font-display font-bold text-text">Mutation Quality Scoring</h3>
            <p className="text-xs text-text-dim leading-relaxed">
              Systematic AST mutation testing injects targeted semantic mutations to evaluate test suite rigor. Calculates exact Mutant Kill Rates and surfaces brittle coverage gaps.
            </p>
          </div>
        </div>
      </section>

      {/* ───── Deterministic Verdict Semantics Section ───── */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-6">
        <div className="border-b border-line pb-4 flex flex-col sm:flex-row sm:items-end justify-between gap-2">
          <div>
            <p className="section-label">Strict Decision Gates</p>
            <h2 className="text-2xl font-display font-bold text-text">
              The Three Verdict Semantics
            </h2>
          </div>
          <Link to="/docs#verdicts" className="text-xs font-mono text-accent hover:underline">
            Read decision logic specifications →
          </Link>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {/* Verified */}
          <div className="card p-6 border-line bg-surface-panel/90 space-y-3 border-t-2 border-t-verified">
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs font-bold text-verified flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-verified" />
                Verified
              </span>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-surface border border-line text-text-muted">
                Mathematical Proof
              </span>
            </div>
            <p className="text-xs text-text-dim leading-relaxed">
              Requires a verified AST symbol match, valid verbatim assertion quotation in the test suite, and clean passing pytest execution. Model outputs are never trusted without evidence.
            </p>
            <div className="pt-2 text-[11px] font-mono text-verified/90">
              ✓ Symbol Linked • Assertion Verbatim • Tests Passed
            </div>
          </div>

          {/* Failed */}
          <div className="card p-6 border-line bg-surface-panel/90 space-y-3 border-t-2 border-t-failed">
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs font-bold text-failed flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-failed" />
                Failed
              </span>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-surface border border-line text-text-muted">
                Concrete Defect
              </span>
            </div>
            <p className="text-xs text-text-dim leading-relaxed">
              A linked test directly asserting this acceptance condition failed execution. Pinpointed to exact test function, file, line number, and AssertionError diff.
            </p>
            <div className="pt-2 text-[11px] font-mono text-failed/90">
              ✗ Concrete Assertion Failure with Trace Diffs
            </div>
          </div>

          {/* Unverified */}
          <div className="card p-6 border-line bg-surface-panel/90 space-y-3 border-t-2 border-t-unverified">
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs font-bold text-unverified flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-unverified" />
                Unverified
              </span>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-surface border border-line text-text-muted">
                Missing Evidence
              </span>
            </div>
            <p className="text-xs text-text-dim leading-relaxed">
              Triggered when tests are missing, code is ambiguous, collection errors occur, or verification could not be proven. Every Unverified verdict carries an auditable reason code.
            </p>
            <div className="pt-2 text-[11px] font-mono text-unverified/90">
              ? Auditable Machine-Readable Reason Codes
            </div>
          </div>
        </div>
      </section>

      {/* ───── Call to Action Banner ───── */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="card p-8 sm:p-12 bg-gradient-to-br from-surface-panel via-surface to-ink-soft border-line-bright relative overflow-hidden shadow-2xl">
          <div className="max-w-2xl space-y-4 relative z-10">
            <span className="text-xs font-mono text-accent uppercase tracking-wider font-semibold">
              Get Started with SpecTrail
            </span>
            <h2 className="text-3xl sm:text-4xl font-display font-bold text-text tracking-tight">
              Ready to verify your codebase?
            </h2>
            <p className="text-text-dim text-sm sm:text-base leading-relaxed">
              Upload your requirements document and repository ZIP, or explore the pre-built benchmark fixture with comprehensive interactive traceability.
            </p>
            <div className="flex flex-wrap items-center gap-4 pt-2">
              <Link
                to="/verify"
                className="btn-primary px-6 py-3 font-mono text-xs font-semibold"
              >
                Start Verification →
              </Link>
              <Link
                to="/demo"
                className="px-5 py-3 rounded-lg border border-line bg-surface hover:bg-surface-lift text-xs font-mono text-text hover:text-white transition-colors"
              >
                Inspect orders_api Demo
              </Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
