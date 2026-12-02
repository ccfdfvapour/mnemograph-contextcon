import { useEffect, useMemo, useRef, useState } from 'react'
import { Maximize2, Minus, Plus, Network, X, MousePointer2, Hand, History } from 'lucide-react'
import type { GraphData, GraphNode } from './types'

type Point = { x: number; y: number }
const W = 640, H = 400, CX = W / 2, CY = H / 2
function layout(nodes: GraphNode[], links: GraphData['edges']): Record<string, Point> {
  const points: Record<string, Point> = {}
  nodes.forEach((n, i) => { const a = i * 2.39996; points[n.id] = { x: CX + Math.cos(a) * 165, y: CY + Math.sin(a) * 130 } })
  for (let iteration = 0; iteration < 180; iteration++) {
    const delta = Object.fromEntries(nodes.map(n => [n.id, { x: (CX - points[n.id].x) * .004, y: (CY - points[n.id].y) * .004 }]))
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = points[nodes[i].id], b = points[nodes[j].id], dx = a.x - b.x, dy = a.y - b.y, d2 = Math.max(dx * dx + dy * dy, 100)
      const force = 20000 / d2, d = Math.sqrt(d2)
      delta[nodes[i].id].x += dx / d * force; delta[nodes[i].id].y += dy / d * force
      delta[nodes[j].id].x -= dx / d * force; delta[nodes[j].id].y -= dy / d * force
    }
    for (const e of links) {
      const a = points[e.source], b = points[e.target]; if (!a || !b) continue
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.max(1, Math.hypot(dx, dy)), force = (d - 170) * .025
      delta[e.source].x += dx / d * force; delta[e.source].y += dy / d * force
      delta[e.target].x -= dx / d * force; delta[e.target].y -= dy / d * force
    }
    for (const n of nodes) { points[n.id].x = Math.max(70, Math.min(W - 70, points[n.id].x + delta[n.id].x)); points[n.id].y = Math.max(56, Math.min(H - 56, points[n.id].y + delta[n.id].y)) }
  }
  return points
}
const fmt = (value: string) => new Date(value).toLocaleString(undefined, { month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' })

export default function KnowledgeGraph({ data, showHistory, onHistoryChange, snapshot = false }: { data: GraphData; showHistory: boolean; onHistoryChange: (value: boolean) => void; snapshot?: boolean }) {
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState<Point>({ x: 0, y: 0 })
  const [selected, setSelected] = useState<string | null>(null)
  const [hovered, setHovered] = useState<string | null>(null)
  const [overrides, setOverrides] = useState<Record<string, Point>>({})
  const svg = useRef<SVGSVGElement>(null)
  const dragging = useRef<string | null>(null)
  const panning = useRef<{ start: Point; origin: Point } | null>(null)
  const edges = useMemo(() => data.edges.filter(e => showHistory || e.status === 'active'), [data, showHistory])
  const nodes = useMemo(() => data.nodes.filter(n => edges.some(e => e.source === n.id || e.target === n.id)), [data, edges])
  const positions = useMemo(() => layout(nodes, edges), [nodes, edges])
  const degree = useMemo(() => { const d: Record<string, number> = {}; edges.forEach(e => { d[e.source] = (d[e.source] ?? 0) + 1; d[e.target] = (d[e.target] ?? 0) + 1 }); return d }, [edges])
  const kinds = useMemo(() => Object.fromEntries(nodes.map(n => [n.id, n.kind])), [nodes])
  const radius = (id: string) => kinds[id] === 'entity' ? 17 + Math.min(7, (degree[id] ?? 1) * 1.2) : 9
  const position = (id: string) => overrides[id] || positions[id]
  const chosen = data.edges.find(e => e.id === selected)
  const activeCount = edges.filter(e => e.status === 'active').length
  const pastCount = edges.length - activeCount
  const toSvg = (event: { clientX: number; clientY: number }) => { const matrix = svg.current?.getScreenCTM(); return matrix ? new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse()) : null }
  useEffect(() => {
    const el = svg.current; if (!el) return
    const wheel = (event: WheelEvent) => { if (!event.ctrlKey && !event.metaKey) return; event.preventDefault(); setZoom(z => Math.min(2, Math.max(.5, +(z - Math.sign(event.deltaY) * .15).toFixed(2)))) }
    el.addEventListener('wheel', wheel, { passive: false }); return () => el.removeEventListener('wheel', wheel)
  }, [])
  const move = (event: React.PointerEvent<SVGSVGElement>) => {
    const point = toSvg(event); if (!point) return
    if (dragging.current) { setOverrides(prev => ({ ...prev, [dragging.current!]: { x: (point.x - pan.x - CX) / zoom + CX, y: (point.y - pan.y - CY) / zoom + CY } })); return }
    if (panning.current) { const { start, origin } = panning.current; setPan({ x: origin.x + point.x - start.x, y: origin.y + point.y - start.y }) }
  }
  const release = () => { dragging.current = null; panning.current = null }
  const domain = useMemo(() => {
    const stamps = data.edges.flatMap(e => [Date.parse(e.valid_from), Date.parse(e.recorded_from), e.valid_to ? Date.parse(e.valid_to) : NaN, e.recorded_to ? Date.parse(e.recorded_to) : NaN]).filter(Number.isFinite)
    const min = stamps.length ? Math.min(...stamps) : 0, max = Math.max(Date.now(), ...stamps)
    return { min, span: Math.max(max - min, 1) }
  }, [data])
  const bar = (from: string, to: string | null) => { const a = (Date.parse(from) - domain.min) / domain.span, b = ((to ? Date.parse(to) : domain.min + domain.span) - domain.min) / domain.span; return { left: `${Math.max(0, a) * 100}%`, width: `${Math.max(2, (b - a) * 100)}%` } }
  const linked = (id: string) => hovered !== null && (id === hovered || edges.some(e => (e.source === hovered && e.target === id) || (e.target === hovered && e.source === id)))

  return <section className={`panel graph-panel ${snapshot ? 'is-snapshot' : ''}`}>
    <div className="panel-heading"><div><span className="section-kicker">A MEMORY YOU CAN INSPECT</span><h2>Knowledge graph <span className="count-badge">{edges.length}</span></h2></div><div className="graph-toolbar"><div className="graph-legend"><span><i className="dot mint"/>Active</span><span><i className="dash"/>Superseded</span></div><label className="toggle-label"><input type="checkbox" checked={showHistory} onChange={e => onHistoryChange(e.target.checked)}/><span className="switch"/>Show history</label></div></div>
    <div className={`graph-canvas ${hovered ? 'has-focus' : ''}`}>
      <div className="graph-hud" aria-hidden="true"><span><b>{nodes.length}</b> nodes</span><span className="mint"><b>{activeCount}</b> active</span><span className="amber"><b>{pastCount}</b> superseded</span></div>
      {snapshot && <div className="graph-snapshot"><History size={12}/>Historical snapshot</div>}
      <svg ref={svg} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Interactive temporal knowledge graph. Drag nodes or select a relation to inspect its history." onPointerMove={move} onPointerUp={release} onPointerCancel={release} onPointerLeave={() => { if (!dragging.current) panning.current = null }}>
        <defs>
          <pattern id="mg-dots" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".9" fill="#2a3d39"/></pattern>
          <radialGradient id="mg-vignette" cx="50%" cy="45%" r="70%"><stop offset="0" stopColor="#10302a" stopOpacity=".9"/><stop offset="1" stopColor="#060a09" stopOpacity="0"/></radialGradient>
          <radialGradient id="mg-entity" cx="35%" cy="30%" r="75%"><stop offset="0" stopColor="#3ee0b0"/><stop offset=".55" stopColor="#0f8a6a"/><stop offset="1" stopColor="#07443a"/></radialGradient>
          <radialGradient id="mg-halo"><stop offset="0" stopColor="#5eead4" stopOpacity=".35"/><stop offset="1" stopColor="#5eead4" stopOpacity="0"/></radialGradient>
          <linearGradient id="mg-edge" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2={W} y2={H}><stop offset="0" stopColor="#5eead4"/><stop offset="0.65" stopColor="#38bdf8"/><stop offset="1" stopColor="#a78bfa"/></linearGradient>
          <marker id="mg-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse" markerUnits="userSpaceOnUse"><path d="M0 1 L9 5 L0 9 z" fill="#7ef0cc"/></marker>
          <marker id="mg-arrow-past" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse" markerUnits="userSpaceOnUse"><path d="M0 1 L9 5 L0 9 z" fill="#c99a3c"/></marker>
          <filter id="mg-glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
        </defs>
        <rect width={W} height={H} fill="url(#mg-vignette)"/>
        <rect width={W} height={H} fill="url(#mg-dots)" className="graph-bg" onPointerDown={event => { const p = toSvg(event); if (!p) return; panning.current = { start: { x: p.x, y: p.y }, origin: pan }; event.currentTarget.setPointerCapture(event.pointerId) }}/>
        <g transform={`translate(${pan.x},${pan.y}) translate(${CX},${CY}) scale(${zoom}) translate(${-CX},${-CY})`}>
          {edges.map(e => { const a = position(e.source), b = position(e.target); if (!a || !b) return null; const active = e.status === 'active'
            const dx = b.x - a.x, dy = b.y - a.y, d = Math.max(1, Math.hypot(dx, dy)), ux = dx / d, uy = dy / d
            const sx = a.x + ux * (radius(e.source) + 2), sy = a.y + uy * (radius(e.source) + 2), tx = b.x - ux * (radius(e.target) + 3), ty = b.y - uy * (radius(e.target) + 3)
            const label = e.predicate.replaceAll('_', ' '), lw = label.length * 5.3 + 14, mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2
            const focus = hovered !== null && (e.source === hovered || e.target === hovered)
            return <g key={e.id} className={`graph-edge ${active ? 'is-active' : 'is-past'} ${selected === e.id ? 'selected' : ''} ${focus ? 'is-focus' : ''}`} tabIndex={0} role="button" aria-label={`${e.subject} ${e.predicate} ${e.object}, ${e.status}`} onClick={() => setSelected(e.id)} onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); setSelected(e.id) } }}>
              <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} className="edge-hit"/>
              <line x1={sx} y1={sy} x2={tx} y2={ty} className="edge-line" markerEnd={`url(#${active ? 'mg-arrow' : 'mg-arrow-past'})`}/>
              {active && <line x1={sx} y1={sy} x2={tx} y2={ty} className="edge-flow"/>}
              <g className="edge-tag" transform={`translate(${mx},${my})`}><rect x={-lw / 2} y={-8.5} width={lw} height={17} rx={8.5}/><text y={3.4} textAnchor="middle" className="edge-label">{label}</text></g>
            </g> })}
          {nodes.map(n => { const p = position(n.id), central = n.kind === 'entity', active = edges.some(e => e.status === 'active' && (e.source === n.id || e.target === n.id)), r = radius(n.id), label = n.label.length > 23 ? n.label.slice(0, 22) + '…' : n.label
            return <g key={n.id} transform={`translate(${p.x},${p.y})`} className={`graph-node ${central ? 'node-entity' : 'node-value'} ${active ? 'node-active' : 'node-past'} ${linked(n.id) ? 'is-linked' : ''}`} onPointerEnter={() => setHovered(n.id)} onPointerLeave={() => setHovered(h => h === n.id ? null : h)} onPointerDown={event => { event.stopPropagation(); dragging.current = n.id; event.currentTarget.setPointerCapture(event.pointerId) }}>
              <circle r={Math.max(r + 7, 16)} className="node-hit"/>
              {central && <><circle r={r + 16} fill="url(#mg-halo)"/><circle r={r + 6} className="node-orbit"/></>}
              {central ? <circle r={r} fill="url(#mg-entity)" className="node-core" filter="url(#mg-glow)"/> : <circle r={r} className="node-core"/>}
              {central && <text y="4.5" textAnchor="middle" className="node-initial">{n.label.substring(0, 1).toUpperCase()}</text>}
              <text y={central ? r + 17 : 24} textAnchor="middle" className="node-label">{label}</text><title>{n.label} · drag to move</title>
            </g> })}
        </g>
      </svg>
      {!nodes.length && <div className="graph-empty"><span><Network size={26}/></span><strong>A place for connected thoughts.</strong><small>Load the scenario or tell the agent a fact.</small></div>}
      <div className="graph-controls"><button aria-label="Zoom out" onClick={() => setZoom(z => Math.max(.5, z - .15))}><Minus size={14}/></button><span>{Math.round(zoom * 100)}%</span><button aria-label="Zoom in" onClick={() => setZoom(z => Math.min(2, z + .15))}><Plus size={14}/></button><button aria-label="Reset graph layout" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); setOverrides({}); setSelected(null) }}><Maximize2 size={13}/></button></div>
      {chosen && <div className="edge-inspector"><button aria-label="Close relation details" onClick={() => setSelected(null)}><X size={14}/></button><span className={`tag ${chosen.status === 'active' ? 'green' : 'amber'}`}>{chosen.status}</span><strong>{chosen.subject} <span>→</span> {chosen.object}</strong><span className="inspector-predicate">{chosen.predicate.replaceAll('_', ' ')}</span>
        <div className="bitemporal" aria-hidden="true"><div><span>Valid time</span><i><b className="valid" style={bar(chosen.valid_from, chosen.valid_to)}/></i></div><div><span>Recorded time</span><i><b className="recorded" style={bar(chosen.recorded_from, chosen.recorded_to)}/></i></div></div>
        <dl><dt>Valid from</dt><dd>{fmt(chosen.valid_from)}</dd><dt>Valid until</dt><dd>{chosen.valid_to ? fmt(chosen.valid_to) : 'Open interval'}</dd><dt>Learned at</dt><dd>{fmt(chosen.recorded_from)}</dd><dt>Recorded until</dt><dd>{chosen.recorded_to ? fmt(chosen.recorded_to) : 'Current belief revision'}</dd><dt>Source</dt><dd title={chosen.event_id} className="mono">{chosen.event_id.slice(0, 12)}…</dd></dl></div>}
    </div>
    <div className="graph-footer"><span><MousePointer2 size={12}/>Drag a node · select a relation</span><span><Hand size={12}/>Drag canvas to pan · Ctrl+wheel zoom</span><span className="mono">Bi-temporal / 1-hop</span></div>
  </section>
}
