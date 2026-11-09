import { useState, useEffect } from 'react'
import { Link } from '../router'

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
          SpecTrail Architecture & Verification Guide
        </h1>
        <p className="text-text-dim text-sm max-w-3xl font-sans">
          Complete engineering reference covering deterministic proof rules, AST evidence linking, network-isolated container execution, and mutation testing benchmarks.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-8 items-start">
        {/* ───── Sidebar Navigation ───── */}
        <aside className="lg:col-span-1 sticky top-24 space-y-4 bg-surface-panel/80 border border-line rounded-xl p-4 backdrop-blur-md">
          <p className="text-[11px] uppercase tracking-wider font-mono font-semibold text-text-muted px-2">
            Table of Contents
          </p>
          <nav className="space-y-1 font-mono text-xs" aria-label="Documentation sections">
            {SECTIONS.map((sec) => {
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
                    <span className="text-[9px] px-1.5 py-0.2 rounded bg-surface border border-line text-text-muted group-hover:text-text">
                      {sec.badge}
                    </span>
                  )}
                </button>
              )
            })}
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
              1. Overview & Core Philosophy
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
              2. Quickstart & Setup
            </h2>
            <p className="text-text-dim text-sm">
              SpecTrail can be run locally in development mode or deployed in production with Docker sandboxing.
            </p>
            <div className="bg-surface-panel border border-line rounded-lg p-4 font-mono text-xs text-text-dim space-y-3">
              <div className="text-text-muted"># 1. Clone repository and set up Python virtual environment</div>
              <pre className="text-accent bg-surface p-3 rounded overflow-x-auto">
{`git clone https://github.com/cressica18/Spectrail.git
cd Spectrail
python3 -m venv venv && source venv/bin/activate
pip install -r backend/requirements.txt`}
              </pre>

              <div className="text-text-muted"># 2. Run backend FastAPI server</div>
              <pre className="text-accent bg-surface p-3 rounded overflow-x-auto">
{`./venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload`}
              </pre>

              <div className="text-text-muted"># 3. In another terminal, start frontend</div>
              <pre className="text-accent bg-surface p-3 rounded overflow-x-auto">
{`cd frontend && npm install && npm run dev`}
              </pre>
            </div>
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
                  Structured headers (<code className="text-text"># REQ-001</code>) and acceptance bullet items. Best for version-controlled design documents.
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
          </section>

          {/* Section 4: 5-Stage Verification Workflow */}
          <section id="workflow" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              4. 5-Stage Verification Workflow
            </h2>
            <div className="space-y-4 text-xs font-mono">
              <div className="p-4 rounded-lg bg-surface-panel border border-line space-y-1.5">
                <div className="flex items-center gap-2 text-accent font-bold">
                  <span>STAGE 1: Ingestion & AST Indexing</span>
                </div>
                <p className="text-text-dim font-sans text-xs">
                  Safely unzips repository with path-traversal and zip-bomb defenses. Parses functions, classes, imports, assertions, and tests using Python's <code className="text-text">ast</code> stdlib without executing untrusted code.
                </p>
              </div>

              <div className="p-4 rounded-lg bg-surface-panel border border-line space-y-1.5">
                <div className="flex items-center gap-2 text-teal-400 font-bold">
                  <span>STAGE 2: Hybrid Candidate Retrieval</span>
                </div>
                <p className="text-text-dim font-sans text-xs">
                  Combines rank-BM25 natural language search with AST structural graph traversal to locate relevant implementation symbols and test functions for each acceptance condition.
                </p>
              </div>

              <div className="p-4 rounded-lg bg-surface-panel border border-line space-y-1.5">
                <div className="flex items-center gap-2 text-cyan-400 font-bold">
                  <span>STAGE 3: Evidence Linking & Verbatim Validation</span>
                </div>
                <p className="text-text-dim font-sans text-xs">
                  Requires every evidence link to match verbatim AST assertion statements in the repository. Fabricated lines or hallucinations are discarded.
                </p>
              </div>

              <div className="p-4 rounded-lg bg-surface-panel border border-line space-y-1.5">
                <div className="flex items-center gap-2 text-amber-400 font-bold">
                  <span>STAGE 4: Agentic Investigation Loop (LangGraph)</span>
                </div>
                <p className="text-text-dim font-sans text-xs">
                  If conditions remain unverified, a bounded multi-turn agentic loop uses Groq (<code className="text-text">openai/gpt-oss-120b</code>) to propose targeted searches and symbol expansions.
                </p>
              </div>

              <div className="p-4 rounded-lg bg-surface-panel border border-line space-y-1.5">
                <div className="flex items-center gap-2 text-verified font-bold">
                  <span>STAGE 5: Sandboxed Test Execution & Verdict Computation</span>
                </div>
                <p className="text-text-dim font-sans text-xs">
                  Runs <code className="text-text">pytest</code> in a sealed Docker container and applies mathematical logic to determine <strong className="text-verified">Verified</strong>, <strong className="text-failed">Failed</strong>, or <strong className="text-unverified">Unverified</strong>.
                </p>
              </div>
            </div>
          </section>

          {/* Section 5: Deterministic Verdict Semantics */}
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
                    <td className="p-3 font-sans text-text-dim">
                      AST symbol link + Valid assertion quote + Passing pytest outcome
                    </td>
                    <td className="p-3 font-sans text-text-muted">Requirement fully satisfied by code & tests.</td>
                  </tr>
                  <tr className="hover:bg-surface-lift">
                    <td className="p-3 text-failed font-bold">Failed</td>
                    <td className="p-3 font-sans text-text-dim">
                      Linked test execution produced an AssertionError or test defect
                    </td>
                    <td className="p-3 font-sans text-text-muted">Pinpointed to exact line & test failure diff.</td>
                  </tr>
                  <tr className="hover:bg-surface-lift">
                    <td className="p-3 text-unverified font-bold">Unverified</td>
                    <td className="p-3 font-sans text-text-dim">
                      Missing test coverage, ambiguous symbols, or test collection failure
                    </td>
                    <td className="p-3 font-sans text-text-muted">Classified with machine-readable reason code.</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          {/* Section 6: Evidence Linking */}
          <section id="evidence" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              6. Evidence Linking & AST Proof
            </h2>
            <p className="text-text-dim text-sm">
              SpecTrail enforces strict quote integrity. When an LLM proposes that test <code className="text-accent">test_orders.py::test_create</code> covers <code className="text-accent">REQ-001</code>:
            </p>
            <ul className="list-disc list-inside text-xs font-mono text-text-dim space-y-2">
              <li>The engine checks whether <code className="text-text">test_create</code> exists in the indexed AST.</li>
              <li>It extracts all AST <code className="text-text">assert</code> nodes and comparison operators.</li>
              <li>It matches the quoted line verbatim against repository source code.</li>
              <li>If the quote differs or does not exist, the candidate is instantly rejected.</li>
            </ul>
          </section>

          {/* Section 7: Security */}
          <section id="security" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              7. Docker Sandbox & Security
            </h2>
            <p className="text-text-dim text-sm">
              Untrusted code is dangerous. SpecTrail provides hardened sandboxing:
            </p>
            <div className="p-4 rounded-lg bg-surface-panel border border-line font-mono text-xs space-y-2 text-text-dim">
              <div className="text-accent font-semibold">Docker Security Flags:</div>
              <ul className="space-y-1 list-disc list-inside">
                <li><code className="text-text">--network none</code>: No egress or ingress network connectivity.</li>
                <li><code className="text-text">--read-only</code>: Root filesystem is strictly read-only.</li>
                <li><code className="text-text">--cap-drop ALL</code>: Drops all Linux capabilities.</li>
                <li><code className="text-text">--security-opt no-new-privileges</code>: Prevents privilege escalation.</li>
                <li>Memory and CPU bounds with strict execution timeouts.</li>
              </ul>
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
            <div className="p-4 rounded-lg bg-surface-panel border border-line space-y-2 text-xs font-mono">
              <div className="text-teal-400 font-semibold">Mutator Operators:</div>
              <p className="text-text-dim font-sans">
                Mutates comparison operators (<code className="text-text">&gt;=</code> to <code className="text-text">&lt;</code>), boolean invert (<code className="text-text">and</code> to <code className="text-text">or</code>), return value swaps, and arithmetic flips. Evaluates how many mutants your test suite actively kills.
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
          </section>

          {/* Section 10: Troubleshooting */}
          <section id="troubleshooting" className="space-y-4 scroll-mt-24">
            <h2 className="text-2xl font-display font-bold text-text border-b border-line pb-2">
              10. Troubleshooting & FAQs
            </h2>
            <div className="space-y-3 text-xs font-mono">
              <div className="p-3.5 rounded bg-surface border border-line space-y-1">
                <span className="text-accent font-semibold">Q: Why is my requirement marked Unverified?</span>
                <p className="text-text-dim font-sans">
                  Check the reason code in the Evidence Drawer (e.g. <code className="text-text">UNV_TEST_MISSING</code>, <code className="text-text">UNV_AST_UNLINKED</code>). It indicates exactly what proof is missing.
                </p>
              </div>

              <div className="p-3.5 rounded bg-surface border border-line space-y-1">
                <span className="text-accent font-semibold">Q: What happens if Docker is unavailable?</span>
                <p className="text-text-dim font-sans">
                  SpecTrail falls back to Analysis-Only mode (<code className="text-text">SPECTRAIL_EXEC_MODE=disabled</code>) where AST analysis and linking run, while runtime test execution is safely bypassed.
                </p>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  )
}
