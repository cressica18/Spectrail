import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ResultsPage } from './ResultsPage'
import * as client from '../api/client'
import type { Report } from '../types/api'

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

  beforeEach(() => {
    vi.spyOn(client, 'getJobReport').mockResolvedValue(sampleReport)
    vi.spyOn(client, 'getJobTrace').mockResolvedValue({
      job_id: 'job-98765432-1234',
      events: [],
    })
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

    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText('Checkout logic returns 400 instead of 200')).toBeInTheDocument()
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

  it('renders compact AI-usage telemetry strip when ai_usage is present', async () => {
    const aiReport: Report = {
      ...sampleReport,
      ai_usage: {
        llm_configured: true,
        provider: 'Nebius Token Factory',
        model_id: 'nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B',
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
      expect(screen.getByText('nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B')).toBeInTheDocument()
      expect(screen.getByText('Live Inference')).toBeInTheDocument()
      expect(screen.getByText('AI Verified')).toBeInTheDocument()
    })
  })
})
