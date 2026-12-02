import { BarChart3, Play, ArrowUpRight, Check, Download, LoaderCircle, Gauge, Timer, X } from 'lucide-react'
import type { Benchmark } from './types'

const CW = 600, CH = 190, PL = 44, PR = 20, PT = 16, PB = 34
function Ring({ value, tone }: { value: number | null; tone: 'mint' | 'violet' }) {
  const r = 22, c = 2 * Math.PI * r, v = value ?? 0
  return <svg className={`ring tone-${tone}`} viewBox="0 0 56 56" aria-hidden="true"><circle cx="28" cy="28" r={r} className="ring-track"/><circle cx="28" cy="28" r={r} className="ring-value" strokeDasharray={`${c * v} ${c}`} transform="rotate(-90 28 28)"/></svg>
}

export function BenchmarkChart({ runs }: { runs: Benchmark[] }) {
  const current = runs[0]
  const series = [...runs].reverse().slice(-12)
  const iw = CW - PL - PR, ih = CH - PT - PB
  const x = (i: number) => PL + (series.length === 1 ? iw / 2 : i * (iw / Math.max(series.length - 1, 1)))
  const y = (v: number) => PT + ih - v * ih
  const recall = series.map((r, i) => `${x(i)},${y(r.recall_at_k)}`)
  const update = series.map((r, i) => `${x(i)},${y(r.contradiction_update_accuracy) + (r.contradiction_update_accuracy === r.recall_at_k ? 3 : 0)}`)
  return <div className="benchmark-chart">
    <svg viewBox={`0 0 ${CW} ${CH}`} role="img" aria-label="Recall and contradiction accuracy across actual benchmark runs, in percent">
      <defs><linearGradient id="bm-area" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#5eead4" stopOpacity=".32"/><stop offset="1" stopColor="#5eead4" stopOpacity="0"/></linearGradient><linearGradient id="bm-line" x1="0" x2="1"><stop offset="0" stopColor="#34d399"/><stop offset="1" stopColor="#5eead4"/></linearGradient></defs>
      {[0, .25, .5, .75, 1].map(n => <g key={n}><line x1={PL} x2={CW - PR} y1={y(n)} y2={y(n)} className={`grid-line ${n === 0 ? 'base' : ''}`}/><text x={PL - 8} y={y(n) + 3.5} textAnchor="end" className="axis-label">{n * 100}%</text></g>)}
      {series.length > 0 && <>
        {series.length > 1 && <polygon points={`${x(0)},${y(0)} ${recall.join(' ')} ${x(series.length - 1)},${y(0)}`} fill="url(#bm-area)"/>}
        <polyline points={recall.join(' ')} fill="none" stroke="url(#bm-line)" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round"/>
        <polyline points={update.join(' ')} fill="none" stroke="#a78bfa" strokeWidth="2" strokeDasharray="5 5" strokeLinecap="round"/>
        {series.map((r, i) => <g key={r.id}><line x1={x(i)} x2={x(i)} y1={PT} y2={y(0)} className="run-guide"/><circle cx={x(i)} cy={y(r.recall_at_k)} r="5" className="run-point"><title>Run {i + 1}: Recall {(r.recall_at_k * 100).toFixed(1)}%; update {(r.contradiction_update_accuracy * 100).toFixed(1)}%</title></circle><circle cx={x(i)} cy={y(r.contradiction_update_accuracy) + (r.contradiction_update_accuracy === r.recall_at_k ? 3 : 0)} r="3" className="run-point alt"/><text x={x(i)} y={CH - 12} textAnchor="middle" className="axis-label">{series.length === 1 ? 'Run 1' : `R${i + 1}`}</text></g>)}
      </>}
      {!current && <text x={CW / 2} y={CH / 2} textAnchor="middle" className="axis-label empty">Run the benchmark to plot real measurements</text>}
    </svg><div className="chart-legend"><span><i className="dot mint"/>Recall@{current?.k ?? 3}</span><span><i className="dot violet"/>Update accuracy</span><span>{runs.length} measured {runs.length === 1 ? 'run' : 'runs'}</span></div>
    {current && <div className="compression-chart" role="img" aria-label={`Context compression: full transcripts ${current.baseline_tokens} lexical tokens versus retrieved context ${current.retrieved_tokens} lexical tokens`}>
      <div className="cmp-row"><span>Full transcript</span><i><b className="full" style={{ width: '100%' }}/></i><em>{current.baseline_tokens}</em></div>
      <div className="cmp-row"><span>Retrieved context</span><i><b className="ctx" style={{ width: `${Math.max(1.5, 100 * current.retrieved_tokens / Math.max(current.baseline_tokens, 1))}%` }}/></i><em>{current.retrieved_tokens}</em></div>
      <small>Aggregated lexical tokens across {current.query_count} queries · citations included</small>
    </div>}
  </div>
}

export default function Benchmarks({ runs, running, run, expanded = false }: { runs: Benchmark[]; running: boolean; run: () => void; expanded?: boolean }) {
  const latest = runs[0]
  function download() {
    if (!latest) return
    const url = URL.createObjectURL(new Blob([JSON.stringify(latest, null, 2)], { type: 'application/json' }))
    const anchor = document.createElement('a'); anchor.href = url; anchor.download = `mnemograph-benchmark-${latest.id.slice(0, 8)}.json`; anchor.click(); URL.revokeObjectURL(url)
  }
  return <section className={`panel benchmark-panel ${expanded ? 'expanded-benchmark' : ''}`}>
    <div className="panel-heading"><div><span className="section-kicker">MEASURE, DON'T ASSUME</span><h2>Memory benchmark <span className="tag">12 sessions</span></h2></div><button className={`button small ${running ? '' : 'primary'}`} disabled={running} onClick={run}>{running ? <LoaderCircle size={13} className="spin"/> : <Play size={13}/>}{running ? 'Evaluating…' : 'Run benchmark'}</button></div>
    <div className="benchmark-body"><div className="benchmark-numbers">
      <div className="metric"><Ring value={latest ? latest.recall_at_k : null} tone="mint"/><div><span>Recall@{latest?.k ?? 3}</span><strong>{latest ? `${(latest.recall_at_k * 100).toFixed(0)}%` : '—'}</strong><small>{latest ? `${latest.query_count} retrieval questions` : 'Evidence-based retrieval'}</small></div></div>
      <div className="metric"><Ring value={latest ? latest.contradiction_update_accuracy : null} tone="violet"/><div><span>Update accuracy</span><strong>{latest ? `${(latest.contradiction_update_accuracy * 100).toFixed(0)}%` : '—'}</strong><small>{latest ? `${latest.updates.filter(u => u.correct).length}/${latest.updates.length} corrections retained` : 'Contradictions resolved'}</small></div></div>
      <div className="metric"><span className="metric-icon"><Gauge size={18}/></span><div><span>Token compression</span><strong>{latest ? `${latest.token_compression_ratio.toFixed(1)}×` : '—'}</strong><small>{latest ? `${(latest.tokens_saved_fraction * 100).toFixed(0)}% fewer context tokens` : 'Full transcript ÷ context'}</small></div></div>
    </div><BenchmarkChart runs={runs}/></div>
    <div className="benchmark-foot"><span><BarChart3 size={13}/>Isolated synthetic fixture · lexical token estimates</span>{latest && <button className="text-button" onClick={download}>Export results <Download size={12}/></button>}</div>
    {expanded && <><div className="methodology"><h3>Transparent by construction <ArrowUpRight size={16}/></h3><p>Each run creates a fresh in-memory database, replays 12 sessions, and scores labeled source events across 9 questions. It tests changed cities, employers, preferences, episodic details and connected facts. Your workspace memories are never part of the fixture.</p><div className="method-grid"><div><b>Recall@K</b><p>Mean fraction of relevant source events retrieved in the top K results.</p></div><div><b>Contradiction-update accuracy</b><p>Expected active graph value and the same correct value at recall rank 1.</p></div><div><b>Token compression ratio</b><p>Full transcript tokens per question divided by returned context tokens, including citations.</p></div></div><p className="muted">Latency measures in-process recall, excluding HTTP and rendering. Small synthetic results are not a general performance guarantee.</p></div>
      {latest && <div className="latency-strip"><span><Timer size={14}/>In-process recall latency</span><div><b>p50</b><strong>{latest.latency_p50_ms.toFixed(2)} ms</strong></div><div><b>p95</b><strong>{latest.latency_p95_ms.toFixed(2)} ms</strong></div><span className={`tag ${latest.under_50ms ? 'green' : 'amber'}`}>{latest.under_50ms ? 'under 50 ms target' : 'over 50 ms target'}</span></div>}
      {latest && latest.updates.length > 0 && <div className="update-checks"><h3>Contradiction updates</h3><div>{latest.updates.map(u => <div key={`${u.subject}-${u.predicate}`} className={`update-check ${u.correct ? 'ok' : 'bad'}`}><span>{u.correct ? <Check size={12}/> : <X size={12}/>}</span><p>{u.subject} <b>{u.predicate.replaceAll('_', ' ')}</b></p><em>{u.actual}</em><small>expected {u.expected}</small></div>)}</div></div>}
      {latest && <div className="benchmark-detail"><div className="detail-toolbar"><h3>Retrieval casebook</h3><span className="tag green">p95 {latest.latency_p95_ms.toFixed(2)} ms</span></div><div className="table-scroll"><table><thead><tr><th>Question</th><th>Recall</th><th>Latency</th><th>Context</th></tr></thead><tbody>{latest.cases.map(c => <tr key={c.query}><td>{c.query}</td><td><span className={`success-value ${c.recall < 1 ? 'partial' : ''}`}><Check size={12}/>{(c.recall * 100).toFixed(0)}%</span></td><td className="mono">{c.latency_ms.toFixed(2)} ms</td><td className="mono">{c.context_tokens} tokens</td></tr>)}</tbody></table></div></div>}</>}
  </section>
}
