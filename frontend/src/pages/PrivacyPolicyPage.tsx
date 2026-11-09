/**
 * PrivacyPolicyPage — privacy policy for SpecTrail.
 *
 * Describes what data the application collects and processes, including:
 * - Uploaded requirements documents (markdown/text)
 * - Source code archives (ZIP)
 * - Generated verification reports
 * - Execution traces
 * - Model provider requests
 * - Operational logs
 *
 * Explains retention/deletion based on actual TTL/cleanup implementation.
 * Flags policy details the project owner must supply before public launch.
 */

import { useState } from 'react'

export function PrivacyPolicyPage({ onClose }: { onClose?: () => void }) {
  const handleClose = onClose ?? (() => {
    if (typeof window !== 'undefined' && window.history.length > 1) {
      window.history.back()
    } else if (typeof window !== 'undefined') {
      window.location.href = '/'
    }
  })
  const [expanded, setExpanded] = useState<Record<string, boolean>>({
    collection: true,
    processing: false,
    retention: false,
    sharing: false,
    security: false,
    rights: false,
    contact: false,
  })

  const sections = [
    {
      id: 'collection',
      title: 'Data we collect',
      content: (
        <div className="space-y-4">
          <p className="text-body-base">
            SpecTrail collects only the data you explicitly provide to perform requirements verification:
          </p>
          <ul className="space-y-3 list-disc list-inside text-body-base">
            <li>
              <strong>Requirements documents</strong> — Markdown (.md) or plain text (.txt) files
              describing functional requirements and acceptance criteria. Maximum 1 MB.
            </li>
            <li>
              <strong>Source code archives</strong> — ZIP archives containing your Python project.
              Maximum 5 MB compressed. We extract and analyze the code statically.
            </li>
            <li>
              <strong>Optional upload access code</strong> — If the server administrator has configured
              <code className="font-tech text-xs">SPECTRAIL_UPLOAD_CODE</code>, you must provide it via the
              <code className="font-tech text-xs">X-Upload-Code</code> header. This code is never stored in plaintext on disk.
            </li>
            <li>
              <strong>Optional admin secret</strong> — For administrative endpoints only
              (<code className="font-tech text-xs">/admin/status</code>, <code className="font-tech text-xs">/admin/cleanup</code>), provided via
              <code className="font-tech text-xs">X-Admin-Secret</code> header.
            </li>
          </ul>
          <p className="text-tech">
            We do not collect personal identifiers (names, emails, IP addresses beyond transient request logs),
            authentication credentials for external services, or any data not strictly required for the
            verification process.
          </p>
        </div>
      ),
    },
    {
      id: 'processing',
      title: 'How we process your data',
      content: (
        <div className="space-y-4">
          <p className="text-body-base">
            Your uploaded data is processed to produce a deterministic verification report:
          </p>
          <ol className="space-y-3 list-decimal list-inside text-body-base">
            <li>
              <strong>Archive extraction</strong> — Your ZIP is extracted in an isolated, ephemeral
              filesystem. Extraction limits: 5 MB compressed, 15 MB uncompressed, 300 files,
              10 directory levels. Only allowed extensions (.py, .md, .txt, .toml, .cfg, .ini, .json)
              are accepted. Path traversal, symlinks, and special files are rejected.
            </li>
            <li>
              <strong>Static analysis</strong> — We build an AST index of symbols, tests, and
              documentation. No code is executed during this phase.
            </li>
            <li>
              <strong>Requirements extraction</strong> — If you upload a requirements document, we
              parse it into structured requirements and acceptance conditions. If the LLM is
              configured, it may enrich the parsed structure; otherwise we fall back to deterministic
              parsing.
            </li>
            <li>
              <strong>Test execution (conditional)</strong> — In this hosted demonstration, arbitrary
              user-uploaded code and tests are <em>never executed</em>. Ingestion performs purely static
              AST analysis and requirement linking. Only the bundled golden demonstration (orders_api)
              executes its tests through an allowlisted, trusted path. In future Option C deployments
              with dedicated worker isolation, tests run in a restricted container
              (<code className="font-tech text-xs">--network none</code>, <code className="font-tech text-xs">--cap-drop ALL</code>, read-only root).
            </li>
            <li>
              <strong>Evidence linking</strong> — We use hybrid BM25 + structural retrieval to link
              each acceptance condition to candidate code symbols, tests, and documentation. An LLM
              (if configured) proposes links; a deterministic validator accepts or rejects them
              based on exact quote matching and kind constraints.
            </li>
            <li>
              <strong>Status computation</strong> — A deterministic engine assigns{' '}
              <span className="status-pill status-verified">Verified</span>,{' '}
              <span className="status-pill status-failed">Failed</span>, or{' '}
              <span className="status-pill status-unverified">Unverified</span> to each condition
              based solely on validated evidence and test outcomes. No LLM output influences the final status.
            </li>
            <li>
              <strong>Report assembly</strong> — The final JSON report includes requirements,
              conditions, validated evidence links, test results, traces, and a summary.
            </li>
          </ol>
          <p className="text-tech">
            The LLM (if configured) is only consulted for structured extraction and evidence
            proposals. It never decides final statuses, and its output is validated deterministically.
          </p>
        </div>
      ),
    },
    {
      id: 'retention',
      title: 'Retention and deletion',
      content: (
        <div className="space-y-4">
          <p className="text-body-base">
            SpecTrail automatically deletes job data after a configurable TTL (time-to-live):
          </p>
          <ul className="space-y-3 list-disc list-inside text-body-base">
            <li>
              <strong>Default TTL:</strong> 24 hours{' '}
              <code className="font-tech text-xs">SPECTRAIL_JOB_TTL_SECONDS=86400</code>.
            </li>
            <li>
              <strong>Cleanup interval:</strong> Every hour{' '}
              <code className="font-tech text-xs">SPECTRAIL_CLEANUP_INTERVAL_SECONDS=3600</code>.
              A background thread scans job directories and deletes those older than the TTL.
            </li>
            <li>
              <strong>Active jobs are never deleted:</strong> Jobs in progress (stages other than
              <code className="font-tech text-xs">completed</code> or <code className="font-tech text-xs">failed</code>)
              are protected from cleanup.
            </li>
            <li>
              <strong>In-memory store:</strong> Job metadata is held in memory during processing and
              cleared on server restart. Disk artifacts (reports, traces, extracted source) persist
              until the TTL expires.
            </li>
            <li>
              <strong>Manual cleanup:</strong> Administrators can trigger immediate cleanup via
              <code className="font-tech text-xs">POST /admin/cleanup</code> (requires admin secret if configured).
            </li>
          </ul>
          <p className="text-tech">
            <strong>Owner action required:</strong> Configure{' '}
            <code className="font-tech text-xs">SPECTRAIL_JOB_TTL_SECONDS</code> and{' '}
            <code className="font-tech text-xs">SPECTRAIL_CLEANUP_INTERVAL_SECONDS</code> in your
            deployment environment. The defaults above are suitable for most public demos; production
            deployments may need shorter TTLs for compliance.
          </p>
        </div>
      ),
    },
    {
      id: 'sharing',
      title: 'Third-party sharing',
      content: (
        <div className="space-y-4">
          <p className="text-body-base">
            SpecTrail may send data to external AI providers only when configured by the system administrator:
          </p>
          <ul className="space-y-3 list-disc list-inside text-body-base">
            <li>
              <strong>Google Gemini API (Requirements Extraction)</strong> — If{' '}
              <code className="font-tech text-xs">GEMINI_API_KEY</code> is configured, requirement text and
              extraction prompts are sent to the Google Gemini API for structured requirement parsing.
              Uploaded requirement documents and prompt contexts are processed by Google according to the
              applicable Google Cloud / Gemini API terms of service. Standard/free-tier privacy terms may
              retain input data for service improvement; enterprise zero-retention agreements require
              commercial terms.
            </li>
            <li>
              <strong>Groq API (Agentic Evidence Investigation & Failure Analysis)</strong> — If{' '}
              <code className="font-tech text-xs">GROQ_API_KEY</code> is configured, unresolved verification
              conditions, code snippets, and AST symbol references are sent to the Groq API for bounded
              evidence investigation requests. Data processing is governed by Groq's data handling policies
              and terms of service.
            </li>
            <li>
              <strong>No other third parties.</strong> We do not share data with analytics,
              advertising, or tracking services. No advertising cookies are set.
            </li>
          </ul>
          <p className="text-tech">
            <strong>Configuration note:</strong> Provider endpoints can be customized using{' '}
            <code className="font-tech text-xs">GEMINI_BASE_URL</code> and{' '}
            <code className="font-tech text-xs">GROQ_BASE_URL</code>. If you operate in a regulated
            environment, ensure appropriate Data Processing Agreements (DPAs) or enterprise privacy tiers
            are established.
          </p>
        </div>
      ),
    },
    {
      id: 'security',
      title: 'Security measures',
      content: (
        <div className="space-y-4">
          <ul className="space-y-3 list-disc list-inside text-body-base">
            <li>
              <strong>HTTPS enforced in production</strong> — Caddy reverse proxy provides automatic
              TLS. Security headers: <code className="font-tech text-xs">X-Content-Type-Options: nosniff</code>,
              <code className="font-tech text-xs">X-Frame-Options: DENY</code>,
              <code className="font-tech text-xs">Referrer-Policy</code>, HSTS.
            </li>
            <li>
              <strong>Request size limits</strong> — 10 MB enforced at both Caddy and FastAPI
              middleware (handles chunked encoding).
            </li>
            <li>
              <strong>Upload authentication</strong> — Optional{' '}
              <code className="font-tech text-xs">SPECTRAIL_UPLOAD_CODE</code> and{' '}
              <code className="font-tech text-xs">SPECTRAIL_ADMIN_SECRET</code> via headers only (never query parameters).
            </li>
            <li>
              <strong>Job ownership</strong> — Jobs are bound to the upload code used at creation.
              HMAC-SHA256 tokens are stored on disk; raw codes are never persisted.
            </li>
            <li>
              <strong>Execution boundaries</strong> — Uploaded code is not executed in hosted mode.
              Option C container runner infrastructure uses <code className="font-tech text-xs">--network none</code>,
              <code className="font-tech text-xs">--cap-drop ALL</code>, <code className="font-tech text-xs">--read-only</code> root filesystem.
            </li>
            <li>
              <strong>Rate limiting</strong> — Per-client-IP sliding window (default 10 req/60s)
              on upload endpoints.
            </li>
            <li>
              <strong>Global token budget</strong> — Optional daily input-token cap
              (<code className="font-tech text-xs">SPECTRAIL_DAILY_TOKENS_CAP</code>) enforced atomically
              across concurrent jobs.
            </li>
            <li>
              <strong>No secrets in logs/responses</strong> — API keys, HMAC secrets, and upload
              codes are never logged, returned in responses, or included in traces.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'rights',
      title: 'Your rights',
      content: (
        <div className="space-y-4">
          <p className="text-body-base">
            Because SpecTrail processes only the data you explicitly upload for a single
            verification task, traditional data subject rights apply as follows:
          </p>
          <ul className="space-y-3 list-disc list-inside text-body-base">
            <li>
              <strong>Access</strong> — You can retrieve your job's report and trace via{' '}
              <code className="font-tech text-xs">GET /api/jobs/{'{'}job_id{'}'}/report</code> and{' '}
              <code className="font-tech text-xs">/trace</code> using the same upload code.
            </li>
            <li>
              <strong>Deletion</strong> — Job data is automatically deleted after the TTL.
              You can also request immediate deletion by contacting the administrator (who can
              run <code className="font-tech text-xs">POST /admin/cleanup</code>).
            </li>
            <li>
              <strong>Portability</strong> — The report is downloadable as JSON from the results
              page. Traces are available as JSONL.
            </li>
            <li>
              <strong>Rectification</strong> — Not applicable; we do not maintain persistent
              profiles or derived personal data.
            </li>
            <li>
              <strong>Objection/Restriction</strong> — You control what you upload. If you do not
              want data sent to external AI providers, ensure{' '}
              <code className="font-tech text-xs">GEMINI_API_KEY</code> and{' '}
              <code className="font-tech text-xs">GROQ_API_KEY</code> remain unset (SpecTrail will
              run in deterministic heuristic mode).
            </li>
          </ul>
          <p className="text-tech">
            <strong>Owner action required:</strong> If you operate under GDPR, CCPA, or similar
            regulations, you may need to add a Data Processing Addendum, designate a Data
            Protection Officer, or provide a representative in the relevant jurisdiction.
            This section should be reviewed by legal counsel before public launch.
          </p>
        </div>
      ),
    },
    {
      id: 'contact',
      title: 'Contact and policy updates',
      content: (
        <div className="space-y-4">
          <p className="text-text font-medium">
            <strong>OWNER ACTION REQUIRED:</strong> Replace the placeholders below with your
            actual contact details and legal information before deploying publicly.
          </p>
          <dl className="space-y-3 text-body-base">
            <dt className="font-semibold text-text">Data controller</dt>
            <dd className="text-text-dim pl-4 font-tech text-[11px]">[Your organization name / legal entity]</dd>

            <dt className="font-semibold text-text">Contact email</dt>
            <dd className="text-text-dim pl-4 font-tech text-[11px]">[privacy@example.com]</dd>

            <dt className="font-semibold text-text">Legal jurisdiction</dt>
            <dd className="text-text-dim pl-4 font-tech text-[11px]">
              [e.g., European Union, State of California, USA]
            </dd>

            <dt className="font-semibold text-text">Data Protection Officer (if required)</dt>
            <dd className="text-text-dim pl-4 font-tech text-[11px]">
              [Name / contact or 'Not appointed']
            </dd>

            <dt className="font-semibold text-text">Effective date</dt>
            <dd className="text-text-dim pl-4 font-tech text-[11px]">[YYYY-MM-DD]</dd>

            <dt className="font-semibold text-text">Last updated</dt>
            <dd className="text-text-dim pl-4 font-tech text-[11px]">[YYYY-MM-DD]</dd>
          </dl>
          <p className="text-tech">
            This policy may be updated as the application evolves. Material changes will be
            communicated via the application UI or your registered contact method.
          </p>
        </div>
      ),
    },
  ]

  return (
    <div className="min-h-screen bg-ink flex flex-col relative">
      {/* Subtle topographic background motion */}
      <div className="bg-motion" aria-hidden="true">
        <div className="topo-motion" />
      </div>
      {/* Header */}
      <header className="border-b border-line bg-ink/80 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <svg width="28" height="28" viewBox="0 0 32 32" fill="none" className="text-accent" aria-hidden="true">
              <rect width="32" height="32" rx="8" stroke="currentColor" strokeWidth="1.5" />
              <path d="M8 10h10M8 15h14M8 20h8" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
              <circle cx="24" cy="20" r="5" stroke="currentColor" strokeWidth="2" />
              <path d="M22 20l1.5 1.5L26 18.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <span className="font-semibold text-lg text-text tracking-tight">SpecTrail</span>
          </div>
          <button
            onClick={handleClose}
            className="text-xs font-tech text-text-muted hover:text-text transition-colors"
          >
            ← Back to SpecTrail
          </button>
        </div>
      </header>

      <main id="main-content" className="flex-1 flex flex-col">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 py-12 flex-1">
          <div className="space-y-8">
            {/* Title */}
            <div className="space-y-3">
              <h1 className="text-text tracking-tight">Privacy Policy</h1>
              <p className="text-tech">
                Last updated: <strong>[YYYY-MM-DD — OWNER MUST UPDATE]</strong>
              </p>
            </div>

            {/* Table of Contents */}
            <nav className="surface-card p-4 space-y-2" aria-label="Table of contents">
              <p className="section-label">Contents</p>
              <ul className="space-y-1.5">
                {sections.map((s) => (
                  <li key={s.id}>
                    <button
                      onClick={() => setExpanded((p) => ({ ...p, [s.id]: !p[s.id] }))}
                      className="text-sm font-body text-text-muted hover:text-text transition-colors
                        text-left w-full px-2 py-1.5 rounded-md hover:bg-surface-lift"
                    >
                      {s.title}
                    </button>
                  </li>
                ))}
              </ul>
            </nav>

            {/* Sections */}
            {sections.map((s) => (
              <section
                key={s.id}
                id={s.id}
                className="surface-card p-6 space-y-4"
                aria-labelledby={`${s.id}-title`}
              >
                <div className="flex items-center justify-between gap-4">
                  <h2
                    id={`${s.id}-title`}
                    className="text-heading font-semibold text-text flex-1"
                  >
                    {s.title}
                  </h2>
                  <button
                    onClick={() => setExpanded((p) => ({ ...p, [s.id]: !p[s.id] }))}
                    className="flex-shrink-0 p-1.5 rounded-md text-text-muted hover:text-text hover:bg-surface-lift transition-colors"
                    aria-expanded={expanded[s.id]}
                    aria-controls={`${s.id}-content`}
                  >
                    {expanded[s.id] ? (
                      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                        <path d="M12 12V8M8 12l4-4 4 4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
                      </svg>
                    ) : (
                      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                        <path d="M8 8l4 4 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
                      </svg>
                    )}
                  </button>
                </div>
                <div
                  id={`${s.id}-content`}
                  className={`transition-all duration-300 ease-out overflow-hidden ${expanded[s.id] ? 'max-h-[600px] opacity-100' : 'max-h-0 opacity-0'}`}
                >
                  <div className="pt-2">{s.content}</div>
                </div>
              </section>
            ))}
          </div>
        </div>
      </main>
    </div>
  )
}
