/**
 * EvidenceFlowVisualization — Sophisticated Evidence Investigation Map.
 *
 * Visually maps the complete SpecTrail verification trail:
 * Requirements → Source Code AST → Test Assertions → Evidence Proof → Verdict
 *
 * Features:
 * - 5-column forensic CAD/blueprint layout with precise orthogonal bus routing.
 * - Purposeful signal traversal animations tracing Verified, Failed, and Unverified outcomes.
 * - Interactive route spotlighting: filter by specific requirement (REQ-001, REQ-002, REQ-005).
 * - Full prefers-reduced-motion static schematic fallback.
 * - Supports real backend Report state or ground-truth golden dataset (orders_api).
 * - Clean animation loop with visibility change detection & pause control.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { Report, RequirementStatus } from '../types/api'

interface VisualNode {
  id: string
  col: number
  y: number
  tag: string
  title: string
  sub?: string
  status: RequirementStatus
}

interface VisualPath {
  id: string
  fromCol: number
  fromY: number
  toCol: number
  toY: number
  status: RequirementStatus
  reqId: string
  strokeDash?: string
}

interface TraceParticle {
  id: number
  pathIndex: number
  progress: number
  speed: number
  status: RequirementStatus
}

interface Props {
  report?: Report | null
  activeReqId?: string | null
  onSelectReq?: (reqId: string) => void
  isInteractive?: boolean
  className?: string
  ariaLabel?: string
  width?: number
  height?: number
}

// Ground-truth golden dataset representing examples/orders_api
const GOLDEN_SPEC = {
  requirements: [
    {
      id: 'REQ-001',
      title: 'Idempotent Payment Auth',
      sub: '2 conditions · HTTP 201',
      code: 'orders/app.py:ship_order',
      codeSub: 'fn · lines 68–94',
      test: 'test_orders.py::test_create',
      testSub: 'assert status == 201',
      evidence: 'AST Call-Site Link',
      evidenceSub: 'Passing assertion match',
      status: 'Verified' as RequirementStatus,
    },
    {
      id: 'REQ-002',
      title: 'Unpaid Shipping Guard',
      sub: 'Intentional defect',
      code: 'orders/app.py:ship_order',
      codeSub: 'Missing payment guard',
      test: 'test_orders.py::test_ship_unpaid',
      testSub: 'assert resp.status == 400',
      evidence: 'Assertion Error Diff',
      evidenceSub: 'Received 200 != 400',
      status: 'Failed' as RequirementStatus,
    },
    {
      id: 'REQ-005',
      title: 'Audit Log State Trace',
      sub: 'Missing covering test',
      code: 'orders/app.py:AUDIT_LOG',
      codeSub: 'dict · line 18',
      test: 'test_orders.py::test_ship_paid',
      testSub: 'No AUDIT assertions',
      evidence: 'No Covering Test',
      evidenceSub: 'UNV_NO_COVERING_TEST',
      status: 'Unverified' as RequirementStatus,
    },
  ],
}

// Column horizontal positions across 1000px coordinate space
const COL_X = [40, 245, 455, 665, 870]
const COL_WIDTHS = [170, 175, 175, 170, 95]
const NODE_HEIGHT = 58

export function EvidenceFlowVisualization({
  report,
  activeReqId: externalActiveReqId,
  onSelectReq,
  className = '',
  ariaLabel = 'SpecTrail evidence investigation map: Requirements to Source Code to Tests to Evidence to Verification',
}: Props) {
  const [selectedReqFilter, setSelectedReqFilter] = useState<string>('all')
  const [isPaused, setIsPaused] = useState(false)
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(false)
  const [particles, setParticles] = useState<TraceParticle[]>([])
  const animationFrameRef = useRef<number | null>(null)
  const lastTimeRef = useRef<number>(performance.now())

  const isRealData = Boolean(report && report.requirements && report.requirements.length > 0)

  // Sync external active requirement
  useEffect(() => {
    if (externalActiveReqId) {
      setSelectedReqFilter(externalActiveReqId)
    }
  }, [externalActiveReqId])

  // Reduced motion media query detection
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    setPrefersReducedMotion(mq.matches)
    const listener = (e: MediaQueryListEvent) => setPrefersReducedMotion(e.matches)
    mq.addEventListener('change', listener)
    return () => mq.removeEventListener('change', listener)
  }, [])

  // Build nodes & connections
  const { nodes, paths, filterOptions } = useMemo(() => {
    const visualNodes: VisualNode[] = []
    const visualPaths: VisualPath[] = []
    const options: { id: string; label: string; status: RequirementStatus }[] = []

    if (isRealData && report) {
      // Map up to 4 real requirements from backend report
      const displayReqs = report.requirements.slice(0, 4)
      const rowY = [90, 165, 240, 315]

      displayReqs.forEach((req, idx) => {
        const y = rowY[idx] ?? (90 + idx * 75)
        options.push({ id: req.req_id, label: `${req.req_id} (${req.status})`, status: req.status })

        // 1. Requirement Spec
        visualNodes.push({
          id: `req-${req.req_id}`,
          col: 0,
          y,
          tag: req.req_id,
          title: `${req.req_id} Spec`,
          sub: `${req.conditions.length} condition${req.conditions.length === 1 ? '' : 's'}`,
          status: req.status,
        })

        // 2. Source Code
        const link = report.validated_links.find((l) => req.conditions.some((c) => c.condition_id === l.condition_id))
        const evItem = link ? report.evidence_items.find((e) => e.id === link.evidence_id) : null
        const codeTitle = evItem ? (evItem.qualname ?? evItem.path.split('/').pop() ?? 'Source AST') : 'AST Index'
        const codeSub = evItem?.start_line ? `L${evItem.start_line}–${evItem.end_line ?? ''}` : 'Symbol definition'

        visualNodes.push({
          id: `code-${req.req_id}`,
          col: 1,
          y,
          tag: 'AST',
          title: codeTitle,
          sub: codeSub,
          status: req.status,
        })

        // 3. Test
        const testItem = report.test_results.items[idx]
        const testTitle = testItem ? (testItem.nodeid.split('::').pop() ?? 'pytest') : 'Covering test'
        const testSub = testItem ? `${testItem.outcome} (${testItem.duration.toFixed(2)}s)` : 'Test outcome'

        visualNodes.push({
          id: `test-${req.req_id}`,
          col: 2,
          y,
          tag: 'TEST',
          title: testTitle,
          sub: testSub,
          status: req.status,
        })

        // 4. Evidence
        visualNodes.push({
          id: `evi-${req.req_id}`,
          col: 3,
          y,
          tag: 'PROOF',
          title: req.reason_code ? req.reason_code.replace('UNV_', '') : 'Validated Link',
          sub: req.explanation ? req.explanation.slice(0, 24) + '…' : 'Deterministic rule',
          status: req.status,
        })

        // 5. Verdict
        visualNodes.push({
          id: `verdict-${req.req_id}`,
          col: 4,
          y,
          tag: 'VERDICT',
          title: req.status,
          status: req.status,
        })

        // Connections across columns
        for (let c = 0; c < 4; c++) {
          visualPaths.push({
            id: `path-${req.req_id}-${c}`,
            fromCol: c,
            fromY: y,
            toCol: c + 1,
            toY: y,
            status: req.status,
            reqId: req.req_id,
            strokeDash: req.status === 'Unverified' && c >= 2 ? '4 4' : undefined,
          })
        }
      })
    } else {
      // Golden example dataset
      const rowY = [90, 195, 300]
      GOLDEN_SPEC.requirements.forEach((req, idx) => {
        const y = rowY[idx]
        options.push({ id: req.id, label: `${req.id} · ${req.status}`, status: req.status })

        // Col 0: Spec
        visualNodes.push({
          id: `req-${req.id}`,
          col: 0,
          y,
          tag: req.id,
          title: req.title,
          sub: req.sub,
          status: req.status,
        })

        // Col 1: AST Code
        visualNodes.push({
          id: `code-${req.id}`,
          col: 1,
          y,
          tag: 'AST',
          title: req.code,
          sub: req.codeSub,
          status: req.status,
        })

        // Col 2: Test Assertion
        visualNodes.push({
          id: `test-${req.id}`,
          col: 2,
          y,
          tag: 'PYTEST',
          title: req.test,
          sub: req.testSub,
          status: req.status,
        })

        // Col 3: Evidence Proof
        visualNodes.push({
          id: `evi-${req.id}`,
          col: 3,
          y,
          tag: 'PROOF',
          title: req.evidence,
          sub: req.evidenceSub,
          status: req.status,
        })

        // Col 4: Verdict
        visualNodes.push({
          id: `verdict-${req.id}`,
          col: 4,
          y,
          tag: 'VERDICT',
          title: req.status,
          status: req.status,
        })

        // Orthogonal connections across the 4 segments
        for (let c = 0; c < 4; c++) {
          visualPaths.push({
            id: `path-${req.id}-${c}`,
            fromCol: c,
            fromY: y,
            toCol: c + 1,
            toY: y,
            status: req.status,
            reqId: req.id,
            strokeDash: req.status === 'Unverified' && c === 2 ? '4 4' : undefined,
          })
        }
      })
    }

    return { nodes: visualNodes, paths: visualPaths, filterOptions: options }
  }, [isRealData, report])

  // Initialize trace particles
  useEffect(() => {
    if (prefersReducedMotion || paths.length === 0) {
      setParticles([])
      return
    }

    const initial: TraceParticle[] = paths.map((path, index) => ({
      id: index,
      pathIndex: index,
      progress: (index * 0.25) % 1,
      speed: 0.00065 + (index % 3) * 0.0001,
      status: path.status,
    }))
    setParticles(initial)
  }, [paths, prefersReducedMotion])

  // Animation frame loop with visibility handling & cleanup
  useEffect(() => {
    if (prefersReducedMotion || isPaused) {
      if (animationFrameRef.current) cancelAnimationFrame(animationFrameRef.current)
      return
    }

    let active = true

    const onVisibilityChange = () => {
      if (document.visibilityState === 'hidden') {
        if (animationFrameRef.current) cancelAnimationFrame(animationFrameRef.current)
      } else {
        lastTimeRef.current = performance.now()
        animationFrameRef.current = requestAnimationFrame(animate)
      }
    }

    document.addEventListener('visibilitychange', onVisibilityChange)

    const animate = (time: number) => {
      if (!active) return
      const dt = Math.min(time - lastTimeRef.current, 50) // clamp max delta time
      lastTimeRef.current = time

      setParticles((prev) =>
        prev.map((p) => {
          let nextProg = p.progress + p.speed * dt
          if (nextProg > 1) {
            nextProg = 0
          }
          return { ...p, progress: nextProg }
        })
      )

      animationFrameRef.current = requestAnimationFrame(animate)
    }

    lastTimeRef.current = performance.now()
    animationFrameRef.current = requestAnimationFrame(animate)

    return () => {
      active = false
      document.removeEventListener('visibilitychange', onVisibilityChange)
      if (animationFrameRef.current) cancelAnimationFrame(animationFrameRef.current)
    }
  }, [prefersReducedMotion, isPaused])

  const handleSelectReq = useCallback(
    (reqId: string) => {
      setSelectedReqFilter(reqId)
      if (onSelectReq && reqId !== 'all') {
        onSelectReq(reqId)
      }
    },
    [onSelectReq]
  )

  // Compute elbow path coordinates
  const getPathCoords = (path: VisualPath) => {
    const x1 = COL_X[path.fromCol] + COL_WIDTHS[path.fromCol]
    const y1 = path.fromY + NODE_HEIGHT / 2
    const x2 = COL_X[path.toCol]
    const y2 = path.toY + NODE_HEIGHT / 2
    const midX = (x1 + x2) / 2
    return {
      d: `M ${x1} ${y1} L ${midX} ${y1} L ${midX} ${y2} L ${x2} ${y2}`,
      x1,
      y1,
      midX,
      x2,
      y2,
    }
  }

  // Get particle coordinates along elbow path
  const getParticlePos = (path: VisualPath, progress: number) => {
    const { x1, y1, midX, x2, y2 } = getPathCoords(path)
    const leg1 = midX - x1
    const leg2 = Math.abs(y2 - y1)
    const leg3 = x2 - midX
    const total = leg1 + leg2 + leg3

    const tDist = progress * total

    if (tDist <= leg1) {
      return { x: x1 + tDist, y: y1 }
    } else if (tDist <= leg1 + leg2) {
      const vDist = tDist - leg1
      const y = y1 < y2 ? y1 + vDist : y1 - vDist
      return { x: midX, y }
    } else {
      const hDist = tDist - (leg1 + leg2)
      return { x: midX + hDist, y: y2 }
    }
  }

  const getStatusColor = (status: RequirementStatus) => {
    switch (status) {
      case 'Verified':
        return '#10b981' // emerald-500
      case 'Failed':
        return '#f43f5e' // rose-500
      case 'Unverified':
        return '#f59e0b' // amber-500
    }
  }

  return (
    <div
      className={`card relative overflow-hidden bg-surface-panel/95 border-line shadow-2xl ${className}`}
      role="region"
      aria-label={ariaLabel}
    >
      {/* CAD Coordinate Background Grid */}
      <div className="tech-grid" aria-hidden="true" />

      {/* Control Bar */}
      <div className="flex items-center justify-between px-4 sm:px-6 py-3 border-b border-line bg-surface/80 backdrop-blur-sm flex-wrap gap-2 z-10 relative">
        <div className="flex items-center gap-2.5">
          <span className="w-2 h-2 rounded-full bg-accent animate-pulse" />
          <span className="font-mono text-xs font-semibold tracking-wide text-text uppercase">
            {isRealData ? 'Live Evidence Investigation Map' : 'Illustrative Forensic Investigation Map'}
          </span>
          <span className="hidden sm:inline-block text-[10px] font-mono px-2 py-0.5 rounded border border-line bg-surface-lift text-text-dim">
            {isRealData ? `Job ${report?.job_id.slice(0, 8)}` : 'orders_api Golden Baseline'}
          </span>
        </div>

        {/* Route Filter Controls & Pause Toggle */}
        <div className="flex items-center gap-1.5 flex-wrap">
          <div className="flex items-center gap-1 bg-surface-panel p-1 rounded-lg border border-line-subtle">
            <button
              type="button"
              onClick={() => handleSelectReq('all')}
              className={`px-2 py-0.5 rounded text-[11px] font-mono transition-colors
                ${selectedReqFilter === 'all'
                  ? 'bg-accent/20 text-accent font-semibold border border-accent/40'
                  : 'text-text-muted hover:text-text'}`}
              aria-pressed={selectedReqFilter === 'all'}
            >
              All Routes
            </button>
            {filterOptions.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => handleSelectReq(opt.id)}
                className={`px-2 py-0.5 rounded text-[11px] font-mono transition-colors flex items-center gap-1
                  ${selectedReqFilter === opt.id
                    ? 'bg-surface-lift text-text font-semibold border border-line-bright'
                    : 'text-text-muted hover:text-text'}`}
                aria-pressed={selectedReqFilter === opt.id}
              >
                <span
                  className="w-1.5 h-1.5 rounded-full"
                  style={{ backgroundColor: getStatusColor(opt.status) }}
                />
                <span>{opt.id}</span>
              </button>
            ))}
          </div>

          {!prefersReducedMotion && (
            <button
              type="button"
              onClick={() => setIsPaused(!isPaused)}
              className="px-2.5 py-1 rounded-md text-[11px] font-mono border border-line-subtle hover:border-line text-text-muted hover:text-text transition-colors flex items-center gap-1.5"
              aria-label={isPaused ? 'Resume trace signals animation' : 'Pause trace signals animation'}
              title={isPaused ? 'Resume trace signals animation' : 'Pause trace signals animation'}
            >
              {isPaused ? (
                <>
                  <svg width="10" height="10" viewBox="0 0 12 12" fill="currentColor">
                    <path d="M3 2l7 4-7 4V2z" />
                  </svg>
                  <span>Play</span>
                </>
              ) : (
                <>
                  <svg width="10" height="10" viewBox="0 0 12 12" fill="currentColor">
                    <path d="M2 2h3v8H2V2zm5 0h3v8H7V2z" />
                  </svg>
                  <span>Pause</span>
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {/* SVG Canvas Container */}
      <div className="relative w-full overflow-x-auto p-2 sm:p-4">
        <svg
          viewBox="0 0 1000 400"
          className="w-full h-auto min-w-[760px] max-w-full block"
          style={{ overflow: 'visible' }}
          aria-hidden="true"
        >
          <defs>
            {/* Soft glow filter */}
            <filter id="signal-glow" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="3.5" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Column Header Titles */}
          <g className="font-mono text-[10px] uppercase font-semibold fill-slate-500 tracking-wider">
            <text x={COL_X[0]} y={38}>01 · SPECIFICATION</text>
            <text x={COL_X[1]} y={38}>02 · SOURCE CODE AST</text>
            <text x={COL_X[2]} y={38}>03 · TEST ASSERTIONS</text>
            <text x={COL_X[3]} y={38}>04 · EVIDENCE PROOF</text>
            <text x={COL_X[4]} y={38}>05 · VERDICT</text>
          </g>

          {/* Column Dividers */}
          {COL_X.slice(1).map((x, idx) => (
            <line
              key={idx}
              x1={x - 22}
              y1={24}
              x2={x - 22}
              y2={385}
              stroke="#1b2538"
              strokeWidth="1"
              strokeDasharray="2 4"
            />
          ))}

          {/* Orthogonal Bus Routing Lines */}
          <g fill="none">
            {paths.map((path) => {
              const { d } = getPathCoords(path)
              const isSelected = selectedReqFilter === 'all' || selectedReqFilter === path.reqId
              const strokeColor = isSelected ? getStatusColor(path.status) : '#222f46'
              const strokeOpacity = isSelected ? 0.85 : 0.2
              const strokeWidth = isSelected ? 2 : 1.25

              return (
                <path
                  key={path.id}
                  d={d}
                  stroke={strokeColor}
                  strokeWidth={strokeWidth}
                  strokeOpacity={strokeOpacity}
                  strokeDasharray={path.strokeDash}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="transition-all duration-300"
                />
              )
            })}
          </g>

          {/* Signal Pulse Particles (Traveling along paths) */}
          {!prefersReducedMotion &&
            !isPaused &&
            particles.map((p) => {
              const path = paths[p.pathIndex]
              if (!path) return null
              const isSelected = selectedReqFilter === 'all' || selectedReqFilter === path.reqId
              if (!isSelected) return null

              const pos = getParticlePos(path, p.progress)
              const color = getStatusColor(path.status)

              return (
                <g key={p.id}>
                  {/* Outer pulse */}
                  <circle
                    cx={pos.x}
                    cy={pos.y}
                    r={5}
                    fill={color}
                    opacity={0.35}
                    filter="url(#signal-glow)"
                  />
                  {/* Core packet */}
                  <circle
                    cx={pos.x}
                    cy={pos.y}
                    r={2.5}
                    fill="#ffffff"
                  />
                </g>
              )
            })}

          {/* Visual Node Cards */}
          {nodes.map((node) => {
            const isSelected =
              selectedReqFilter === 'all' ||
              node.id.includes(selectedReqFilter) ||
              node.tag === selectedReqFilter

            const x = COL_X[node.col]
            const width = COL_WIDTHS[node.col]
            const y = node.y
            const statusColor = getStatusColor(node.status)
            const opacity = isSelected ? 1 : 0.35

            // Column 4 is a special verdict pill
            if (node.col === 4) {
              return (
                <g
                  key={node.id}
                  opacity={opacity}
                  className="transition-opacity duration-300"
                  tabIndex={0}
                  role="button"
                  aria-label={`Verdict node: ${node.title}`}
                >
                  <rect
                    x={x}
                    y={y + 12}
                    width={width}
                    height={34}
                    rx={6}
                    fill="#0a0e18"
                    stroke={isSelected ? statusColor : '#25344d'}
                    strokeWidth={isSelected ? 1.5 : 1}
                  />
                  <circle
                    cx={x + 14}
                    cy={y + 29}
                    r={3.5}
                    fill={statusColor}
                  />
                  <text
                    x={x + 24}
                    y={y + 33}
                    fontFamily="ui-monospace, monospace"
                    fontSize="11"
                    fontWeight="700"
                    fill={statusColor}
                  >
                    {node.title}
                  </text>
                </g>
              )
            }

            return (
              <g
                key={node.id}
                opacity={opacity}
                className="transition-opacity duration-300 cursor-pointer"
                onClick={() => node.col === 0 && handleSelectReq(node.tag)}
                tabIndex={0}
                role="button"
                aria-label={`Node ${node.tag}: ${node.title}`}
              >
                {/* Node Box */}
                <rect
                  x={x}
                  y={y}
                  width={width}
                  height={NODE_HEIGHT}
                  rx={8}
                  fill="#0c121d"
                  stroke={isSelected ? '#334668' : '#1b2538'}
                  strokeWidth={1}
                />

                {/* Left accent indicator strip for specification column */}
                {node.col === 0 && (
                  <rect
                    x={x}
                    y={y}
                    width={3.5}
                    height={NODE_HEIGHT}
                    rx={2}
                    fill={statusColor}
                  />
                )}

                {/* Tag Chip */}
                <rect
                  x={x + 8}
                  y={y + 8}
                  width={node.col === 0 ? 56 : 38}
                  height={15}
                  rx={3}
                  fill="#141c2c"
                  stroke="#223048"
                  strokeWidth="0.5"
                />
                <text
                  x={x + 12}
                  y={y + 19}
                  fontFamily="ui-monospace, monospace"
                  fontSize="9"
                  fontWeight="600"
                  fill="#94a3b8"
                >
                  {node.tag}
                </text>

                {/* Node Title */}
                <text
                  x={x + (node.col === 0 ? 70 : 52)}
                  y={y + 20}
                  fontFamily="'Space Grotesk', 'Inter', sans-serif"
                  fontSize="11"
                  fontWeight="600"
                  fill="#f1f5f9"
                >
                  {node.title.length > 18 ? node.title.slice(0, 17) + '…' : node.title}
                </text>

                {/* Subtitle / Path */}
                {node.sub && (
                  <text
                    x={x + 8}
                    y={y + 42}
                    fontFamily="ui-monospace, monospace"
                    fontSize="9.5"
                    fill="#64748b"
                  >
                    {node.sub.length > 25 ? node.sub.slice(0, 24) + '…' : node.sub}
                  </text>
                )}
              </g>
            )
          })}
        </svg>
      </div>

      {/* Footer Legend Bar */}
      <div className="flex items-center justify-between px-4 sm:px-6 py-2.5 bg-surface-panel border-t border-line text-xs font-mono text-text-muted flex-wrap gap-2">
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-400" />
            <span className="text-emerald-300 font-medium">Verified: Validated assertion proof + passing pytest</span>
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-rose-400" />
            <span className="text-rose-300 font-medium">Failed: Defect assertion mismatch</span>
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-amber-400" />
            <span className="text-amber-300 font-medium">Unverified: Missing or ambiguous proof</span>
          </span>
        </div>

        <span className="text-[10px] text-text-faint">
          Deterministic Rule Engine · No LLM Verdict Bias
        </span>
      </div>
    </div>
  )
}

export default EvidenceFlowVisualization
