import { useEffect, useRef } from 'react'

interface Node {
  x: number
  y: number
  vx: number
  vy: number
  radius: number
  baseAlpha: number
  color: string
}

interface Signal {
  fromNode: number
  toNode: number
  progress: number
  speed: number
  color: string
}

export function SignatureCanvas() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return

    const ctx = canvas.getContext('2d', { alpha: true })
    if (!ctx) return

    let animationId: number
    let width = 0
    let height = 0
    let lastTime = 0

    // Check prefers-reduced-motion
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

    // Palette: Cyan, Glacier, Muted Teal, Ice Blue
    const colors = ['#38bdf8', '#06b6d4', '#2dd4bf', '#7dd3fc']

    // Initialize constellation nodes
    const nodeCount = 28
    const nodes: Node[] = []
    const signals: Signal[] = []

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      width = window.innerWidth
      height = window.innerHeight
      canvas.width = width * dpr
      canvas.height = height * dpr
      ctx.scale(dpr, dpr)
      initNodes()
    }

    const initNodes = () => {
      nodes.length = 0
      for (let i = 0; i < nodeCount; i++) {
        nodes.push({
          x: Math.random() * width,
          y: Math.random() * height,
          vx: (Math.random() - 0.5) * 0.15,
          vy: (Math.random() - 0.5) * 0.15,
          radius: Math.random() * 1.5 + 1.2,
          baseAlpha: Math.random() * 0.25 + 0.15,
          color: colors[i % colors.length],
        })
      }
    }

    const spawnSignal = () => {
      if (nodes.length < 2 || signals.length >= 3) return
      const from = Math.floor(Math.random() * nodes.length)
      let nearestIdx = -1
      let minDist = 220

      for (let j = 0; j < nodes.length; j++) {
        if (from === j) continue
        const dx = nodes[from].x - nodes[j].x
        const dy = nodes[from].y - nodes[j].y
        const dist = Math.sqrt(dx * dx + dy * dy)
        if (dist < minDist) {
          minDist = dist
          nearestIdx = j
        }
      }

      if (nearestIdx !== -1) {
        signals.push({
          fromNode: from,
          toNode: nearestIdx,
          progress: 0,
          speed: 0.008 + Math.random() * 0.008,
          color: colors[Math.floor(Math.random() * colors.length)],
        })
      }
    }

    // Topographic undulating contour lines
    const drawTopographicContour = (timeSec: number) => {
      const contourCount = 4
      const step = height / (contourCount + 1)

      for (let c = 1; c <= contourCount; c++) {
        const baseY = step * c
        ctx.beginPath()
        ctx.strokeStyle = `rgba(56, 189, 248, ${0.015 + c * 0.005})`
        ctx.lineWidth = 1

        const points = 8
        const segmentWidth = width / (points - 1)

        for (let p = 0; p < points; p++) {
          const px = p * segmentWidth
          // Wave equation combining 2 sine waves with slow phase shifts
          const wave =
            Math.sin(p * 0.8 + timeSec * 0.12 + c) * 24 +
            Math.cos(p * 0.4 - timeSec * 0.08 + c * 1.5) * 16
          const py = baseY + wave

          if (p === 0) {
            ctx.moveTo(px, py)
          } else {
            const prevX = (p - 1) * segmentWidth
            const prevWave =
              Math.sin((p - 1) * 0.8 + timeSec * 0.12 + c) * 24 +
              Math.cos((p - 1) * 0.4 - timeSec * 0.08 + c * 1.5) * 16
            const prevY = baseY + prevWave
            const midX = (prevX + px) / 2
            const midY = (prevY + py) / 2
            ctx.quadraticCurveTo(prevX, prevY, midX, midY)
          }
        }
        ctx.stroke()
      }
    }

    const render = (time: number) => {
      if (document.hidden) {
        animationId = requestAnimationFrame(render)
        return
      }

      const timeSec = time * 0.001
      const delta = lastTime ? (time - lastTime) / 1000 : 0.016
      lastTime = time

      ctx.clearRect(0, 0, width, height)

      // 1. Draw subtle topographic background elevation contours (static under reduced-motion)
      drawTopographicContour(prefersReducedMotion ? 0 : timeSec)

      // 2. Update & draw constellation nodes
      for (let i = 0; i < nodes.length; i++) {
        const node = nodes[i]

        if (!prefersReducedMotion) {
          node.x += node.vx
          node.y += node.vy

          // Wrap edges smoothly
          if (node.x < -10) node.x = width + 10
          if (node.x > width + 10) node.x = -10
          if (node.y < -10) node.y = height + 10
          if (node.y > height + 10) node.y = -10
        }

        // Draw node
        ctx.beginPath()
        ctx.arc(node.x, node.y, node.radius, 0, Math.PI * 2)
        ctx.fillStyle = node.color
        ctx.globalAlpha = node.baseAlpha
        ctx.fill()
        ctx.globalAlpha = 1
      }

      // 3. Draw interconnections
      const maxConnectDist = 170
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const dx = nodes[i].x - nodes[j].x
          const dy = nodes[i].y - nodes[j].y
          const dist = Math.sqrt(dx * dx + dy * dy)

          if (dist < maxConnectDist) {
            const alpha = (1 - dist / maxConnectDist) * 0.07
            ctx.beginPath()
            ctx.moveTo(nodes[i].x, nodes[i].y)
            ctx.lineTo(nodes[j].x, nodes[j].y)
            ctx.strokeStyle = '#38bdf8'
            ctx.globalAlpha = alpha
            ctx.lineWidth = 0.75
            ctx.stroke()
            ctx.globalAlpha = 1
          }
        }
      }

      // 4. Update & draw signals along evidence paths
      if (!prefersReducedMotion) {
        if (Math.random() < 0.02) {
          spawnSignal()
        }

        for (let s = signals.length - 1; s >= 0; s--) {
          const sig = signals[s]
          sig.progress += sig.speed * (delta / 0.016)

          if (sig.progress >= 1) {
            signals.splice(s, 1)
            continue
          }

          const from = nodes[sig.fromNode]
          const to = nodes[sig.toNode]
          if (!from || !to) {
            signals.splice(s, 1)
            continue
          }

          const curX = from.x + (to.x - from.x) * sig.progress
          const curY = from.y + (to.y - from.y) * sig.progress

          // Bright pulse with soft aura
          ctx.beginPath()
          ctx.arc(curX, curY, 2.5, 0, Math.PI * 2)
          ctx.fillStyle = sig.color
          ctx.globalAlpha = Math.sin(sig.progress * Math.PI) * 0.8
          ctx.shadowBlur = 8
          ctx.shadowColor = sig.color
          ctx.fill()
          ctx.shadowBlur = 0
          ctx.globalAlpha = 1
        }
      }

      if (!prefersReducedMotion) {
        animationId = requestAnimationFrame(render)
      }
    }

    resize()
    window.addEventListener('resize', resize)
    animationId = requestAnimationFrame(render)

    return () => {
      window.removeEventListener('resize', resize)
      cancelAnimationFrame(animationId)
    }
  }, [])

  return (
    <div
      className="fixed inset-0 pointer-events-none z-0 overflow-hidden"
      aria-hidden="true"
      style={{ opacity: 0.85 }}
    >
      <canvas ref={canvasRef} className="w-full h-full block" />
      {/* Subtle atmospheric vignette gradient overlay */}
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          background:
            'radial-gradient(ellipse at 50% 15%, transparent 40%, rgba(8, 11, 17, 0.6) 80%, rgba(8, 11, 17, 0.95) 100%)',
        }}
      />
    </div>
  )
}

