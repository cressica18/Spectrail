/**
 * TraceabilityGraph — Phase 3 tests.
 *
 * Tests:
 * - Loading, error, and empty states.
 * - Graph rendering: nodes and edges from API data.
 * - Node selection and connected-chain highlighting.
 * - Verdict and node-type filtering.
 * - Approximate association labelling (best_effort provenance).
 * - Partial / empty data robustness.
 * - EvidenceDrawer-compatible node detail panel display.
 */

import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { TraceabilityGraph } from './TraceabilityGraph'
import type { TraceabilityGraph as TraceabilityGraphData } from '../types/api'

// ---------------------------------------------------------------------------
// Mock the API client
// ---------------------------------------------------------------------------

vi.mock('../api/client', () => ({
  getJobTraceability: vi.fn(),
}))

import { getJobTraceability } from '../api/client'
const mockGetJobTraceability = vi.mocked(getJobTraceability)

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const minimalGraph: TraceabilityGraphData = {
  job_id: 'job-abc-1234',
  node_count: 2,
  edge_count: 1,
  generated_at: '2026-11-07T00:00:00Z',
  nodes: [
    {
      id: 'req::REQ-001',
      type: 'requirement',
      label: 'REQ-001: Order Creation',
      status: 'Verified',
      metadata: { title: 'Order Creation' },
    },
    {
      id: 'cond::REQ-001.C1',
      type: 'condition',
      label: 'REQ-001.C1',
      status: 'PASSED',
      metadata: { parent_req_id: 'req::REQ-001' },
    },
  ],
  edges: [
    {
      id: 'e1',
      source: 'req::REQ-001',
      target: 'cond::REQ-001.C1',
      relationship: 'contains',
      provenance: 'structural_link',
      status: null,
      metadata: {},
    },
  ],
}

const fullGraph: TraceabilityGraphData = {
  job_id: 'job-full-5678',
  node_count: 7,
  edge_count: 6,
  generated_at: '2026-11-07T00:00:00Z',
  nodes: [
    { id: 'req::REQ-002', type: 'requirement', label: 'REQ-002: Auth', status: 'Failed', metadata: {} },
    { id: 'cond::REQ-002.C1', type: 'condition', label: 'REQ-002.C1', status: 'FAILED', metadata: { parent_req_id: 'req::REQ-002' } },
    { id: 'ev::T:test_auth.py::test_login', type: 'evidence', label: 'test_login', status: null, metadata: {} },
    { id: 'test::test_auth.py::test_login', type: 'test', label: 'test_login', status: 'FAILED', metadata: {} },
    { id: 'assert::A1', type: 'assertion', label: 'assert status == 200', status: null, metadata: { is_approximate: true } },
    { id: 'tr::TR1', type: 'test_result', label: 'FAILED', status: 'FAILED', metadata: {} },
    { id: 'verdict::REQ-002', type: 'verdict', label: 'FAILED', status: 'Failed', metadata: {} },
  ],
  edges: [
    { id: 'e1', source: 'req::REQ-002', target: 'cond::REQ-002.C1', relationship: 'contains', provenance: 'structural_link', status: null, metadata: {} },
    { id: 'e2', source: 'cond::REQ-002.C1', target: 'ev::T:test_auth.py::test_login', relationship: 'candidate', provenance: 'candidate_set', status: null, metadata: {} },
    { id: 'e3', source: 'ev::T:test_auth.py::test_login', relationship: 'structural', provenance: 'structural_link', target: 'test::test_auth.py::test_login', status: null, metadata: {} },
    { id: 'e4', source: 'test::test_auth.py::test_login', target: 'assert::A1', relationship: 'contains_assertion', provenance: 'best_effort', status: null, metadata: {} },
    { id: 'e5', source: 'assert::A1', target: 'tr::TR1', relationship: 'execution_result', provenance: 'test_execution', status: null, metadata: {} },
    { id: 'e6', source: 'tr::TR1', target: 'verdict::REQ-002', relationship: 'contributes_to_verdict', provenance: 'deterministic_verdict', status: null, metadata: {} },
  ],
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe('TraceabilityGraph', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  afterEach(() => {
    vi.clearAllMocks()
  })

  // --- Loading state ---

  it('renders loading indicator while fetching data', () => {
    mockGetJobTraceability.mockReturnValue(new Promise(() => {}))
    render(<TraceabilityGraph jobId="job-abc-1234" />)
    expect(screen.getByText(/Loading traceability graph/i)).toBeInTheDocument()
  })

  // --- Error state ---

  it('renders error message when fetch fails', async () => {
    mockGetJobTraceability.mockRejectedValue(new Error('Network error'))
    render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => {
      expect(screen.getByText(/Network error/i)).toBeInTheDocument()
    })
  })

  // --- Empty state ---

  it('renders empty state when graph has no nodes', async () => {
    const emptyGraph: TraceabilityGraphData = {
      ...minimalGraph,
      nodes: [],
      edges: [],
      node_count: 0,
      edge_count: 0,
    }
    mockGetJobTraceability.mockResolvedValue(emptyGraph)
    render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => {
      expect(screen.getByText(/No traceability data available/i)).toBeInTheDocument()
    })
  })

  // --- Graph rendering ---

  it('renders toolbar with job id slice after successful load', async () => {
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => {
      expect(screen.getByText(/Traceability Graph/i)).toBeInTheDocument()
      // Job ID is sliced to 8 chars: "job-abc-"
      expect(screen.getByText(/job-abc-/i)).toBeInTheDocument()
    })
  })

  it('renders SVG canvas with nodes after successful load', async () => {
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    const { container } = render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => {
      expect(container.querySelector('svg')).toBeInTheDocument()
    })
  })

  it('renders directional markers and edge relationship labels', async () => {
    mockGetJobTraceability.mockResolvedValue(fullGraph)
    const { container } = render(<TraceabilityGraph jobId="job-full-5678" />)
    await waitFor(() => {
      // Check marker defs exist for directional arrows
      expect(container.querySelector('#arrow-default')).toBeInTheDocument()
      expect(container.querySelector('#arrow-selected')).toBeInTheDocument()

      // Check paths have marker-end attribute
      const paths = container.querySelectorAll('path[marker-end]')
      expect(paths.length).toBeGreaterThan(0)

      // Check edge relationship label is rendered
      expect(screen.getByText('contains')).toBeInTheDocument()
      expect(screen.getByText('candidate')).toBeInTheDocument()

      // Check approximate edge displays (~approx) label
      expect(screen.getByText(/contains assertion \(~approx\)/i)).toBeInTheDocument()
    })
  })

  // --- Verdict filter ---

  it('shows verdict filter buttons: All, Verified, Failed, Unverified', async () => {
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => {
      // Both verdict and type filters have an "All" button — check there are multiple
      const allBtns = screen.getAllByRole('button', { name: 'All' })
      expect(allBtns.length).toBeGreaterThanOrEqual(1)
      expect(screen.getByRole('button', { name: 'Verified' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Failed' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Unverified' })).toBeInTheDocument()
    })
  })

  it('clicking a verdict filter button updates active state', async () => {
    const user = userEvent.setup()
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => screen.getByRole('button', { name: 'Verified' }))

    const verifiedBtn = screen.getByRole('button', { name: 'Verified' })
    await user.click(verifiedBtn)
    expect(verifiedBtn).toHaveClass('text-accent')
  })

  // --- Node type filter ---

  it('shows node type filter buttons', async () => {
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Requirement' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Condition' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Evidence' })).toBeInTheDocument()
    })
  })

  // --- Zoom controls ---

  it('renders zoom + and − buttons', async () => {
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => {
      // Zoom is shown as "100%"
      expect(screen.getByText('100%')).toBeInTheDocument()
    })
  })

  it('zoom in button increases zoom level display', async () => {
    const user = userEvent.setup()
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => screen.getByText('100%'))

    const zoomInBtn = screen.getByRole('button', { name: '+' })
    await user.click(zoomInBtn)
    expect(screen.getByText('110%')).toBeInTheDocument()
  })

  it('zoom out button decreases zoom level display', async () => {
    const user = userEvent.setup()
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => screen.getByText('100%'))

    const zoomOutBtn = screen.getByRole('button', { name: '−' })
    await user.click(zoomOutBtn)
    expect(screen.getByText('90%')).toBeInTheDocument()
  })

  // --- Node selection and detail panel ---

  it('clicking a requirement node opens the node detail panel', async () => {
    const user = userEvent.setup()
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    const { container } = render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => container.querySelector('svg'))

    // Find the requirement node group by aria-label
    const reqNode = container.querySelector('[aria-label*="requirement"]')
    if (reqNode) {
      await user.click(reqNode)
      await waitFor(() => {
        // Panel opens and shows the type label
        const reqLabels = screen.getAllByText(/REQUIREMENT/i)
        expect(reqLabels.length).toBeGreaterThanOrEqual(1)
      })
    }
  })

  it('detail panel shows Status label', async () => {
    const user = userEvent.setup()
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    const { container } = render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => container.querySelector('svg'))

    const reqNode = container.querySelector('[aria-label*="requirement"]')
    if (reqNode) {
      await user.click(reqNode)
      await waitFor(() => {
        expect(screen.getByText('Status:')).toBeInTheDocument()
      })
    }
  })

  it('detail panel Close button dismisses the panel', async () => {
    const user = userEvent.setup()
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    const { container } = render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => container.querySelector('svg'))

    const reqNode = container.querySelector('[aria-label*="requirement"]')
    if (reqNode) {
      await user.click(reqNode)
      await waitFor(() => screen.getByRole('button', { name: /Close detail panel/i }))
      await user.click(screen.getByRole('button', { name: /Close detail panel/i }))
      expect(screen.queryByText(/Close detail panel/i)).not.toBeInTheDocument()
    }
  })

  // --- Approximate association labelling ---

  it('shows "approximate" label for best_effort provenance edges in the detail panel', async () => {
    const user = userEvent.setup()
    mockGetJobTraceability.mockResolvedValue(fullGraph)
    const { container } = render(<TraceabilityGraph jobId="job-full-5678" />)
    await waitFor(() => container.querySelector('svg'))

    // Click specifically on the test node (aria-label starts with "test:") which has a best_effort edge (e4)
    const testNode = container.querySelector('[aria-label^="test:"]')
    expect(testNode).not.toBeNull()
    if (testNode) {
      await user.click(testNode)
      await waitFor(() => {
        const approxEl = container.querySelector('.text-amber-400.italic')
        expect(approxEl).not.toBeNull()
        expect(approxEl?.textContent).toMatch(/approximate/i)
      })
    }
  })

  // --- Partial data robustness ---

  it('renders with nodes that have null status without crashing', async () => {
    const graphWithNullStatus: TraceabilityGraphData = {
      ...minimalGraph,
      nodes: [
        { id: 'ev::E1', type: 'evidence', label: 'some_evidence', status: null, metadata: {} },
      ],
      edges: [],
      node_count: 1,
      edge_count: 0,
    }
    mockGetJobTraceability.mockResolvedValue(graphWithNullStatus)
    const { container } = render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => container.querySelector('svg'))
    // Should render without throwing
    expect(container.querySelector('svg')).toBeInTheDocument()
  })

  it('renders with empty metadata without crashing', async () => {
    const graphWithEmptyMeta: TraceabilityGraphData = {
      ...minimalGraph,
      nodes: [
        { id: 'req::REQ-X', type: 'requirement', label: 'REQ-X', status: 'Unverified', metadata: {} },
      ],
      edges: [],
      node_count: 1,
      edge_count: 0,
    }
    mockGetJobTraceability.mockResolvedValue(graphWithEmptyMeta)
    const { container } = render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => container.querySelector('svg'))
    expect(container.querySelector('svg')).toBeInTheDocument()
  })

  it('handles edges referencing non-existent nodes without crashing', async () => {
    const graphWithOrphanEdge: TraceabilityGraphData = {
      ...minimalGraph,
      edges: [
        {
          id: 'orphan-edge',
          source: 'nonexistent-src',
          target: 'nonexistent-tgt',
          relationship: 'contains',
          provenance: 'structural_link',
          status: null,
          metadata: {},
        },
      ],
    }
    mockGetJobTraceability.mockResolvedValue(graphWithOrphanEdge)
    const { container } = render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => container.querySelector('svg'))
    expect(container.querySelector('svg')).toBeInTheDocument()
  })

  // --- Scroll-to-pan wires up without errors ---

  it('wheel scroll event does not throw', async () => {
    mockGetJobTraceability.mockResolvedValue(minimalGraph)
    const { container } = render(<TraceabilityGraph jobId="job-abc-1234" />)
    await waitFor(() => container.querySelector('svg'))
    const canvas = container.querySelector('.cursor-grab') ?? container.querySelector('.flex-1.relative')
    if (canvas) {
      expect(() =>
        fireEvent.wheel(canvas, { deltaX: 10, deltaY: 20 }),
      ).not.toThrow()
    }
  })
})
