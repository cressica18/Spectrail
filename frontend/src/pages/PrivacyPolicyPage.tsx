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

export function PrivacyPolicyPage({ onClose }: { onClose: () => void }) {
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
          <p>SpecTrail collects only the data you explicitly provide to perform requirements verification:</p>
          <ul className="space-y-3 list-disc list-inside">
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
              <code>SPECTRAIL_UPLOAD_CODE</code>, you must provide it via the <code>X-Upload-Code</code>
              header. This code is never stored in plaintext on disk.
            </li>
            <li>
              <strong>Optional admin secret</strong> — For administrative endpoints only
              (<code>/admin/status</code>, <code>/admin/cleanup</code>), provided via
              <code>X-Admin-Secret</code> header.
            </li>
          </ul>
          <p className="text-slate-500 text-sm">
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
          <p>Your uploaded data is processed to produce a deterministic verification report:</p>
          <ol className="space-y-3 list-decimal list-inside">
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
              (<code>--network none</code>, <code>--cap-drop ALL</code>, read-only root).
            </li>
            <li>
              <strong>Evidence linking</strong> — We use hybrid BM25 + structural retrieval to link
              each acceptance condition to candidate code symbols, tests, and documentation. An LLM
              (if configured) proposes links; a deterministic validator accepts or rejects them
              based on exact quote matching and kind constraints.
            </li>
            <li>
              <strong>Status computation</strong> — A deterministic engine assigns <code>Verified</code>,
              <code>Failed</code>, or <code>Unverified</code> to each condition based solely on
              validated evidence and test outcomes. No LLM output influences the final status.
            </li>
            <li>
              <strong>Report assembly</strong> — The final JSON report includes requirements,
              conditions, validated evidence links, test results, traces, and a summary.
            </li>
          </ol>
          <p className="text-slate-500 text-sm">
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
          <p>SpecTrail automatically deletes job data after a configurable TTL (time-to-live):</p>
          <ul className="space-y-3 list-disc list-inside">
            <li>
              <strong>Default TTL:</strong> 24 hours (<code>SPECTRAIL_JOB_TTL_SECONDS=86400</code>).
            </li>
            <li>
              <strong>Cleanup interval:</strong> Every hour (<code>SPECTRAIL_CLEANUP_INTERVAL_SECONDS=3600</code>).
              A background thread scans job directories and deletes those older than the TTL.
            </li>
            <li>
              <strong>Active jobs are never deleted:</strong> Jobs in progress (stages other than
              <code>completed</code> or <code>failed</code>) are protected from cleanup.
            </li>
            <li>
              <strong>In-memory store:</strong> Job metadata is held in memory during processing and
              cleared on server restart. Disk artifacts (reports, traces, extracted source) persist
              until the TTL expires.
            </li>
            <li>
              <strong>Manual cleanup:</strong> Administrators can trigger immediate cleanup via
              <code>POST /admin/cleanup</code> (requires admin secret if configured).
            </li>
          </ul>
          <p className="text-slate-500 text-sm">
            <strong>Owner action required:</strong> Configure <code>SPECTRAIL_JOB_TTL_SECONDS</code>
            and <code>SPECTRAIL_CLEANUP_INTERVAL_SECONDS</code> in your deployment environment.
            The defaults above are suitable for most public demos; production deployments may need
            shorter TTLs for compliance.
          </p>
        </div>
      ),
    },
    {
      id: 'sharing',
      title: 'Third-party sharing',
      content: (
        <div className="space-y-4">
          <p>SpecTrail may send data to external services only as follows:</p>
          <ul className="space-y-3 list-disc list-inside">
            <li>
              <strong>Nebius Token Factory (LLM provider)</strong> — If <code>NEBIUS_API_KEY</code>
              and <code>NEBIUS_MODEL_ID</code> are configured, requirement text and prompts are
              sent to <code>https://api.tokenfactory.nebius.com/v1/</code> for structured
              extraction and evidence proposals. The request includes the requirements text and
              system/user prompts; no source code, API keys, or secrets are sent. Requests are
              cached (SHA-256 keyed) to minimize repeat calls.
            </li>
            <li>
              <strong>No other third parties.</strong> We do not share data with analytics,
              advertising, or tracking services. No cookies are set.
            </li>
          </ul>
          <p className="text-slate-500 text-sm">
            <strong>Owner action required:</strong> If you configure a different LLM provider
            endpoint (<code>NEBIUS_BASE_URL</code>) or model, update this section accordingly.
            Ensure you have a data processing agreement with your provider if required by law.
          </p>
        </div>
      ),
    },
    {
      id: 'security',
      title: 'Security measures',
      content: (
        <div className="space-y-4">
          <ul className="space-y-3 list-disc list-inside">
            <li>
              <strong>HTTPS enforced in production</strong> — Caddy reverse proxy provides automatic
              TLS. Security headers: <code>X-Content-Type-Options: nosniff</code>,
              <code>X-Frame-Options: DENY</code>, <code>Referrer-Policy</code>, HSTS.
            </li>
            <li>
              <strong>Request size limits</strong> — 10 MB enforced at both Caddy and FastAPI
              middleware (handles chunked encoding).
            </li>
            <li>
              <strong>Upload authentication</strong> — Optional <code>SPECTRAIL_UPLOAD_CODE</code>
              and <code>SPECTRAIL_ADMIN_SECRET</code> via headers only (never query parameters).
            </li>
            <li>
              <strong>Job ownership</strong> — Jobs are bound to the upload code used at creation.
              HMAC-SHA256 tokens are stored on disk; raw codes are never persisted.
            </li>
            <li>
              <strong>Execution boundaries</strong> — Uploaded code is not executed in hosted mode.
              Option C container runner infrastructure uses <code>--network none</code>,
              <code>--cap-drop ALL</code>, <code>--read-only</code> root filesystem.
            </li>
            <li>
              <strong>Rate limiting</strong> — Per-client-IP sliding window (default 10 req/60s)
              on upload endpoints.
            </li>
            <li>
              <strong>Global token budget</strong> — Optional daily input-token cap
              (<code>SPECTRAIL_DAILY_TOKENS_CAP</code>) enforced atomically across concurrent jobs.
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
          <p>Because SpecTrail processes only the data you explicitly upload for a single
          verification task, traditional data subject rights apply as follows:</p>
          <ul className="space-y-3 list-disc list-inside">
            <li>
              <strong>Access</strong> — You can retrieve your job's report and trace via{' '}
              <code>GET /api/jobs/{'{job_id}'}/report</code> and <code>/trace</code> using the
              same upload code.
            </li>
            <li>
              <strong>Deletion</strong> — Job data is automatically deleted after the TTL.
              You can also request immediate deletion by contacting the administrator (who can
              run <code>POST /admin/cleanup</code>).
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
              want data sent to the LLM provider, unset <code>NEBIUS_API_KEY</code> or
              <code>SPECTRAIL_JSON_MODE=0</code> (disables structured output mode).
            </li>
          </ul>
          <p className="text-slate-500 text-sm">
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
          <p className="text-red-400 text-sm font-medium">
            <strong>OWNER ACTION REQUIRED:</strong> Replace the placeholders below with your
            actual contact details and legal information before deploying publicly.
          </p>
          <dl className="space-y-3 text-sm">
            <dt className="font-medium text-slate-300">Data controller</dt>
            <dd className="text-slate-500 pl-4">[Your organization name / legal entity]</dd>

            <dt className="font-medium text-slate-300">Contact email</dt>
            <dd className="text-slate-500 pl-4">[privacy@example.com]</dd>

            <dt className="font-medium text-slate-300">Legal jurisdiction</dt>
            <dd className="text-slate-500 pl-4">[e.g., European Union, State of California, USA]</dd>

            <dt className="font-medium text-slate-300">Data Protection Officer (if required)</dt>
            <dd className="text-slate-500 pl-4">[Name / contact or 'Not appointed']</dd>

            <dt className="font-medium text-slate-300">Effective date</dt>
            <dd className="text-slate-500 pl-4">[YYYY-MM-DD]</dd>

            <dt className="font-medium text-slate-300">Last updated</dt>
            <dd className="text-slate-500 pl-4">[YYYY-MM-DD]</dd>
          </dl>
          <p className="text-slate-500 text-sm">
            This policy may be updated as the application evolves. Material changes will be
            communicated via the application UI or your registered contact method.
          </p>
        </div>
      ),
    },
  ]

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col">
      {/* Header */}
      <header className="border-b border-slate-800/60 bg-slate-950/80 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <svg width="28" height="28" viewBox="0 0 32 32" fill="none" aria-hidden="true">
              <rect width="32" height="32" rx="8" fill="#1a47d6"/>
              <path d="M8 10h10M8 15h14M8 20h8" stroke="white" strokeWidth="2" strokeLinecap="round"/>
              <circle cx="24" cy="20" r="5" fill="none" stroke="#8ab1ff" strokeWidth="2"/>
              <path d="M22 20l1.5 1.5L26 18.5" stroke="#8ab1ff" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
            <span className="font-bold text-lg text-slate-100 tracking-tight">SpecTrail</span>
          </div>
          <button
            onClick={onClose}
            className="text-xs text-slate-500 hover:text-slate-300 transition-colors"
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
              <h1 className="text-3xl sm:text-4xl font-bold text-slate-100 tracking-tight">
                Privacy Policy
              </h1>
              <p className="text-slate-400 text-lg leading-relaxed">
                Last updated: <strong>[YYYY-MM-DD — OWNER MUST UPDATE]</strong>
              </p>
            </div>

            {/* Table of Contents */}
            <nav className="card p-4 space-y-2" aria-label="Table of contents">
              <p className="section-label">Contents</p>
              <ul className="space-y-1.5">
                {sections.map((s) => (
                  <li key={s.id}>
                    <button
                      onClick={() => setExpanded((p) => ({ ...p, [s.id]: !p[s.id] }))}
                      className="text-sm text-slate-300 hover:text-slate-100 transition-colors
                        text-left w-full px-2 py-1 rounded-md hover:bg-slate-800/50"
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
                className="card p-6 space-y-4"
                aria-labelledby={`${s.id}-title`}
              >
                <div className="flex items-center justify-between gap-4">
                  <h2
                    id={`${s.id}-title`}
                    className="text-xl font-semibold text-slate-100 flex-1"
                  >
                    {s.title}
                  </h2>
                  <button
                    onClick={() => setExpanded((p) => ({ ...p, [s.id]: !p[s.id] }))}
                    className="flex-shrink-0 text-slate-500 hover:text-slate-300 transition-colors"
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
                  className={`transition-all duration-300 ease-out overflow-hidden ${expanded[s.id] ? 'max-h-96 opacity-100' : 'max-h-0 opacity-0'}`}
                >
                  <div className="pt-2">{s.content}</div>
                </div>
              </section>
            ))}

            {/* Footer notice */}
            <div className="bg-red-950/30 border border-red-900/40 rounded-xl p-4 mt-8">
              <p className="text-red-300 text-sm font-medium mb-2">
                ⚠️ Before public deployment, the project owner MUST:
              </p>
              <ul className="space-y-1.5 text-sm text-red-200 list-disc list-inside">
                <li>Replace all <code>[PLACEHOLDERS]</code> in the Contact section with real details</li>
                <li>Set <code>SPECTRAIL_UPLOAD_CODE</code> and <code>SPECTRAIL_ADMIN_SECRET</code> in production</li>
                <li>Configure <code>SPECTRAIL_JOB_TTL_SECONDS</code> and <code>SPECTRAIL_CLEANUP_INTERVAL_SECONDS</code> for your compliance needs</li>
                <li>Verify <code>NEBIUS_BASE_URL</code> and data processing agreement with your LLM provider</li>
                <li>Confirm legal jurisdiction and appoint DPO if required by applicable law</li>
                <li>Set <code>SPECTRAIL_DAILY_TOKENS_CAP</code> if you need a daily token budget limit</li>
                <li>Review this policy with legal counsel for your jurisdiction and use case</li>
              </ul>
            </div>
          </div>
        </div>
      </main>
    </div>
  )
}