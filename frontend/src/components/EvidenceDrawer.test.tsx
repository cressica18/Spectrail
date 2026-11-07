import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { EvidenceDrawer } from './EvidenceDrawer'
import type { Report, RequirementVerification, TraceNode } from '../types/api'

describe('EvidenceDrawer', () => {
  const sampleReport: Report = {
    job_id: 'test-job-uuid-1234',
    created_at: '2026-10-22T20:35:09Z',
    exec_mode: 'docker',
    summary: {
      total_requirements: 1,
      verified_count: 1,
      failed_count: 0,
      unverified_count: 0,
      total_tests: 1,
      tests_passed: 1,
      tests_failed: 0,
    },
    requirements: [
      {
        req_id: 'REQ-001',
        title: 'Order Creation Validation',
        status: 'Verified',
        conditions: [
          {
            condition_id: 'REQ-001.C1',
            status: 'PASSED',
            reason_code: null,
            evidence_ids: ['S:app.py::create_order', 'T:tests/test_orders.py::test_create_order'],
            candidate_evidence_ids: ['T:tests/test_orders.py::test_create_order'],
            explanation: 'Validated covering assertion matches passing test',
          },
        ],
        reason_code: null,
        explanation: 'Requirement verified with deterministic test assertion proof.',
        suspected_issue: null,
      },
    ],
    test_results: {
      executed: true,
      exec_mode: 'docker',
      total: 1,
      passed: 1,
      failed: 0,
      errors: 0,
      skipped: 0,
      items: [
        {
          nodeid: 'tests/test_orders.py::test_create_order',
          outcome: 'passed',
          phase: 'call',
          exc_type: null,
          is_assertion_failure: false,
          failing_file: null,
          failing_line: null,
          message_tail: null,
          duration: 0.12,
        },
      ],
      collection_errors: [],
      raw_error: null,
    },
    evidence_items: [
      {
        id: 'T:tests/test_orders.py::test_create_order',
        kind: 'test',
        path: 'tests/test_orders.py',
        qualname: 'test_create_order',
        start_line: 15,
        end_line: 30,
        content: 'def test_create_order():\n    res = client.post("/orders")\n    assert res.status_code == 201',
        assertions: [
          {
            line: 17,
            end_line: 17,
            source: 'assert res.status_code == 201',
            quote: 'assert res.status_code == 201',
          },
        ],
        docstring: 'Test order creation endpoint returns 201.',
        decorators: [],
        called_names: ['client.post'],
        string_literals: ['/orders'],
        http_endpoints: ['/orders'],
        http_status_codes: [201],
      },
      {
        id: 'S:app.py::create_order',
        kind: 'symbol',
        path: 'app.py',
        qualname: 'create_order',
        start_line: 45,
        end_line: 60,
        content: 'def create_order():\n    return {"id": 1}',
        assertions: [],
        docstring: null,
        decorators: [],
        called_names: [],
        string_literals: [],
        http_endpoints: [],
        http_status_codes: [],
      },
    ],
    candidate_sets: {
      'REQ-001.C1': ['T:tests/test_orders.py::test_create_order'],
    },
    validated_links: [
      {
        condition_id: 'REQ-001.C1',
        evidence_id: 'T:tests/test_orders.py::test_create_order',
        relation: 'asserts',
        assertion_quote: 'assert res.status_code == 201',
        line_range: [17, 17],
      },
      {
        condition_id: 'REQ-001.C1',
        evidence_id: 'S:app.py::create_order',
        relation: 'context',
        assertion_quote: null,
        line_range: null,
      },
    ],
    rejected_claims: [
      {
        condition_id: 'REQ-001.C1',
        evidence_id: 'S:app.py::unrelated_func',
        reason_code: 'KIND_MISMATCH',
        detail: 'Expected test kind but found symbol kind',
      },
    ],
    limitations: [],
    investigation_termination_reason: null,
    investigation_iterations: 0,
    investigation_requests_accepted: 0,
    investigation_requests_duplicate: 0,
    investigation_requests_invalid: 0,
    symbol_to_test_links: {},
    test_to_symbol_links: {},
  }

  const sampleReq: RequirementVerification = sampleReport.requirements[0]

  it('renders requirement title, ID, and status badge', () => {
    const onClose = vi.fn()
    render(<EvidenceDrawer req={sampleReq} report={sampleReport} onClose={onClose} />)

    expect(screen.getByText('REQ-001')).toBeInTheDocument()
    expect(screen.getByText('Order Creation Validation')).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('renders validated covering assertions and context links distinctly', () => {
    const onClose = vi.fn()
    render(<EvidenceDrawer req={sampleReq} report={sampleReport} onClose={onClose} />)

    expect(screen.getByText('Covering assertions')).toBeInTheDocument()
    expect(screen.getByText('asserts ✓')).toBeInTheDocument()
    expect(screen.getByText('Context evidence')).toBeInTheDocument()
    expect(screen.getByText('context')).toBeInTheDocument()
  })

  it('renders rejected model claims with reason code and detail', () => {
    const onClose = vi.fn()
    render(<EvidenceDrawer req={sampleReq} report={sampleReport} onClose={onClose} />)

    expect(screen.getByText('Rejected model-proposed links')).toBeInTheDocument()
    expect(screen.getByText(/KIND_MISMATCH/)).toBeInTheDocument()
    expect(screen.getByText(/Expected test kind but found symbol kind/)).toBeInTheDocument()
  })

  it('expands source code excerpt safely as preformatted text', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    render(<EvidenceDrawer req={sampleReq} report={sampleReport} onClose={onClose} />)

    const toggleBtn = screen.getByRole('button', { name: /test_create_order/i })
    await user.click(toggleBtn)

    expect(screen.getByText(/def test_create_order\(\):/)).toBeInTheDocument()
    expect(screen.getByText('assert res.status_code == 201')).toBeInTheDocument()
  })

  it('calls onClose when close button is clicked', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    render(<EvidenceDrawer req={sampleReq} report={sampleReport} onClose={onClose} />)

    const closeBtn = screen.getByRole('button', { name: /Close evidence panel/i })
    await user.click(closeBtn)
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})

// ---------------------------------------------------------------------------
// EvidenceDrawer — node selection mode (Phase 3: graph node display)
// ---------------------------------------------------------------------------

describe('EvidenceDrawer — graph node display mode', () => {
  const minimalReport: Report = {
    job_id: 'test-job-uuid-1234',
    created_at: '2026-10-22T20:35:09Z',
    exec_mode: 'docker',
    summary: {
      total_requirements: 0,
      verified_count: 0,
      failed_count: 0,
      unverified_count: 0,
      total_tests: 0,
      tests_passed: 0,
      tests_failed: 0,
    },
    requirements: [],
    test_results: {
      executed: false,
      exec_mode: 'static',
      total: 0,
      passed: 0,
      failed: 0,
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
    limitations: [],
    investigation_termination_reason: null,
    investigation_iterations: 0,
    investigation_requests_accepted: 0,
    investigation_requests_duplicate: 0,
    investigation_requests_invalid: 0,
    symbol_to_test_links: {},
    test_to_symbol_links: {},
  }

  const sampleNode: TraceNode = {
    id: 'cond::REQ-001.C1',
    type: 'condition',
    label: 'REQ-001.C1: Order must return 201',
    status: 'PASSED',
    metadata: {
      condition_text: 'HTTP status 201 on creation',
      parent_req_id: 'req::REQ-001',
    },
  }

  it('renders node id and label in the header', () => {
    const onClose = vi.fn()
    render(<EvidenceDrawer report={minimalReport} node={sampleNode} onClose={onClose} />)
    // ID appears in header and details; check at least one occurrence
    const idElements = screen.getAllByText('cond::REQ-001.C1')
    expect(idElements.length).toBeGreaterThanOrEqual(1)
    // Label appears in header h2 and in details row
    const labelElements = screen.getAllByText('REQ-001.C1: Order must return 201')
    expect(labelElements.length).toBeGreaterThanOrEqual(1)
  })

  it('renders node type badge in the details section', () => {
    const onClose = vi.fn()
    render(<EvidenceDrawer report={minimalReport} node={sampleNode} onClose={onClose} />)
    // Type is shown as "condition"
    expect(screen.getByText('condition')).toBeInTheDocument()
  })

  it('renders node status', () => {
    const onClose = vi.fn()
    render(<EvidenceDrawer report={minimalReport} node={sampleNode} onClose={onClose} />)
    // Status appears at least once (header badge + details row)
    const statusElements = screen.getAllByText('PASSED')
    expect(statusElements.length).toBeGreaterThan(0)
  })

  it('renders metadata key-value pairs', () => {
    const onClose = vi.fn()
    render(<EvidenceDrawer report={minimalReport} node={sampleNode} onClose={onClose} />)
    expect(screen.getByText('Condition Text:')).toBeInTheDocument()
    expect(screen.getByText('HTTP status 201 on creation')).toBeInTheDocument()
  })

  it('renders dialog with accessible label', () => {
    const onClose = vi.fn()
    render(<EvidenceDrawer report={minimalReport} node={sampleNode} onClose={onClose} />)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-label', expect.stringContaining('cond::REQ-001.C1'))
  })

  it('calls onClose when close button is clicked in node mode', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    render(<EvidenceDrawer report={minimalReport} node={sampleNode} onClose={onClose} />)
    const closeBtn = screen.getByRole('button', { name: /Close evidence panel/i })
    await user.click(closeBtn)
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('handles node with null status without crashing', () => {
    const onClose = vi.fn()
    const nullStatusNode: TraceNode = { ...sampleNode, status: null, metadata: {} }
    render(<EvidenceDrawer report={minimalReport} node={nullStatusNode} onClose={onClose} />)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText('—')).toBeInTheDocument()
  })

  it('handles node with empty metadata without crashing', () => {
    const onClose = vi.fn()
    const emptyMetaNode: TraceNode = { ...sampleNode, metadata: {} }
    render(<EvidenceDrawer report={minimalReport} node={emptyMetaNode} onClose={onClose} />)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('renders verdict node correctly', () => {
    const onClose = vi.fn()
    const verdictNode: TraceNode = {
      id: 'verdict::REQ-001',
      type: 'verdict',
      label: 'Verified',
      status: 'Verified',
      metadata: { requirement_id: 'REQ-001' },
    }
    render(<EvidenceDrawer report={minimalReport} node={verdictNode} onClose={onClose} />)
    // ID appears in header and details; check at least one occurrence
    const idElements = screen.getAllByText('verdict::REQ-001')
    expect(idElements.length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('verdict')).toBeInTheDocument()
  })
})
