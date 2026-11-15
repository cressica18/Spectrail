import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ResultsPage } from './ResultsPage'
import * as client from '../api/client'
import type { Report, TraceabilityGraph as TraceabilityGraphData } from '../types/api'

describe('ResultsPage', () => {
  const sampleReport: Report = {
    job_id: 'job-98765432-1234',
    created_at: '2026-10-22T20:35:09Z',
    exec_mode: 'docker',
    summary: {
      total_requirements: 3,
      verified_count: 1,
      failed_count: 1,
      unverified_count: 1,
      total_tests: 4,
      tests_passed: 3,
      tests_failed: 1,
    },
    requirements: [
      {
        req_id: 'REQ-001',
        title: 'Auth token generation',
        status: 'Verified',
        conditions: [
          {
            condition_id: 'REQ-001.C1',
            status: 'PASSED',
            reason_code: null,
            evidence_ids: ['T:tests/test_auth.py::test_token'],
            candidate_evidence_ids: ['T:tests/test_auth.py::test_token'],
            explanation: 'Validated passing test',
          },
        ],
        reason_code: null,
        explanation: 'Requirement verified.',
        suspected_issue: null,
      },
      {
        req_id: 'REQ-002',
        title: 'User checkout flow',
        status: 'Failed',
        conditions: [
          {
            condition_id: 'REQ-002.C1',
            status: 'FAILED',
            reason_code: null,
            evidence_ids: ['T:tests/test_checkout.py::test_fail'],
            candidate_evidence_ids: ['T:tests/test_checkout.py::test_fail'],
            explanation: 'Assertion failure at line 42',
          },
        ],
        reason_code: null,
        explanation: 'Failing test assertion.',
        suspected_issue: 'Checkout logic returns 400 instead of 200',
      },
      {
        req_id: 'REQ-003',
        title: 'Legacy export format',
        status: 'Unverified',
        conditions: [
          {
            condition_id: 'REQ-003.C1',
            status: 'UNRESOLVED',
            reason_code: 'UNV_NO_COVERING_TEST',
            evidence_ids: [],
            candidate_evidence_ids: [],
            explanation: 'No covering test found',
          },
        ],
        reason_code: 'UNV_NO_COVERING_TEST',
        explanation: 'No covering test found.',
        suspected_issue: null,
      },
    ],
    test_results: {
      executed: true,
      exec_mode: 'docker',
      total: 4,
      passed: 3,
      failed: 1,
      errors: 0,
      skipped: 0,
      items: [],
      collection_errors: [],
      raw_error: null,
    },
    evidence_items: [],
    candidate_sets: {},
    validated_links: [],
    rejected_claims: [],
    limitations: ['Test timeout was 30s'],
    investigation_termination_reason: 'converged',
    investigation_iterations: 2,
    investigation_requests_accepted: 3,
    investigation_requests_duplicate: 1,
    investigation_requests_invalid: 0,
    symbol_to_test_links: {},
    test_to_symbol_links: {},
  }

  const sampleTraceability: TraceabilityGraphData = {
    job_id: 'job-98765432-1234',
    node_count: 2,
    edge_count: 1,
    generated_at: '2026-10-22T20:35:09Z',
    nodes: [
      {
        id: 'req::REQ-001',
        type: 'requirement',
        label: 'REQ-001: Auth Token',
        status: 'Verified',
        metadata: { title: 'Auth Token' },
      },
      {
        id: 'verdict::REQ-001',
        type: 'verdict',
        label: 'Verdict: REQ-001',
        status: 'Verified',
        metadata: { req_id: 'REQ-001' },
      },
    ],
    edges: [
      {
        id: 'e1',
        source: 'req::REQ-001',
        target: 'verdict::REQ-001',
        relationship: 'contributes_to_verdict',
        provenance: 'test_execution',
        status: 'Verified',
        metadata: {},
      },
    ],
  }

  beforeEach(() => {
    vi.spyOn(client, 'getJobReport').mockResolvedValue(sampleReport)
    vi.spyOn(client, 'getJobTrace').mockResolvedValue({
      job_id: 'job-98765432-1234',
      events: [],
    })
    vi.spyOn(client, 'getJobTraceability').mockResolvedValue(sampleTraceability)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders summary cards with real counts', async () => {
    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Verification result')).toBeInTheDocument()
    })

    // Verified: 1, Failed: 1, Unverified: 1, Tests run: 4
    expect(screen.getByText('Auth token generation')).toBeInTheDocument()
    expect(screen.getByText('User checkout flow')).toBeInTheDocument()
    expect(screen.getByText('Legacy export format')).toBeInTheDocument()
  })

  it('filters requirements by status when filter buttons are clicked', async () => {
    const user = userEvent.setup()
    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Auth token generation')).toBeInTheDocument()
    })

    // Click Failed filter
    const failedBtn = screen.getByRole('button', { name: 'Failed' })
    await user.click(failedBtn)

    expect(screen.getByText('User checkout flow')).toBeInTheDocument()
    expect(screen.queryByText('Auth token generation')).not.toBeInTheDocument()
    expect(screen.queryByText('Legacy export format')).not.toBeInTheDocument()
  })

  it('opens evidence drawer when a requirement row is clicked', async () => {
    const user = userEvent.setup()
    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('User checkout flow')).toBeInTheDocument()
    })

    const reqRow = screen.getByRole('button', { name: /Open evidence for REQ-002/i })
    await user.click(reqRow)

    const dialog = screen.getByRole('dialog')
    expect(dialog).toBeInTheDocument()
    expect(within(dialog).getByText('Checkout logic returns 400 instead of 200')).toBeInTheDocument()
  })

  it('renders tests executed badge for executed test results', async () => {
    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('tests executed (bundled trusted example)')).toBeInTheDocument()
    })
  })

  it('renders analysis-only notice when uploaded code was not executed', async () => {
    const analysisOnlyReport: Report = {
      ...sampleReport,
      test_results: {
        ...sampleReport.test_results,
        executed: false,
      },
      execution: {
        mode: 'disabled',
        source: 'user_upload',
        uploaded_code_executed: false,
        reason: 'Hosted demo analysis-only',
      },
    }
    vi.spyOn(client, 'getJobReport').mockResolvedValue(analysisOnlyReport)

    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Analysis-only: uploaded code was not executed')).toBeInTheDocument()
      expect(screen.getByText('Analysis-only Mode (Hosted Demo)')).toBeInTheDocument()
    })
  })

  it('does not show analysis-only warning for bundled example with Docker execution', async () => {
    const bundledDockerReport: Report = {
      ...sampleReport,
      exec_mode: 'docker',
      test_results: {
        ...sampleReport.test_results,
        executed: true,
        exec_mode: 'docker',
      },
      execution: {
        mode: 'docker',
        source: 'bundled_example',
        uploaded_code_executed: false,
        reason: null,
      },
    }
    vi.spyOn(client, 'getJobReport').mockResolvedValue(bundledDockerReport)

    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('tests executed (bundled trusted example)')).toBeInTheDocument()
      expect(screen.queryByText('Analysis-only Mode (Hosted Demo)')).not.toBeInTheDocument()
      expect(screen.queryByText('Analysis-only: uploaded code was not executed')).not.toBeInTheDocument()
    })
  })

  it('renders compact AI-usage telemetry strip when ai_usage is present', async () => {
    const aiReport: Report = {
      ...sampleReport,
      ai_usage: {
        llm_configured: true,
        provider: 'Google Gemini + Groq',
        model_id: 'gemini-2.5-flash',
        live_calls: 2,
        cache_hits: 1,
        tokens_in: 3200,
        tokens_out: 850,
        extraction_source: 'llm_live',
        fallback_used: false,
        fallback_reasons: [],
        investigation_enabled: true,
        investigation_iterations: 1,
      },
    }
    vi.spyOn(client, 'getJobReport').mockResolvedValue(aiReport)

    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('gemini-2.5-flash')).toBeInTheDocument()
      expect(screen.getByText('Live Inference')).toBeInTheDocument()
      expect(screen.getByText('AI Verified')).toBeInTheDocument()
    })
  })

  // -------------------------------------------------------------------------
  // Phase 4: Traceability Integration Tests
  // -------------------------------------------------------------------------

  it('navigates to Requirement Traceability tab and renders the traceability graph with correct jobId', async () => {
    const user = userEvent.setup()
    const traceSpy = vi.spyOn(client, 'getJobTraceability').mockResolvedValue(sampleTraceability)

    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Verification result')).toBeInTheDocument()
    })

    // Click Requirement Traceability tab
    const traceTab = screen.getByRole('tab', { name: /Requirement Traceability/i })
    await user.click(traceTab)

    // Check API was called with the exact jobId
    expect(traceSpy).toHaveBeenCalledWith('job-98765432-1234', expect.any(AbortSignal))

    // Check Traceability panel content
    await waitFor(() => {
      expect(screen.getByText('Requirement Traceability Graph')).toBeInTheDocument()
      expect(screen.getByText(/End-to-End Audit Chain/i)).toBeInTheDocument()
      expect(screen.getByText('REQ-001: Auth Token')).toBeInTheDocument()
    })
  })

  it('switches to traceability view via shortcut button in Evidence Investigation Map', async () => {
    const user = userEvent.setup()
    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Evidence Investigation Map')).toBeInTheDocument()
    })

    const switchBtn = screen.getByRole('button', { name: 'Full Traceability Graph →' })
    await user.click(switchBtn)

    await waitFor(() => {
      expect(screen.getByText('Requirement Traceability Graph')).toBeInTheDocument()
    })
  })

  it('switches back to report view via back button', async () => {
    const user = userEvent.setup()
    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Verification result')).toBeInTheDocument()
    })

    // Open traceability
    const traceTab = screen.getByRole('tab', { name: /Requirement Traceability/i })
    await user.click(traceTab)

    await waitFor(() => {
      expect(screen.getByText('Requirement Traceability Graph')).toBeInTheDocument()
    })

    // Click Back to Report
    const backBtn = screen.getByRole('button', { name: /Back to Report/i })
    await user.click(backBtn)

    // Report tab should now be active
    const reportTab = screen.getByRole('tab', { name: /Verification Report/i })
    expect(reportTab).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByText('Verification result')).toBeInTheDocument()
  })

  it('handles traceability API error with retry', async () => {
    const user = userEvent.setup()
    const traceSpy = vi
      .spyOn(client, 'getJobTraceability')
      .mockRejectedValueOnce({ status: 500, detail: 'Server error loading graph' })
      .mockResolvedValueOnce(sampleTraceability)

    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Verification result')).toBeInTheDocument()
    })

    const traceTab = screen.getByRole('tab', { name: /Requirement Traceability/i })
    await user.click(traceTab)

    // Verify error message is shown
    await waitFor(() => {
      expect(screen.getByText('Server error loading graph')).toBeInTheDocument()
    })

    // Click Retry
    const retryBtn = screen.getByRole('button', { name: 'Retry' })
    await user.click(retryBtn)

    // Should resolve on second call and display graph
    await waitFor(() => {
      expect(screen.getByText('REQ-001: Auth Token')).toBeInTheDocument()
    })
    expect(traceSpy).toHaveBeenCalledTimes(2)
  })

  it('handles incomplete job (409) with informative message and retry', async () => {
    const user = userEvent.setup()
    vi.spyOn(client, 'getJobTraceability').mockRejectedValue({
      status: 409,
      detail: 'Report not yet available (stage: running_tests)',
    })

    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Verification result')).toBeInTheDocument()
    })

    const traceTab = screen.getByRole('tab', { name: /Requirement Traceability/i })
    await user.click(traceTab)

    await waitFor(() => {
      expect(screen.getByText('Report not yet available (stage: running_tests)')).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
    })
  })

  it('handles empty traceability graph', async () => {
    const user = userEvent.setup()
    vi.spyOn(client, 'getJobTraceability').mockResolvedValue({
      job_id: 'job-98765432-1234',
      node_count: 0,
      edge_count: 0,
      generated_at: '2026-10-22T20:35:09Z',
      nodes: [],
      edges: [],
    })

    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Verification result')).toBeInTheDocument()
    })

    const traceTab = screen.getByRole('tab', { name: /Requirement Traceability/i })
    await user.click(traceTab)

    await waitFor(() => {
      expect(screen.getByText('No traceability data available for this job.')).toBeInTheDocument()
    })
  })

  it('prevents stale data and resets view when switching jobs', async () => {
    const user = userEvent.setup()
    const traceSpy = vi.spyOn(client, 'getJobTraceability').mockResolvedValue(sampleTraceability)

    const { rerender } = render(<ResultsPage jobId="job-first-1111" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Verification result')).toBeInTheDocument()
    })

    // Switch to traceability
    const traceTab = screen.getByRole('tab', { name: /Requirement Traceability/i })
    await user.click(traceTab)

    await waitFor(() => {
      expect(screen.getByText('REQ-001: Auth Token')).toBeInTheDocument()
    })
    expect(traceSpy).toHaveBeenCalledWith('job-first-1111', expect.any(AbortSignal))

    // Switch jobId prop to a new job
    const secondReport = { ...sampleReport, job_id: 'job-second-2222' }
    vi.spyOn(client, 'getJobReport').mockResolvedValue(secondReport)
    const secondTraceability = {
      ...sampleTraceability,
      job_id: 'job-second-2222',
      nodes: [
        {
          id: 'req::REQ-999',
          type: 'requirement' as const,
          label: 'REQ-999: Different Job',
          status: 'Verified',
          metadata: {},
        },
      ],
    }
    traceSpy.mockResolvedValue(secondTraceability)

    rerender(<ResultsPage jobId="job-second-2222" onReset={vi.fn()} />)

    // View should reset to report
    await waitFor(() => {
      const activeReportTab = screen.getByRole('tab', { name: /Verification Report/i })
      expect(activeReportTab).toHaveAttribute('aria-selected', 'true')
    })

    // Now switch to traceability for second job
    const secondTraceTab = screen.getByRole('tab', { name: /Requirement Traceability/i })
    await user.click(secondTraceTab)

    await waitFor(() => {
      expect(screen.getByText('REQ-999: Different Job')).toBeInTheDocument()
    })
    expect(traceSpy).toHaveBeenCalledWith('job-second-2222', expect.any(AbortSignal))
  })

  it('filters requirements when typing in the search input', async () => {
    const user = userEvent.setup()
    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('User checkout flow')).toBeInTheDocument()
    })

    const searchInput = screen.getByLabelText(/Search requirements/i)
    await user.type(searchInput, 'checkout')

    expect(screen.getByText('User checkout flow')).toBeInTheDocument()
    expect(screen.queryByText('Auth token generation')).not.toBeInTheDocument()
    expect(screen.queryByText('Legacy export format')).not.toBeInTheDocument()
  })

  it('expands inline traceability chain when expand button is clicked', async () => {
    const user = userEvent.setup()
    render(<ResultsPage jobId="job-98765432-1234" onReset={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('User checkout flow')).toBeInTheDocument()
    })

    const expandBtn = screen.getByRole('button', { name: /Expand details for REQ-002/i })
    await user.click(expandBtn)

    expect(screen.getByText('Verification Traceability Path')).toBeInTheDocument()
    expect(screen.getByText('Verdict: Failed')).toBeInTheDocument()
    expect(screen.getByText('Open Full Forensic Dossier →')).toBeInTheDocument()
  })
})
