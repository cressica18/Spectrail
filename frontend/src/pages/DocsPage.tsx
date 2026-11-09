import { useState, useEffect, useMemo } from 'react'
import { Link } from '../router'
import { CodeBlock } from '../components/ui/CodeBlock'

interface Section {
  id: string
  title: string
  badge?: string
}

const SECTIONS: Section[] = [
  { id: 'overview', title: '1. Overview & Core Philosophy' },
  { id: 'quickstart', title: '2. Quickstart & Setup' },
  { id: 'formats', title: '3. Supported Specification Formats' },
  { id: 'workflow', title: '4. 5-Stage Verification Workflow', badge: 'Core' },
  { id: 'verdicts', title: '5. Deterministic Verdict Semantics', badge: 'Rules' },
  { id: 'evidence', title: '6. Evidence Linking & AST Proof' },
  { id: 'security', title: '7. Docker Sandbox & Security' },
  { id: 'mutation', title: '8. Mutation Testing Benchmark' },
  { id: 'incremental', title: '9. Incremental Verification' },
  { id: 'troubleshooting', title: '10. Troubleshooting & FAQs' },
]

export function DocsPage() {
  const [activeSection, setActiveSection] = useState<string>('overview')
  const [searchQuery, setSearchQuery] = useState('')

  // Filter sections by search query
  const filteredSections = useMemo(() => {
    if (!searchQuery.trim()) return SECTIONS
    const q = searchQuery.toLowerCase()
    return SECTIONS.filter(
      (s) =>
        s.title.toLowerCase().includes(q) ||
        s.id.toLowerCase().includes(q) ||
        (s.badge ?? '').toLowerCase().includes(q)
    )
  }, [searchQuery])

  // Listen to hash changes or scroll
  useEffect(() => {
    const handleHashChange = () => {
      const hash = window.location.hash.replace('#', '')
      if (hash && SECTIONS.some((s) => s.id === hash)) {
        setActiveSection(hash)
        const el = document.getElementById(hash)
        if (el && typeof el.scrollIntoView === 'function') {
          el.scrollIntoView({ behavior: 'smooth' })
        }
      }
    }

    if (window.location.hash) {
      handleHashChange()
    }

    window.addEventListener('hashchange', handleHashChange)
    return () => window.removeEventListener('hashchange', handleHashChange)
  }, [])

  const handleNavClick = (id: string) => {
    setActiveSection(id)
    window.location.hash = id
    const el = document.getElementById(id)
    if (el && typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ behavior: 'smooth' })
    }
  }

  const activeSectionIndex = SECTIONS.findIndex((s) => s.id === activeSection)
  const prevSection = activeSectionIndex > 0 ? SECTIONS[activeSectionIndex - 1] : null
  const nextSection = activeSectionIndex < SECTIONS.length - 1 ? SECTIONS[activeSectionIndex + 1] : null

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      {/* Top Header */}
      <div className="border-b border-line pb-6 mb-8 space-y-2">
        <div className="flex items-center gap-2">
          <span className="px-2.5 py-0.5 rounded text-[10px] font-mono font-semibold bg-accent/15 border border-accent/30 text-accent uppercase tracking-wider">
            Technical Documentation
          </span>
          <span className="text-xs font-mono text-text-muted">SpecTrail Knowledge Hub</span>
        </div>
        <h1 className="text-3xl sm:text-4xl font-display font-bold text-text tracking-tight">
          SpecTrail Architecture &amp; Verification Guide
        </h1>
        <p className="text-text-dim text-sm max-w-3xl font-sans">
          Complete engineering reference covering deterministic proof rules, AST evidence linking, network-isolated container execution, and mutation testing benchmarks.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-8 items-start">
        {/* ───── Sidebar Navigation ───── */}
        <aside className="lg:col-span-1 sticky top-24 space-y-4 bg-surface-panel/80 border border-line rounded-xl p-4 backdrop-blur-md">
          {/* Search within docs */}
          <div className="relative">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search sections…"
              className="w-full pl-8 pr-3 py-1.5 rounded-lg border border-line bg-surface/80 text-xs font-mono text-text placeholder-text-muted focus:outline-none focus:border-accent transition-colors"
              aria-label="Search documentation sections"
            />
            <svg
              className="w-3.5 h-3.5 text-text-muted absolute left-2.5 top-2 pointer-events-none"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
            </svg>
          </div>

          <p className="text-[11px] uppercase tracking-wider font-mono font-semibold text-text-muted px-2">
            Table of Contents
          </p>
          <nav className="space-y-1 font-mono text-xs" aria-label="Documentation sections">
            {filteredSections.length === 0 ? (
              <p className="px-3 py-2 text-text-muted text-[11px]">No sections match "{searchQuery}"</p>
            ) : (
              filteredSections.map((sec) => {
                const isActive = activeSection === sec.id
                return (
                  <button
                    key={sec.id}
                    onClick={() => handleNavClick(sec.id)}
                    className={`w-full text-left px-3 py-2 rounded-lg transition-colors flex items-center justify-between group ${
                      isActive
                        ? 'bg-accent/15 text-accent font-semibold border border-accent/30 shadow-sm'
                        : 'text-text-dim hover:text-text hover:bg-surface-lift'
                    }`}
                  >
                    <span className="truncate">{sec.title}</span>
                    {sec.badge && (
                      <span className="text-[9px] px-1.5 py-0.5 rounded bg-surface border border-line text-text-muted group-hover:text-text flex-shrink-0">
                        {sec.badge}
                      </span>
                    )}
                  </button>
                )
              })
            )}
          </nav>

          <div className="pt-3 border-t border-line text-[11px] font-mono text-text-muted px-2 space-y-2">
            <div>Quick links:</div>
            <div className="flex flex-col gap-1 text-accent">
              <Link to="/demo" className="hover:underline">Explore orders_api Demo →</Link>
              <Link to="/verify" className="hover:underline">Verify Custom Repository →</Link>
            </div>
          </div>
        </aside>

        {/* ───── Documentation Content ───── */}
        <div className="lg:col-span-3 space-y-16 text-text font-sans leading-relaxed">

          {/* Section 1: Overview */}
          <section id="overview" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              1. Overview &amp; Core Philosophy
            </h2>
            <p className="text-text-dim text-sm leading-relaxed">
              Modern AI code assistants frequently generate hallucinated confidence — reporting that a piece of software adheres to its specifications without concrete test execution or AST proof. SpecTrail replaces hallucinated optimism with <strong>deterministic, high-assurance verification</strong>.
            </p>
            <div className="card p-5 bg-surface-panel/80 border-line space-y-2 text-xs font-mono">
              <div className="text-accent font-semibold">The SpecTrail Golden Axiom:</div>
              <p className="text-text-dim leading-relaxed font-sans">
                <strong>The LLM proposes; the rule engine decides.</strong> Natural language models extract candidate links and investigate code gaps, but <em>only deterministic test results and verifiable AST quotes can certify a requirement condition as Verified or Failed.</em>
              </p>
            </div>
          </section>

          {/* Section 2: Quickstart */}
          <section id="quickstart" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              2. Quickstart &amp; Setup
            </h2>
            <p className="text-text-dim text-sm">
              SpecTrail can be run locally in development mode or deployed in production with Docker sandboxing.
            </p>

            <CodeBlock
              language="bash"
              filename="1 — Clone & install"
              code={`git clone https://github.com/cressica18/Spectrail.git
cd Spectrail
python3 -m venv venv && source venv/bin/activate
pip install -r backend/requirements.txt`}
            />

            <CodeBlock
              language="bash"
              filename="2 — Start backend"
              code={`./venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload`}
            />

            <CodeBlock
              language="bash"
              filename="3 — Start frontend"
              code={`cd frontend && npm install && npm run dev`}
            />

            <p className="text-text-dim text-sm">
              The frontend dev server runs on <code className="text-accent px-1 py-0.5 rounded bg-surface border border-line text-xs">http://localhost:5173</code> and proxies API requests to <code className="text-accent px-1 py-0.5 rounded bg-surface border border-line text-xs">http://localhost:8000</code>.
            </p>
          </section>

          {/* Section 3: Supported Formats */}
          <section id="formats" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              3. Supported Specification Formats
            </h2>
            <p className="text-text-dim text-sm">
              SpecTrail accepts specifications in three universal formats:
            </p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs font-mono">
              <div className="card p-4 bg-surface-panel border-line space-y-2">
                <span className="text-accent font-semibold">Markdown (.md)</span>
                <p className="text-text-dim font-sans">
                  Structured headers (<code className="text-text">## REQ-001: Title</code>) with bullet acceptance conditions. Best for version-controlled design documents.
                </p>
              </div>
              <div className="card p-4 bg-surface-panel border-line space-y-2">
                <span className="text-teal-400 font-semibold">Plain Text (.txt)</span>
                <p className="text-text-dim font-sans">
                  Numbered or indented specification items. Automatically ingested and tokenized into formal conditions.
                </p>
              </div>
              <div className="card p-4 bg-surface-panel border-line space-y-2">
                <span className="text-cyan-400 font-semibold">PDF Documents (.pdf)</span>
                <p className="text-text-dim font-sans">
                  Native digital text extracted via PyMuPDF; scanned / image-only pages processed via local Tesseract OCR.
                </p>
              </div>
            </div>
            <CodeBlock
              language="markdown"
              filename="requirements.md — Example format"
              code={`## REQ-001: Order Creation
The API must create orders with valid items and prices.
- REQ-001.C1: POST /orders returns HTTP 201 for valid payloads
- REQ-001.C2: Response body includes order_id and created_at timestamp

## REQ-002: Payment Authorization
Payment must be validated before order confirmation.
- REQ-002.C1: Orders with insufficient balance are rejected with HTTP 402`}
            />
          </section>

          {/* Section 4: 5-Stage Workflow */}
          <section id="workflow" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              4. 5-Stage Verification Workflow
            </h2>
            <div className="space-y-3 text-xs font-mono">
              {[
                {
                  color: 'text-accent',
                  bg: 'border-accent/20 bg-accent/5',
                  title: 'STAGE 1: Ingestion & AST Indexing',
                  body: "Safely unzips repository with path-traversal and zip-bomb defenses. Parses functions, classes, imports, assertions, and tests using Python's ast stdlib without executing untrusted code.",
                },
                {
                  color: 'text-teal-400',
                  bg: 'border-teal-500/20 bg-teal-950/10',
                  title: 'STAGE 2: Hybrid Candidate Retrieval',
                  body: 'Combines rank-BM25 natural language search with AST structural graph traversal to locate relevant implementation symbols and test functions for each acceptance condition.',
                },
                {
                  color: 'text-cyan-400',
                  bg: 'border-cyan-500/20 bg-cyan-950/10',
                  title: 'STAGE 3: Evidence Linking & Verbatim Validation',
                  body: 'Requires every evidence link to match verbatim AST assertion statements in the repository. Fabricated lines or hallucinations are discarded.',
                },
                {
                  color: 'text-amber-400',
                  bg: 'border-amber-500/20 bg-amber-950/10',
                  title: 'STAGE 4: Agentic Investigation Loop (LangGraph)',
                  body: 'If conditions remain unverified, a bounded multi-turn agentic loop uses Groq (openai/gpt-oss-120b) to propose targeted searches and symbol expansions.',
                },
                {
                  color: 'text-verified',
                  bg: 'border-verified/20 bg-verified/5',
                  title: 'STAGE 5: Sandboxed Test Execution & Verdict Computation',
                  body: 'Runs pytest in a sealed Docker container and applies mathematical logic to determine Verified, Failed, or Unverified for each acceptance condition.',
                },
              ].map((stage, i) => (
                <div key={i} className={`p-4 rounded-lg border ${stage.bg} space-y-1.5`}>
                  <div className={`flex items-center gap-2 font-bold ${stage.color}`}>
                    <span>{stage.title}</span>
                  </div>
                  <p className="text-text-dim font-sans text-xs leading-relaxed">{stage.body}</p>
                </div>
              ))}
            </div>
          </section>

          {/* Section 5: Verdict Semantics */}
          <section id="verdicts" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              5. Deterministic Verdict Semantics
            </h2>
            <div className="overflow-x-auto border border-line rounded-lg">
              <table className="w-full text-xs font-mono text-left">
                <thead className="bg-surface-panel border-b border-line text-text-muted">
                  <tr>
                    <th className="p-3">Verdict</th>
                    <th className="p-3">Required Proof</th>
                    <th className="p-3">Consequence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  <tr className="hover:bg-surface-lift">
                    <td className="p-3 text-verified font-bold">Verified</td>
                    <td className="p-3 font-sans text-text-dim">AST symbol link + Valid assertion quote + Passing pytest outcome</td>
                    <td className="p-3 font-sans text-text-muted">Requirement fully satisfied by code &amp; tests.</td>
                  </tr>
                  <tr className="hover:bg-surface-lift">
                    <td className="p-3 text-failed font-bold">Failed</td>
                    <td className="p-3 font-sans text-text-dim">Linked test execution produced an AssertionError or test defect</td>
                    <td className="p-3 font-sans text-text-muted">Pinpointed to exact line &amp; test failure diff.</td>
                  </tr>
                  <tr className="hover:bg-surface-lift">
                    <td className="p-3 text-unverified font-bold">Unverified</td>
                    <td className="p-3 font-sans text-text-dim">Missing test coverage, ambiguous symbols, or test collection failure</td>
                    <td className="p-3 font-sans text-text-muted">Classified with machine-readable reason code.</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div className="text-xs font-mono text-text-muted p-3 rounded-lg bg-surface-panel border border-line space-y-1.5">
              <div className="font-semibold text-text">Reason Codes (Unverified)</div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-1 text-[11px]">
                {[
                  ['UNV_NO_COVERING_TEST', 'No test linked to this condition'],
                  ['UNV_CONFLICTING_EVIDENCE', 'Some tests pass, some fail'],
                  ['UNV_EXECUTION_UNAVAILABLE', 'Docker execution was not possible'],
                  ['UNV_PARTIAL_COVERAGE', 'Only some conditions covered'],
                  ['UNV_BUDGET_EXHAUSTED', 'Investigation iteration cap reached'],
                  ['UNV_NOT_TESTABLE', 'Condition flagged as non-verifiable'],
                ].map(([code, desc]) => (
                  <div key={code} className="flex items-start gap-2">
                    <code className="text-accent flex-shrink-0">{code}</code>
                    <span className="text-text-muted font-sans">{desc}</span>
                  </div>
                ))}
              </div>
            </div>
          </section>

          {/* Section 6: Evidence Linking */}
          <section id="evidence" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              6. Evidence Linking &amp; AST Proof
            </h2>
            <p className="text-text-dim text-sm">
              SpecTrail enforces strict quote integrity. When an LLM proposes that test <code className="text-accent px-1 rounded bg-surface border border-line text-xs">test_orders.py::test_create</code> covers <code className="text-accent px-1 rounded bg-surface border border-line text-xs">REQ-001</code>:
            </p>
            <ul className="list-none text-xs font-mono text-text-dim space-y-2">
              {[
                'The engine verifies test_create exists in the indexed AST with exact file path.',
                'All AST assert nodes and comparison operators inside are extracted verbatim.',
                'The proposed quote must match repository source exactly — no paraphrasing.',
                'If the quote differs by even a single character, the candidate is instantly rejected.',
              ].map((item, i) => (
                <li key={i} className="flex items-start gap-2 p-2.5 rounded bg-surface-panel border border-line">
                  <span className="text-accent font-bold flex-shrink-0">{i + 1}.</span>
                  <span className="font-sans">{item}</span>
                </li>
              ))}
            </ul>
            <CodeBlock
              language="python"
              filename="Evidence chain example"
              code={`# REQ-001 → create_order() → test_create_order()
# Verbatim assertion matched at tests/test_orders.py:51
assert response.status_code == 201
#      ^^^^^^^^^^^^^^^^^^^^^^      ← exact quote stored in evidence record`}
            />
          </section>

          {/* Section 7: Security */}
          <section id="security" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              7. Docker Sandbox &amp; Security
            </h2>
            <p className="text-text-dim text-sm">
              Untrusted code is dangerous. SpecTrail provides hardened sandboxing with every Docker execution:
            </p>
            <CodeBlock
              language="bash"
              filename="Docker security flags applied"
              code={`docker run \\
  --network none \\          # No egress or ingress network
  --read-only \\             # Root filesystem strictly read-only
  --cap-drop ALL \\          # Drops all Linux capabilities
  --security-opt no-new-privileges \\
  --memory 512m \\           # Hard memory limit
  --cpus 1 \\                # CPU bound
  --tmpfs /tmp:size=128m \\  # Writable temp only
  spectrail-runner:latest pytest`}
            />
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs font-mono">
              {[
                { icon: '🔒', title: 'Network isolation', desc: '--network none prevents any data exfiltration or external calls' },
                { icon: '📁', title: 'Read-only root', desc: 'Filesystem is immutable; temp writes limited to /tmp tmpfs' },
                { icon: '🛡️', title: 'Capability drop', desc: '--cap-drop ALL removes all Linux capabilities including root' },
                { icon: '⏱️', title: 'Execution timeout', desc: 'Hard kill after configurable timeout prevents infinite loops' },
              ].map((item) => (
                <div key={item.title} className="p-3 rounded-lg bg-surface-panel border border-line space-y-1">
                  <div className="flex items-center gap-2 font-semibold text-text">
                    <span>{item.icon}</span>
                    <span>{item.title}</span>
                  </div>
                  <p className="text-text-muted font-sans text-[11px]">{item.desc}</p>
                </div>
              ))}
            </div>
          </section>

          {/* Section 8: Mutation Testing */}
          <section id="mutation" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              8. Mutation Testing Benchmark
            </h2>
            <p className="text-text-dim text-sm">
              A passing test suite can be superficial if tests lack assertions. SpecTrail includes a built-in AST Mutation Testing Engine:
            </p>
            <div className="p-4 rounded-lg bg-surface-panel border border-line space-y-3 text-xs font-mono">
              <div className="text-teal-400 font-semibold">Mutator Operators (applied to source AST):</div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-[11px]">
                {[
                  ['gt_to_lt', '> → <'],
                  ['gte_to_lte', '>= → <='],
                  ['eq_to_neq', '== → !='],
                  ['bool_and_to_or', 'and → or'],
                  ['unary_not_add', '! added'],
                  ['const_true_to_false', 'True → False'],
                ].map(([key, label]) => (
                  <div key={key} className="flex items-center gap-1.5 p-1.5 rounded bg-surface border border-line">
                    <code className="text-accent">{key}</code>
                    <span className="text-text-muted">({label})</span>
                  </div>
                ))}
              </div>
              <p className="text-text-dim font-sans leading-relaxed">
                Each mutant is an AST-modified copy of your source. If your test suite fails to detect the mutation, the mutant <strong className="text-rose-400">survives</strong>. Mutation Score = killed / total. A high score (≥ 80%) indicates assertion-rich, meaningful tests.
              </p>
            </div>
          </section>

          {/* Section 9: Incremental Verification */}
          <section id="incremental" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              9. Incremental Verification
            </h2>
            <p className="text-text-dim text-sm">
              To minimize latency and token expenditure, SpecTrail implements SHA-256 caching for LLM inference prompts and AST symbol extraction. If a source file has not changed, its verification subgraph is reused.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs font-mono">
              {[
                { label: 'Cache Hits', desc: 'LLM responses reused from prior runs with identical prompt hash' },
                { label: 'Symbol Cache', desc: 'AST extraction skipped for unchanged source files' },
                { label: 'Incremental Mode', desc: 'Only re-runs verification for files modified since last run' },
              ].map((item) => (
                <div key={item.label} className="p-3 rounded-lg bg-surface-panel border border-line space-y-1">
                  <span className="font-semibold text-accent">{item.label}</span>
                  <p className="text-text-muted font-sans text-[11px]">{item.desc}</p>
                </div>
              ))}
            </div>
          </section>

          {/* Section 10: Troubleshooting */}
          <section id="troubleshooting" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              10. Troubleshooting &amp; FAQs
            </h2>
            <div className="space-y-3 text-xs font-mono">
              {[
                {
                  q: 'Why is my requirement marked Unverified?',
                  a: 'Check the reason code in the Evidence Drawer (e.g. UNV_NO_COVERING_TEST, UNV_CONFLICTING_EVIDENCE). It indicates exactly what proof is missing. Often means no test asserts the specific behavior required by that condition.',
                },
                {
                  q: 'What happens if Docker is unavailable?',
                  a: 'SpecTrail falls back to Analysis-Only mode (SPECTRAIL_EXEC_MODE=disabled) where AST analysis and linking run, while runtime test execution is safely bypassed.',
                },
                {
                  q: 'Can I verify requirements written in PDF format?',
                  a: 'Yes. PyMuPDF extracts digital text directly. Scanned PDFs are processed via Tesseract OCR. Quality depends on scan resolution.',
                },
                {
                  q: 'How do I increase the investigation depth?',
                  a: 'Set SPECTRAIL_MAX_INVESTIGATION_ITERATIONS=N in your environment. The default is 3. Higher values improve coverage but increase LLM token usage.',
                },
              ].map((faq) => (
                <div key={faq.q} className="p-4 rounded-lg bg-surface border border-line space-y-1.5">
                  <span className="text-accent font-semibold text-[11px] font-sans">Q: {faq.q}</span>
                  <p className="text-text-dim font-sans leading-relaxed">{faq.a}</p>
                </div>
              ))}
            </div>
          </section>

          {/* ── Prev / Next navigation ── */}
          <nav className="flex items-center justify-between gap-4 pt-6 border-t border-line" aria-label="Section navigation">
            {prevSection ? (
              <button
                type="button"
                onClick={() => handleNavClick(prevSection.id)}
                className="flex items-center gap-2 px-4 py-2 rounded-lg border border-line bg-surface hover:bg-surface-lift text-xs font-mono text-text-dim hover:text-text transition-colors"
              >
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                </svg>
                <span>{prevSection.title}</span>
              </button>
            ) : (
              <div />
            )}
            {nextSection ? (
              <button
                type="button"
                onClick={() => handleNavClick(nextSection.id)}
                className="flex items-center gap-2 px-4 py-2 rounded-lg border border-line bg-surface hover:bg-surface-lift text-xs font-mono text-text-dim hover:text-text transition-colors"
              >
                <span>{nextSection.title}</span>
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                </svg>
              </button>
            ) : (
              <div />
            )}
          </nav>
        </div>
      </div>
    </div>
  )
}
