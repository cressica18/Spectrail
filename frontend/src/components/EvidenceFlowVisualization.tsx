/**
 * EvidenceFlowVisualization — "Signal in the Code"
 *
 * Animated network graph visualizing the SpecTrail verification flow:
 * Requirement → Source Code → Tests → Evidence → Verification Status
 *
 * Uses CSS animations and SVG — no heavy animation libraries.
 * Respects prefers-reduced-motion.
 */

import { useEffect, useRef, useState } from 'react'

// Node positions for the verification flow network
// Layout: 5 columns representing the verification pipeline stages
const NODES = [
  // Column 0: Requirements
  { id: 'req-1', x: 50, y: 180, label: 'Requirements', type: 'requirement', color: '#8ab1ff' },
  { id: 'req-2', x: 50, y: 320, label: 'Requirements', type: 'requirement', color: '#8ab1ff' },

  // Column 1: Source Code
  { id: 'code-1', x: 220, y: 120, label: 'Source Code', type: 'code', color: '#a78bfa' },
  { id: 'code-2', x: 220, y: 240, label: 'Source Code', type: 'code', color: '#a78bfa' },
  { id: 'code-3', x: 220, y: 380, label: 'Source Code', type: 'code', color: '#a78bfa' },

  // Column 2: Tests
  { id: 'test-1', x: 390, y: 80, label: 'Tests', type: 'test', color: '#34d399' },
  { id: 'test-2', x: 390, y: 200, label: 'Tests', type: 'test', color: '#34d399' },
  { id: 'test-3', x: 390, y: 320, label: 'Tests', type: 'test', color: '#34d399' },
  { id: 'test-4', x: 390, y: 440, label: 'Tests', type: 'test', color: '#34d399' },

  // Column 3: Evidence
  { id: 'evidence-1', x: 560, y: 140, label: 'Evidence', type: 'evidence', color: '#fbbf24' },
  { id: 'evidence-2', x: 560, y: 260, label: 'Evidence', type: 'evidence', color: '#fbbf24' },
  { id: 'evidence-3', x: 560, y: 380, label: 'Evidence', type: 'evidence', color: '#fbbf24' },

  // Column 4: Verification Status
  { id: 'verified', x: 730, y: 140, label: 'Verified', type: 'status', color: '#34d399', status: 'verified' },
  { id: 'failed', x: 730, y: 260, label: 'Failed', type: 'status', color: '#f87171', status: 'failed' },
  { id: 'unverified', x: 730, y: 380, label: 'Unverified', type: 'status', color: '#fbbf24', status: 'unverified' },
]

// Edges connecting the nodes - represent the verification flow
const EDGES = [
  // Requirements → Source Code
  { from: 'req-1', to: 'code-1' },
  { from: 'req-1', to: 'code-2' },
  { from: 'req-2', to: 'code-2' },
  { from: 'req-2', to: 'code-3' },

  // Source Code → Tests
  { from: 'code-1', to: 'test-1' },
  { from: 'code-1', to: 'test-2' },
  { from: 'code-2', to: 'test-2' },
  { from: 'code-2', to: 'test-3' },
  { from: 'code-3', to: 'test-3' },
  { from: 'code-3', to: 'test-4' },

  // Tests → Evidence
  { from: 'test-1', to: 'evidence-1' },
  { from: 'test-2', to: 'evidence-1' },
  { from: 'test-2', to: 'evidence-2' },
  { from: 'test-3', to: 'evidence-2' },
  { from: 'test-3', to: 'evidence-3' },
  { from: 'test-4', to: 'evidence-3' },

  // Evidence → Status
  { from: 'evidence-1', to: 'verified' },
  { from: 'evidence-2', to: 'failed' },
  { from: 'evidence-3', to: 'unverified' },
]

// Type definitions
interface Node {
  id: string
  x: number
  y: number
  label: string
  type: 'requirement' | 'code' | 'test' | 'evidence' | 'status'
  color: string
  status?: 'verified' | 'failed' | 'unverified'
}

interface Edge {
  from: string
  to: string
}

interface SignalParticle {
  id: number
  edgeIndex: number
  progress: number
  speed: number
  delay: number
}

export function EvidenceFlowVisualization({
  width = 800,
  height = 520,
  className = '',
  ariaLabel = 'SpecTrail verification flow: Requirements → Source Code → Tests → Evidence → Verification Status',
}: {
  width?: number
  height?: number
  className?: string
  ariaLabel?: string
}) {
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(false)
  const [particles, setParticles] = useState<SignalParticle[]>([])
  const [animationFrame, setAnimationFrame] = useState<number | null>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const particleIdRef = useRef(0)

  // Check for reduced motion preference
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) {
      setPrefersReducedMotion(false)
      return
    }
    const mediaQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
    setPrefersReducedMotion(mediaQuery.matches)

    const handleChange = (e: MediaQueryListEvent) => setPrefersReducedMotion(e.matches)
    mediaQuery.addEventListener('change', handleChange)
    return () => mediaQuery.removeEventListener('change', handleChange)
  }, [])

  // Initialize particles
  useEffect(() => {
    if (prefersReducedMotion) return

    const initialParticles: SignalParticle[] = EDGES.map((_, i) => ({
      id: particleIdRef.current++,
      edgeIndex: i,
      progress: Math.random(), // Start at random positions
      speed: 0.0008 + Math.random() * 0.0006, // 0.0008 - 0.0014 per ms
      delay: Math.random() * 2000,
    }))

    setParticles(initialParticles)
  }, [prefersReducedMotion])

  // Animation loop using canvas for better performance
  useEffect(() => {
    if (prefersReducedMotion) return

    const canvas = canvasRef.current
    if (!canvas) return

    const ctx = canvas.getContext('2d', { alpha: true })
    if (!ctx) return

    // Set canvas size (account for device pixel ratio)
    const dpr = window.devicePixelRatio || 1
    canvas.width = width * dpr
    canvas.height = height * dpr
    canvas.style.width = `${width}px`
    canvas.style.height = `${height}px`
    ctx.scale(dpr, dpr)

    let lastTime = performance.now()

    const animate = (time: number) => {
      const dt = time - lastTime
      lastTime = time

      // Update particles
      setParticles((prev) =>
        prev.map((p) => {
          const edge = EDGES[p.edgeIndex]
          const fromNode = NODES.find((n) => n.id === edge.from)
          const toNode = NODES.find((n) => n.id === edge.to)

          if (!fromNode || !toNode) return p

          // Progress along edge
          let newProgress = p.progress + p.speed * dt
          if (newProgress >= 1) {
            // Reset to start with small delay
            return {
              ...p,
              progress: -Math.random() * 0.3,
              speed: 0.0008 + Math.random() * 0.0006,
            }
          }
          return { ...p, progress: newProgress }
        })
      )

      // Render
      ctx.clearRect(0, 0, width, height)

      // Draw edges
      EDGES.forEach((edge, i) => {
        const fromNode = NODES.find((n) => n.id === edge.from)
        const toNode = NODES.find((n) => n.id === edge.to)
        if (!fromNode || !toNode) return

        // Draw curved path
        ctx.beginPath()
        ctx.moveTo(fromNode.x, fromNode.y)

        // Quadratic curve with control point
        const midX = (fromNode.x + toNode.x) / 2
        const midY = (fromNode.y + toNode.y) / 2 - 30
        ctx.quadraticCurveTo(midX, midY, toNode.x, toNode.y)

        // Subtle edge style
        ctx.strokeStyle = 'rgba(100, 116, 139, 0.15)'
        ctx.lineWidth = 1.5
        ctx.stroke()

        // Draw particle if on this edge
        const particle = particles.find((p) => p.edgeIndex === i)
        if (particle && particle.progress > 0 && particle.progress < 1) {
          // Calculate position along quadratic curve
          const t = particle.progress
          const mt = 1 - t
          const x = mt * mt * fromNode.x + 2 * mt * t * midX + t * t * toNode.x
          const y = mt * mt * fromNode.y + 2 * mt * t * midY + t * t * toNode.y

          // Draw signal particle
          ctx.beginPath()
          ctx.arc(x, y, 3.5, 0, Math.PI * 2)
          const gradient = ctx.createRadialGradient(x, y, 0, x, y, 4)
          gradient.addColorStop(0, 'rgba(138, 177, 255, 1)')
          gradient.addColorStop(0.5, 'rgba(138, 177, 255, 0.8)')
          gradient.addColorStop(1, 'rgba(138, 177, 255, 0)')
          ctx.fillStyle = gradient
          ctx.fill()

          // Outer glow
          ctx.beginPath()
          ctx.arc(x, y, 6, 0, Math.PI * 2)
          ctx.fillStyle = 'rgba(138, 177, 255, 0.15)'
          ctx.fill()
        }
      })

      // Draw nodes
      NODES.forEach((node) => {
        // Outer glow for status nodes
        if (node.type === 'status') {
          const glowColor = node.color
          ctx.beginPath()
          ctx.arc(node.x, node.y, 22, 0, Math.PI * 2)
          const glowGradient = ctx.createRadialGradient(node.x, node.y, 0, node.x, node.y, 22)
          glowGradient.addColorStop(0, `${node.color}33`)
          glowGradient.addColorStop(1, `${node.color}00`)
          ctx.fillStyle = glowGradient
          ctx.fill()
        }

        // Node circle
        ctx.beginPath()
        ctx.arc(node.x, node.y, 16, 0, Math.PI * 2)
        ctx.fillStyle = 'rgba(15, 23, 42, 0.95)'
        ctx.fill()
        ctx.strokeStyle = node.color
        ctx.lineWidth = 2
        ctx.stroke()

        // Inner accent dot
        ctx.beginPath()
        ctx.arc(node.x, node.y, 6, 0, Math.PI * 2)
        ctx.fillStyle = node.color
        ctx.fill()

        // Type label
        ctx.font = '10px "IBM Plex Mono", monospace'
        ctx.fillStyle = 'rgba(148, 163, 184, 0.6)'
        ctx.textAlign = 'center'
        ctx.fillText(node.label, node.x, node.y + 30)
      })

      // Request next frame
      setAnimationFrame(requestAnimationFrame(animate))
    }

    setAnimationFrame(requestAnimationFrame(animate))

    return () => {
      if (animationFrame) {
        cancelAnimationFrame(animationFrame)
      }
    }
  }, [width, height, particles, prefersReducedMotion])

  // Static fallback rendering (for reduced motion or SSR)
  if (prefersReducedMotion) {
    return (
      <div
        className={`${className} relative overflow-hidden`}
        style={{ width, height }}
        role="img"
        aria-label={ariaLabel}
      >
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          preserveAspectRatio="xMidYMid meet"
          aria-hidden="true"
          style={{ overflow: 'visible' }}
        >
          <defs>
            <linearGradient id="edgeGradient" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#64748b" stopOpacity="0.15" />
              <stop offset="100%" stopColor="#64748b" stopOpacity="0.05" />
            </linearGradient>
            <filter id="nodeGlow" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="8" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Edges */}
          <g stroke="url(#edgeGradient)" strokeWidth="1.5" fill="none" strokeLinecap="round">
            {EDGES.map((edge, i) => {
              const fromNode = NODES.find((n) => n.id === edge.from)
              const toNode = NODES.find((n) => n.id === edge.to)
              if (!fromNode || !toNode) return null

              const midX = (fromNode.x + toNode.x) / 2
              const midY = (fromNode.y + toNode.y) / 2 - 30

              return (
                <path
                  key={i}
                  d={`M${fromNode.x},${fromNode.y} Q${midX},${midY} ${toNode.x},${toNode.y}`}
                  opacity="0.2"
                />
              )
            })}
          </g>

          {/* Nodes */}
          <g>
            {NODES.map((node) => (
              <g key={node.id} filter={node.type === 'status' ? 'url(#nodeGlow)' : undefined}>
                {/* Node circle */}
                <circle
                  cx={node.x}
                  cy={node.y}
                  r={16}
                  fill="rgba(15, 23, 42, 0.95)"
                  stroke={node.color}
                  strokeWidth="2"
                />
                {/* Inner accent */}
                <circle
                  cx={node.x}
                  cy={node.y}
                  r={6}
                  fill={node.color}
                />
                {/* Label */}
                <text
                  x={node.x}
                  y={node.y + 30}
                  textAnchor="middle"
                  fontFamily="'IBM Plex Mono', monospace"
                  fontSize="10"
                  fill="rgba(148, 163, 184, 0.6)"
                >
                  {node.label}
                </text>
              </g>
            ))}
          </g>
        </svg>
      </div>
    )
  }

  return (
    <div
      className={`${className} relative overflow-hidden`}
      style={{ width, height }}
      role="img"
      aria-label={ariaLabel}
    >
      <canvas
        ref={canvasRef}
        width={width}
        height={height}
        aria-hidden="true"
        style={{ width: '100%', height: '100%', display: 'block' }}
      />
      {/* Fallback for browsers without canvas support */}
      <noscript>
        <div className="absolute inset-0 flex items-center justify-center bg-slate-950">
          <svg width="120" height="120" viewBox="0 0 120 120" fill="none" aria-hidden="true">
            <circle cx="60" cy="60" r="50" stroke="#1a47d6" strokeWidth="2" fill="none" />
            <path d="M40 60h15M40 50h25M40 70h10" stroke="#8ab1ff" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </div>
      </noscript>
    </div>
  )
}

export default EvidenceFlowVisualization