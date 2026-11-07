/**
 * TraceabilityGraph — Interactive Requirement Traceability Graph.
 *
 * Visualizes the complete chain of relationships behind a verification result:
 * Requirement → Conditions → Source Evidence → Tests → Assertions → Execution Results → Verdict
 *
 * Features:
 * - Hierarchical column-based SVG layout with directional edges
 * - Node selection with connected-chain highlighting
 * - Expand/collapse by requirement
 * - Filtering by verdict status and node type
 * - Zoom and pan controls
 * - Loading, error, and empty states
 * - Accessible node labels and relationship statuses
 *
 * Never calculates or overrides verdicts — purely visualizes backend-computed data.
 */

import { useEffect, useMemo, useRef, useState } from 'react'
import type {
  ApiError,
  TraceabilityGraph,
  TraceNode,
  TraceNodeType,
  RelationshipType,
  ProvenanceType,
} from '../types/api'
import { getJobTraceability } from '../api/client'

// ---------------------------------------------------------------------------
// Layout constants
// ---------------------------------------------------------------------------

const COLUMN_SPACING = 220
const NODE_SPACING = 78
const NODE_WIDTH = 176
const NODE_HEIGHT = 52
const VIEWPORT_WIDTH = COLUMN_SPACING * 7 + 300
const VIEWPORT_HEIGHT = 900

const COLUMN_X: Record<TraceNodeType, number> = {
  requirement:   40,
  condition:     COLUMN_SPACING + 40,
  evidence:      COLUMN_SPACING * 2 + 40,
  test:          COLUMN_SPACING * 3 + 40,
  assertion:     COLUMN_SPACING * 4 + 40,
  test_result:   COLUMN_SPACING * 5 + 40,
  verdict:       COLUMN_SPACING * 6 + 40,
}

// ---------------------------------------------------------------------------
// Node type configuration
// ---------------------------------------------------------------------------

interface NodeTypeConfig {
  fill: string
  stroke: string
  shape: 'rect' | 'ellipse' | 'hexagon' | 'diamond'
}

const NODE_TYPE_CONFIG: Record<TraceNodeType, NodeTypeConfig> = {
  requirement:   { fill: 'var(--surface-panel)', stroke: 'var(--line-subtle)', shape: 'rect' },
  condition:     { fill: 'var(--surface-panel)', stroke: 'var(--line-subtle)', shape: 'rect' },
  evidence:      { fill: 'var(--surface-panel)', stroke: 'var(--line-subtle)', shape: 'ellipse' },
  test:          { fill: 'var(--surface-panel)', stroke: 'var(--line-subtle)', shape: 'rect' },
  assertion:     { fill: 'var(--surface-panel)', stroke: 'var(--line-subtle)', shape: 'hexagon' },
  test_result:   { fill: 'var(--surface-panel)', stroke: 'var(--line-subtle)', shape: 'rect' },
  verdict:       { fill: 'var(--surface-panel)', stroke: 'var(--line-subtle)', shape: 'diamond' },
}

const TYPE_LABEL: Record<TraceNodeType, string> = {
  requirement:   'Requirement',
  condition:     'Condition',
  evidence:      'Evidence',
  test:          'Test',
  assertion:     'Assertion',
  test_result:   'Test Result',
  verdict:       'Verdict',
}

// ---------------------------------------------------------------------------
// Status color configuration
// ---------------------------------------------------------------------------

interface StatusColorConfig {
  svgFill: string
  svgStroke: string
  svgText: string
  badgeFill: string
  badgeText: string
  badgeBorder: string
}

const STATUS_COLOR_CONFIG: Record<string, StatusColorConfig> = {
  Verified: {
    svgFill: '#3E7A6A',
    svgStroke: '#78C8B0',
    svgText: '#A8D8C8',
    badgeFill: 'bg-verified-bg',
    badgeText: 'text-verified-soft',
    badgeBorder: 'border-verified-border',
  },
  PASSED: {
    svgFill: '#3E7A6A',
    svgStroke: '#78C8B0',
    svgText: '#A8D8C8',
    badgeFill: 'bg-verified-bg',
    badgeText: 'text-verified-soft',
    badgeBorder: 'border-verified-border',
  },
  Failed: {
    svgFill: '#7A5260',
    svgStroke: '#D991A5',
    svgText: '#E9C2D0',
    badgeFill: 'bg-failed-bg',
    badgeText: 'text-failed-soft',
    badgeBorder: 'border-failed-border',
  },
  FAILED: {
    svgFill: '#7A5260',
    svgStroke: '#D991A5',
    svgText: '#E9C2D0',
    badgeFill: 'bg-failed-bg',
    badgeText: 'text-failed-soft',
    badgeBorder: 'border-failed-border',
  },
  Unverified: {
    svgFill: '#5A4E90',
    svgStroke: '#B4A5E8',
    svgText: '#D0C6F0',
    badgeFill: 'bg-unverified-bg',
    badgeText: 'text-unverified-soft',
    badgeBorder: 'border-unverified-border',
  },
  CONFLICT: {
    svgFill: '#5A4E90',
    svgStroke: '#B4A5E8',
    svgText: '#D0C6F0',
    badgeFill: 'bg-unverified-bg',
    badgeText: 'text-unverified-soft',
    badgeBorder: 'border-unverified-border',
  },
  UNRESOLVED: {
    svgFill: '#5A4E90',
    svgStroke: '#B4A5E8',
    svgText: '#D0C6F0',
    badgeFill: 'bg-unverified-bg',
    badgeText: 'text-unverified-soft',
    badgeBorder: 'border-unverified-border',
  },
}

const DEFAULT_STATUS_COLOR: StatusColorConfig = {
  svgFill: '#172033',
  svgStroke: '#475569',
  svgText: '#94a3b8',
  badgeFill: 'bg-surface-panel',
  badgeText: 'text-text-muted',
  badgeBorder: 'border-line',
}

function getStatusConfig(status: string | null): StatusColorConfig {
  if (!status) return DEFAULT_STATUS_COLOR
  return STATUS_COLOR_CONFIG[status] ?? DEFAULT_STATUS_COLOR
}

const EDGE_CONFIG: Record<RelationshipType, { stroke: string; width: number; dash?: string }> = {
  contains:             { stroke: 'var(--line-subtle)', width: 1.5 },
  asserts:              { stroke: 'var(--accent)', width: 2 },
  context:              { stroke: 'var(--line-subtle)', width: 1.5, dash: '4,4' },
  candidate:            { stroke: 'var(--line-subtle)', width: 1.5, dash: '2,4' },
  structural:           { stroke: 'var(--line-subtle)', width: 1.5, dash: '6,4' },
  contains_assertion:   { stroke: 'var(--line-bright)', width: 1.5 },
  execution_result:     { stroke: 'var(--line-subtle)', width: 1.5 },
  contributes_to_verdict: { stroke: 'var(--accent)', width: 2 },
  rejected:             { stroke: 'var(--failed)', width: 1.5, dash: '3,3' },
}

// PROVENANCE_COLORS: tint applied to selected edges — kept deliberately muted.
const PROVENANCE_COLORS: Record<ProvenanceType, string> = {
  validated_link:      'var(--line-subtle)',
  candidate_set:       'var(--line-subtle)',
  rejected_claim:      'var(--line-subtle)',
  structural_link:     'var(--line-subtle)',
  test_execution:      'var(--line-subtle)',
  assertion_extraction:'var(--line-subtle)',
  deterministic_verdict:'var(--line-subtle)',
  best_effort:         'var(--line-subtle)',
}

function shortLabel(text: string, maxLen: number): string {
  if (text.length <= maxLen) return text
  return text.slice(0, maxLen - 1) + '…'
}

// ---------------------------------------------------------------------------
// Layout: compute positions for nodes in columns
// ---------------------------------------------------------------------------

interface LayoutNode extends TraceNode {
  x: number
  y: number
}

function layoutNodes(nodes: TraceNode[]): Map<string, LayoutNode> {
  const byType = new Map<TraceNodeType, TraceNode[]>()
  for (const node of nodes) {
    const arr = byType.get(node.type) ?? []
    arr.push(node)
    byType.set(node.type, arr)
  }

  const positioned = new Map<string, LayoutNode>()

  for (const [type, colNodes] of byType) {
    const x = COLUMN_X[type]
    const sorted = [...colNodes].sort((a, b) => a.id.localeCompare(b.id))

    sorted.forEach((node, i) => {
      const y = i * NODE_SPACING + 60
      positioned.set(node.id, { ...node, x, y })
    })
  }

  return positioned
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

interface Props {
  jobId: string
}

export function TraceabilityGraph({ jobId }: Props) {
  const [graph, setGraph] = useState<TraceabilityGraph | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)
  const [expandedReqIds, setExpandedReqIds] = useState<Set<string>>(new Set())
  const [filterVerdict, setFilterVerdict] = useState<string>('all')
  const [filterType, setFilterType] = useState<TraceNodeType | 'all'>('all')
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [retryKey, setRetryKey] = useState(0)

  const svgRef = useRef<SVGSVGElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    let mounted = true

    setLoading(true)
    setError(null)
    setGraph(null)
    setSelectedNodeId(null)

    getJobTraceability(jobId, controller.signal)
      .then((data) => {
        if (mounted) {
          setGraph(data)
          setLoading(false)
        }
      })
      .catch((err) => {
        if (!mounted || controller.signal.aborted) return
        const apiErr = err as ApiError
        const message =
          apiErr?.detail ||
          (err instanceof Error ? err.message : 'Failed to load traceability graph')
        setError(message)
        setLoading(false)
      })

    return () => {
      mounted = false
      controller.abort()
    }
  }, [jobId, retryKey])

  const handleRetry = () => {
    setRetryKey((k) => k + 1)
  }

  const { nodes: filteredNodes, edges: filteredEdges } = useMemo(() => {
    if (!graph) return { nodes: [], edges: [] }

    const filteredNodes = graph.nodes.filter((node) => {
      if (filterVerdict !== 'all') {
        if (node.type === 'requirement' || node.type === 'verdict') {
          if (node.status !== filterVerdict) return false
        } else {
          const parentReqId = node.metadata.parent_req_id as string | undefined
          if (parentReqId) {
            const parent = graph.nodes.find((n) => n.id === parentReqId)
            if (parent && parent.status !== filterVerdict) return false
          }
        }
      }

      if (filterType !== 'all' && node.type !== filterType) return false

      return true
    })

    const keptIds = new Set(filteredNodes.map((n) => n.id))

    const filteredEdges = graph.edges.filter(
      (e) => keptIds.has(e.source) && keptIds.has(e.target)
    )

    return { nodes: filteredNodes, edges: filteredEdges }
  }, [graph, filterVerdict, filterType])

  const layout = useMemo(() => layoutNodes(filteredNodes), [filteredNodes])

  const highlightedIds = useMemo(() => {
    if (!selectedNodeId) return new Set<string>()
    const ids = new Set<string>([selectedNodeId])
    for (const edge of filteredEdges) {
      if (edge.source === selectedNodeId) ids.add(edge.target)
      if (edge.target === selectedNodeId) ids.add(edge.source)
    }
    return ids
  }, [selectedNodeId, filteredEdges])

  // Dynamic content bounds so all nodes/edges remain visible
  const contentWidth = useMemo(() => {
    let maxX = VIEWPORT_WIDTH
    for (const pos of layout.values()) {
      if (pos.x + NODE_WIDTH + 80 > maxX) maxX = pos.x + NODE_WIDTH + 80
    }
    return maxX
  }, [layout])

  const contentHeight = useMemo(() => {
    let maxY = VIEWPORT_HEIGHT
    for (const pos of layout.values()) {
      if (pos.y + NODE_HEIGHT + 100 > maxY) maxY = pos.y + NODE_HEIGHT + 100
    }
    return maxY
  }, [layout])

  const handleNodeClick = (id: string) => {
    setSelectedNodeId((prev) => (prev === id ? null : id))
  }

  const toggleExpand = (reqId: string) => {
    setExpandedReqIds((prev) => {
      const next = new Set(prev)
      next.has(reqId) ? next.delete(reqId) : next.add(reqId)
      return next
    })
  }

  const handleFilterVerdict = (v: string) => {
    setFilterVerdict(v)
    setExpandedReqIds(new Set())
  }

  const handleFilterType = (t: TraceNodeType | 'all') => {
    setFilterType(t)
  }

  const handleZoom = (delta: number) => {
    setZoom((p) => Math.min(Math.max(p + delta, 0.5), 2))
  }

  const handlePan = (dx: number, dy: number) => {
    setPan((p) => ({ x: p.x + dx, y: p.y + dy }))
  }

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-full p-6 bg-surface text-text-dim font-mono text-xs">
        <svg className="w-4 h-4 animate-spin mr-2" viewBox="0 0 24 24">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V4L5 12z" />
        </svg>
        <span>Loading traceability graph…</span>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center h-full p-8 bg-surface text-text-dim font-mono text-xs text-center space-y-3">
        <svg width="24" height="24" viewBox="0 0 24 24" className="text-rose-400" aria-hidden="true">
          <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="1.5" />
          <path d="M12 7v6M12 16v1" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        </svg>
        <span className="max-w-md">{error}</span>
        <button
          onClick={handleRetry}
          className="mt-2 px-3 py-1.5 rounded-md bg-surface-lift border border-line hover:border-line-bright text-text font-mono text-xs transition-colors"
        >
          Retry
        </button>
      </div>
    )
  }

  if (!graph || graph.nodes.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-full p-6 bg-surface text-text-dim font-mono text-xs">
        <svg width="24" height="24" viewBox="0 0 24 24" className="mb-2 opacity-50">
          <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="1" />
          <line x1="12" y1="1" x2="12" y2="3" stroke="currentColor" strokeWidth="1" />
          <line x1="12" y1="21" x2="12" y2="23" stroke="currentColor" strokeWidth="1" />
          <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" stroke="currentColor" strokeWidth="1" />
          <line x1="18.36" y1="18.36" x2="19.78" y2="19.78" stroke="currentColor" strokeWidth="1" />
          <line x1="1" y1="12" x2="3" y2="12" stroke="currentColor" strokeWidth="1" />
          <line x1="21" y1="12" x2="23" y2="12" stroke="currentColor" strokeWidth="1" />
          <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" stroke="currentColor" strokeWidth="1" />
          <line x1="18.36" y1="5.64" x2="19.78" y2="4.22" stroke="currentColor" strokeWidth="1" />
        </svg>
        <span>No traceability data available for this job.</span>
      </div>
    )
  }

  // Edge elements - rendered behind nodes
  const edgeElements = filteredEdges.map((edge) => {
    const src = layout.get(edge.source)
    const tgt = layout.get(edge.target)
    if (!src || !tgt) return null

    const isSelected = highlightedIds.has(edge.source) && highlightedIds.has(edge.target)
    const cfg = EDGE_CONFIG[edge.relationship]
    const strokeWidth = isSelected ? cfg.width + 1 : cfg.width
    const stroke = isSelected ? PROVENANCE_COLORS[edge.provenance] : cfg.stroke

    // Source node exit point (right side)
    const srcExitX = src.x + NODE_WIDTH
    const srcExitY = src.y + NODE_HEIGHT / 2

    // Target node entry point (left side)
    const tgtEnterX = tgt.x
    const tgtEnterY = tgt.y + NODE_HEIGHT / 2

    // Bezier control points
    const cp1x = srcExitX + (tgtEnterX - srcExitX) * 0.5
    const cp1y = srcExitY
    const cp2x = tgtEnterX - (tgtEnterX - srcExitX) * 0.5
    const cp2y = tgtEnterY

    const opacity = isSelected ? 1 : 0.6
    const midX = (srcExitX + tgtEnterX) / 2
    const midY = (srcExitY + tgtEnterY) / 2
    const edgeLabelText = edge.provenance === 'best_effort'
      ? `${edge.relationship.replace(/_/g, ' ')} (~approx)`
      : edge.relationship.replace(/_/g, ' ')

    return (
      <g key={edge.id} pointerEvents="none">
        <path
          d={`M ${srcExitX} ${srcExitY} C ${cp1x} ${cp1y} ${cp2x} ${cp2y} ${tgtEnterX} ${tgtEnterY}`}
          fill="none"
          stroke={stroke}
          strokeWidth={strokeWidth}
          strokeDasharray={cfg.dash}
          strokeOpacity={opacity}
          markerEnd={isSelected ? 'url(#arrow-selected)' : 'url(#arrow-default)'}
        />
        <text
          x={midX}
          y={midY - 4}
          textAnchor="middle"
          fontSize={8}
          fontFamily="monospace"
          fill={isSelected ? stroke : 'var(--text-muted)'}
          opacity={isSelected ? 1 : 0.65}
        >
          {edgeLabelText}
        </text>
      </g>
    )
  })

  // Node elements
  const nodeElements = filteredNodes.map((node) => {
    const layoutNode = layout.get(node.id)
    if (!layoutNode) return null

    const isSelected = highlightedIds.has(node.id)
    const isExpanded = expandedReqIds.has(node.id)
    const config = NODE_TYPE_CONFIG[node.type]
    const statusCfg = getStatusConfig(node.status)

    const label = shortLabel(node.label, 26)

    return (
      <g
        key={node.id}
        onClick={() => {
          handleNodeClick(node.id)
          if (node.type === 'requirement') toggleExpand(node.id)
        }}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            handleNodeClick(node.id)
            if (node.type === 'requirement') toggleExpand(node.id)
          }
        }}
        className={isSelected ? 'ring-2 ring-accent' : ''}
        transform={`translate(${layoutNode.x}, ${layoutNode.y})`}
        aria-label={`${node.type}: ${node.label}${node.status ? ` (${node.status})` : ''}`}
      >
        {node.type === 'verdict' && (
          <polygon
            points={`0,${NODE_HEIGHT / 2} ${NODE_WIDTH / 2},0 ${NODE_WIDTH},${NODE_HEIGHT / 2} ${NODE_WIDTH / 2},${NODE_HEIGHT}`}
            fill={statusCfg.svgFill}
            stroke={statusCfg.svgStroke}
            strokeWidth={1.5}
            opacity={isSelected ? 1 : 0.9}
          />
        )}
        {node.type === 'assertion' && (
          <polygon
            points={`8,0 ${NODE_WIDTH - 8},0 ${NODE_WIDTH},${NODE_HEIGHT / 2} ${NODE_WIDTH - 8},${NODE_HEIGHT} 8,${NODE_HEIGHT} 0,${NODE_HEIGHT / 2}`}
            fill={config.fill}
            stroke={config.stroke}
            strokeWidth={1.5}
            opacity={isSelected ? 1 : 0.9}
          />
        )}
        {(node.type === 'requirement' || node.type === 'condition' || node.type === 'test' || node.type === 'test_result' || node.type === 'evidence') && (
          <rect
            x={0}
            y={0}
            width={NODE_WIDTH}
            height={NODE_HEIGHT}
            rx={4}
            ry={4}
            fill={config.fill}
            stroke={isSelected ? 'var(--accent)' : config.stroke}
            strokeWidth={isSelected ? 2 : 1.5}
            opacity={isSelected ? 1 : 0.9}
          />
        )}
        <text
          x={NODE_WIDTH / 2}
          y={node.type === 'evidence' ? NODE_HEIGHT / 2 + 4 : 20}
          textAnchor="middle"
          fontSize={10}
          fontFamily="monospace"
          fontWeight="500"
          fill="var(--text-dim)"
          pointerEvents="none"
        >
          {label}
        </text>
        {node.type === 'requirement' && (
          <text
            x={NODE_WIDTH - 8}
            y={NODE_HEIGHT - 8}
            textAnchor="end"
            fontSize={8}
            fontFamily="monospace"
            fill={config.stroke}
            opacity={0.7}
            pointerEvents="none"
          >
            {isExpanded ? '▲' : '▼'}
          </text>
        )}
        {node.status && (
          <circle
            cx={NODE_WIDTH - 10}
            cy={10}
            r={4}
            fill={statusCfg.svgStroke || config.stroke}
            stroke="var(--ink)"
            strokeWidth={1}
            opacity={0.9}
          />
        )}
      </g>
    )
  })

  return (
    <div className="flex flex-col h-full min-h-[640px] bg-surface">
      {/* Toolbar */}
      <div className="flex items-center justify-between px-4 py-2 bg-surface-panel border-b border-line z-10">
        <div className="flex items-center gap-3 font-tech text-[11px] text-text">
          <span className="font-semibold text-accent">Traceability Graph</span>
          <span className="text-text-muted">Job {jobId.slice(0, 8)}…</span>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {/* Verdict filter */}
          <div className="flex items-center gap-1">
            <span className="text-[10px] font-tech text-text-muted">Verdict:</span>
            {(['all', 'Verified', 'Failed', 'Unverified'] as const).map((v) => (
              <button
                key={v}
                onClick={() => handleFilterVerdict(v)}
                className={`px-1.5 py-0.5 rounded font-tech text-[10px] transition-colors
                  ${filterVerdict === v
                    ? 'bg-surface-lift border-accent text-accent'
                    : 'border-line text-text-muted hover:text-text'}`}
              >
                {v === 'all' ? 'All' : v}
              </button>
            ))}
          </div>

          {/* Node type filter */}
          <div className="flex items-center gap-1">
            <span className="text-[10px] font-tech text-text-muted">Type:</span>
            {(['all', 'requirement', 'condition', 'evidence', 'test', 'assertion', 'test_result', 'verdict'] as const).map((t) => (
              <button
                key={t}
                onClick={() => handleFilterType(t)}
                className={`px-1.5 py-0.5 rounded font-tech text-[10px] transition-colors
                  ${filterType === t
                    ? 'bg-surface-lift border-accent text-accent'
                    : 'border-line text-text-muted hover:text-text'}`}
              >
                {t === 'all' ? 'All' : t[0].toUpperCase() + t.slice(1)}
              </button>
            ))}
          </div>

          {/* Zoom controls */}
          <div className="flex items-center gap-1">
            <button
              onClick={() => handleZoom(-0.1)}
              className="px-1.5 py-0.5 rounded font-tech text-[10px] border border-line text-text hover:bg-surface-lift"
            >
              −
            </button>
            <span className="font-tech text-[10px] text-text-muted">{Math.round(zoom * 100)}%</span>
            <button
              onClick={() => handleZoom(0.1)}
              className="px-1.5 py-0.5 rounded font-tech text-[10px] border border-line text-text hover:bg-surface-lift"
            >
              +
            </button>
          </div>
        </div>
      </div>

      {/* Graph canvas */}
      <div
        className="flex-1 min-h-[560px] relative bg-surface overflow-hidden cursor-grab active:cursor-grabbing"
        onWheel={(e) => {
          if (e.ctrlKey || e.metaKey) {
            e.preventDefault()
            handleZoom(e.deltaY > 0 ? -0.1 : 0.1)
          } else {
            handlePan(-e.deltaX, -e.deltaY)
          }
        }}
      >
        <div
          className="absolute inset-0"
          style={{
            transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
            transformOrigin: '0 0',
            width: contentWidth,
            height: contentHeight,
          }}
        >
          <svg
            ref={svgRef}
            className="block"
            width={contentWidth}
            height={contentHeight}
            viewBox={`0 0 ${contentWidth} ${contentHeight}`}
          >
            {/* Background grid & directional markers */}
            <defs>
              <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
                <path d="M 40 0 L 0 0 0 40" fill="none" stroke="var(--line-subtle)" strokeWidth="0.5" />
              </pattern>
              <marker
                id="arrow-default"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="5"
                markerHeight="5"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 8 5 L 0 9 z" fill="var(--text-muted)" />
              </marker>
              <marker
                id="arrow-selected"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 8 5 L 0 9 z" fill="var(--accent)" />
              </marker>
            </defs>
            <rect width="100%" height="100%" fill="url(#grid)" />

            {/* Edges */}
            {edgeElements}

            {/* Nodes */}
            {nodeElements}
          </svg>
        </div>
      </div>

      {/* Node detail panel */}
      {selectedNodeId && filteredNodes.find((n) => n.id === selectedNodeId) && (
        <NodeDetailPanel
          node={filteredNodes.find((n) => n.id === selectedNodeId)!}
          graph={graph}
          onClose={() => setSelectedNodeId(null)}
        />
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Node detail panel
// ---------------------------------------------------------------------------

interface NodeDetailPanelProps {
  node: TraceNode
  graph: TraceabilityGraph
  onClose: () => void
}

function NodeDetailPanel({ node, graph, onClose }: NodeDetailPanelProps) {
  const connectedEdges = graph.edges.filter(
    (e) => e.source === node.id || e.target === node.id,
  )

  const statusCfg = getStatusConfig(node.status)

  return (
    <div
      className="absolute right-0 top-0 bottom-0 w-96 bg-surface border-l border-line shadow-2xl z-20 flex flex-col"
    >
      <div className="px-4 py-3 border-b border-line flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="font-tech text-[10px] font-semibold tracking-tight text-text">
            {TYPE_LABEL[node.type]}
          </span>
          <span className="font-tech text-[10px] text-text-muted">{node.id}</span>
        </div>
        <button
          onClick={onClose}
          className="p-1.5 rounded hover:bg-surface-lift text-text-muted hover:text-text"
          aria-label="Close detail panel"
        >
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <path d="M6 6l4 4M10 6l-4 4" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
          </svg>
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4 font-mono text-xs">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <span className="text-text-muted">Status:</span>
            <span
              className={`px-1.5 py-0.5 rounded text-[10px] font-mono ${statusCfg.badgeFill} ${statusCfg.badgeText} ${statusCfg.badgeBorder}`}
            >
              {node.status || '—'}
            </span>
          </div>

          {Object.entries(node.metadata).map(([key, value]) => {
            const displayKey = key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
            let displayValue: string = ''

            if (Array.isArray(value)) {
              displayValue = value.join(', ')
            } else if (value === null || value === undefined) {
              displayValue = '—'
            } else {
              displayValue = String(value)
            }

            return (
              <div key={key} className="space-y-0.5">
                <span className="text-[10px] font-mono text-text-muted block">{displayKey}</span>
                <span className="text-[11px] font-mono text-text break-all block">{displayValue}</span>
              </div>
            )
          })}
        </div>

        {connectedEdges.length > 0 && (
          <div className="border-t border-line pt-3 space-y-2">
            <span className="font-tech text-[10px] text-text-muted">Connections ({connectedEdges.length})</span>
            {connectedEdges.map((edge) => {
              const isApproximate = edge.provenance === 'best_effort'
              const peer = edge.source === node.id ? edge.target : edge.source
              const direction = edge.source === node.id ? '→' : '←'
              return (
                <div key={edge.id} className="flex items-start gap-2 font-tech text-[10px]">
                  <span className="text-text-muted">{direction}</span>
                  <div className="flex-1 min-w-0">
                    <span className="font-semibold text-text truncate block">{peer}</span>
                    <span className="text-text-muted">{edge.relationship}</span>
                    {isApproximate && (
                      <span className="ml-1 text-amber-400 italic">~approximate</span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}