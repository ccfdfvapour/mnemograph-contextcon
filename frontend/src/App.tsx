import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, ArrowDownToLine, ArrowRight, ArrowUpRight, BookOpen, BrainCircuit, Check, ChevronDown, CircleHelp, Clock3, Database, FlaskConical, GitBranch, Layers3, LoaderCircle, MessageSquare, MessageSquareOff, Network, Plus, RefreshCw, Search, Send, ShieldCheck, Sparkles, Terminal, Trash2, X, Zap } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { api } from './api'
import type { Audit, Benchmark, ChatResult, GraphData, MemoryEvent, RecallResult, State } from './types'
import KnowledgeGraph from './KnowledgeGraph'
import Benchmarks from './Benchmarks'
import MekoPanel from './MekoPanel'

type Tab = 'workbench' | 'explorer' | 'benchmarks'
type Turn = { id: number; message: string; result: ChatResult }
const EMPTY_GRAPH: GraphData = { nodes: [], edges: [], as_of: '', known_at: '' }
const date = (value: string) => new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
const HEADINGS: Record<Tab, { crumb: string; lead: string; accent: string; copy: string }> = {
  workbench: { crumb: 'Agent workbench', lead: 'Context that ', accent: 'carries forward.', copy: 'Give your agent a past. See what changes in its next conversation.' },
  explorer: { crumb: 'Memory explorer', lead: 'Every memory. ', accent: 'A clear history.', copy: 'Trace what was learned, when it was true, and what replaced it.' },
  benchmarks: { crumb: 'Benchmarks', lead: 'Put memory ', accent: 'to the test.', copy: 'Reproducible sessions. Inspectable evidence. Measured continuity.' },
}

function Stat({ label, value, detail, icon: Icon, tone }: { label: string; value: string | number; detail: string; icon: LucideIcon; tone: 'mint' | 'sky' | 'violet' | 'amber' }) {
  return <div className={`stat-card tone-${tone}`}>
    <div className="stat-top"><span>{label}</span><span className="stat-icon"><Icon size={15}/></span></div>
    <div className="stat-bottom"><strong>{value}</strong><span>{detail}</span></div>
    <i className="stat-glow" aria-hidden="true"/>
  </div>
}

function ScoreBar({ label, value }: { label: string; value: number }) {
  return <span className="mini-score"><span>{label}</span><i><b style={{ width: `${Math.max(4, Math.min(1, value) * 100)}%` }}/></i><em>{value.toFixed(2)}</em></span>
}

export default function App() {
  const [tab, setTab] = useState<Tab>('workbench')
  const [namespace, setNamespace] = useState('demo')
  const [state, setState] = useState<State | null>(null)
  const [graph, setGraph] = useState<GraphData>(EMPTY_GRAPH)
  const [audit, setAudit] = useState<Audit | null>(null)
  const [runs, setRuns] = useState<Benchmark[]>([])
  const [error, setError] = useState('')
  const [connected, setConnected] = useState(false)
  const [busy, setBusy] = useState(false)
  const [running, setRunning] = useState(false)
  const [showHistory, setShowHistory] = useState(true)
  const [session, setSession] = useState(() => `session-${Date.now()}`)
  const [turns, setTurns] = useState<Turn[]>([])
  const [message, setMessage] = useState('')
  const [remember, setRemember] = useState(true)
  const [notice, setNotice] = useState('')
  const chatEnd = useRef<HTMLDivElement>(null)
  const activeNamespace = useRef(namespace)
  activeNamespace.current = namespace
  const refresh = useCallback(async () => {
    try {
      const [nextState, nextGraph, nextAudit, history] = await Promise.all([
        api<State>(`/api/state?namespace=${namespace}`), api<GraphData>(`/api/graph?namespace=${namespace}`), api<Audit>('/api/audit_contradictions', { namespace }), api<{ runs: Benchmark[] }>('/api/benchmarks'),
      ])
      if (activeNamespace.current !== namespace) return
      setState(nextState); setGraph(nextGraph); setAudit(nextAudit); setRuns(history.runs); setConnected(true)
    } catch (err) { if (activeNamespace.current === namespace) { setConnected(false); setError((err as Error).message) } }
  }, [namespace])
  useEffect(() => { void refresh(); const timer = window.setInterval(() => { void refresh() }, 8000); return () => clearInterval(timer) }, [refresh])
  useEffect(() => { chatEnd.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) }, [turns])
  useEffect(() => { if (!notice) return; const timer = setTimeout(() => setNotice(''), 5000); return () => clearTimeout(timer) }, [notice])

  async function seed() {
    setBusy(true); setError('')
    try { const result = await api<{ seeded: boolean; reason?: string }>('/api/demo', { namespace }); setNotice(result.seeded ? 'Seven sessions loaded. Try asking where you live now.' : result.reason ?? 'Scenario already loaded.'); await refresh() } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  async function send(text: string) {
    if (!text.trim() || busy) return
    setBusy(true); setError(''); setMessage('')
    try { const result = await api<ChatResult>('/api/chat', { namespace, session_id: session, message: text.trim(), remember_message: remember }); setTurns(t => [...t, { id: Date.now(), message: text.trim(), result }]); await refresh() } catch (err) { setMessage(text); setError((err as Error).message) } finally { setBusy(false) }
  }
  async function runBenchmark() {
    setRunning(true); setError('')
    try { await api<Benchmark>('/api/benchmark', { k: 3 }); await refresh(); setNotice('Benchmark complete. Every metric comes from this measured run.') } catch (err) { setError((err as Error).message) } finally { setRunning(false) }
  }
  async function consolidate() {
    setBusy(true)
    try { const result = await api<{ processed_events: number; facts_created: number }>('/api/consolidate', { namespace }); setNotice(`Consolidated ${result.processed_events} events into ${result.facts_created} facts.`); await refresh() } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  function newSession() { setSession(`session-${Date.now()}`); setTurns([]); setNotice('New conversation started. Persistent memories carry forward.') }
  const latest = runs[0]
  const heading = HEADINGS[tab]
  const sessions = new Set(state?.events.map(e => e.session_id) ?? []).size
  const memoryTokens = turns.reduce((sum, t) => sum + t.result.memory_on.context_tokens, 0)

  return <div className="app-shell">
    <div className="aurora" aria-hidden="true"><i/><i/><i/></div>
    <aside className="sidebar">
      <a className="brand" href="#" onClick={e => { e.preventDefault(); setTab('workbench') }}><span className="brand-symbol"><Network size={20}/></span><span>MnemoGraph<small>THE CONTINUITY LAYER</small></span></a>
      <div className="workspace-selector"><div className="workspace-icon">{namespace === 'demo' ? 'CC' : 'SB'}</div><div><small>LOCAL WORKSPACE</small><select aria-label="Memory namespace" value={namespace} disabled={busy || running} onChange={e => { setNamespace(e.target.value); setState(null); setGraph(EMPTY_GRAPH); setTurns([]); setAudit(null); setError('') }}><option value="demo">ContextCon demo</option><option value="sandbox">Your sandbox</option></select></div><ChevronDown size={14}/></div>
      <p className="nav-label">BUILD WITH MEMORY</p>
      <nav>{([{ id: 'workbench', label: 'Agent workbench', icon: MessageSquare }, { id: 'explorer', label: 'Memory explorer', icon: Layers3 }, { id: 'benchmarks', label: 'Benchmarks', icon: FlaskConical }] as const).map(({ id, label, icon: Icon }) => <button key={id} className={`nav-item ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}><Icon size={17}/>{label}{tab === id && <span className="nav-dot"/>}</button>)}</nav>
      <div className="side-pulse" aria-label="Memory tiers">
        <p className="nav-label">MEMORY PULSE</p>
        {[{ label: 'Working buffer', value: `${state?.working_count ?? 0}/${state?.working_capacity ?? 8}`, ratio: (state?.working_count ?? 0) / Math.max(state?.working_capacity ?? 8, 1), tone: 'mint' }, { label: 'Episodic log', value: `${state?.event_count ?? 0}`, ratio: Math.min(1, (state?.event_count ?? 0) / 24), tone: 'sky' }, { label: 'Active facts', value: `${state?.active_edges ?? 0}`, ratio: (state?.active_edges ?? 0) / Math.max((state?.active_edges ?? 0) + (state?.superseded_edges ?? 0), 1), tone: 'violet' }].map(t => <div className={`pulse-row tone-${t.tone}`} key={t.label}><span>{t.label}<b>{t.value}</b></span><i><em style={{ width: `${Math.max(6, t.ratio * 100)}%` }}/></i></div>)}
      </div>
      <div className="sidebar-bottom"><div className="local-card"><span className="local-icon"><ShieldCheck size={17}/></span><strong>Context that connects agents.</strong><p>Meko context layer.<br/>Durable local fallback.</p><span className="tag violet">Private → Shared</span></div><a className="nav-item secondary" href="/docs" target="_blank" rel="noreferrer"><Terminal size={16}/>API reference<ArrowUpRight size={13}/></a><div className="sidebar-footer"><span className="mini-logo">MG</span><span>ContextCon 2027<small>Remember Everything</small></span><span className="version">v1.2</span></div></div>
    </aside>
    <main className="main-content">
      <header className="topbar"><div className="breadcrumb">Workspace <span>/</span> <b>{heading.crumb}</b></div><div className="topbar-right"><span className="chip mono"><Clock3 size={12}/>bi-temporal · valid + recorded</span><div className={`connection ${connected ? 'is-on' : 'is-off'}`}><i className="dot"/>{connected ? 'Local engine connected' : 'Connecting to engine'}</div><a className="chip mono" href="/docs" target="_blank" rel="noreferrer">REST + MCP<ArrowUpRight size={11}/></a></div></header>
      <div className="page-content">
        <div className="page-heading"><div><span className="eyebrow"><i className="dot"/>PERSISTENT INTELLIGENCE, BY DESIGN</span><h1>{heading.lead}<span className="gradient-text">{heading.accent}</span></h1><p>{heading.copy}</p></div><button className="button primary hero-cta" disabled={busy || !connected} onClick={seed}><Sparkles size={15}/>{busy ? 'Working…' : 'Load demo scenario'}<ArrowRight size={14}/></button></div>
        {error && <div role="alert" className="error-banner"><span>Request failed: {error}. Check the local API and try again.</span><button onClick={() => { setError(''); void refresh() }}>Retry</button><button aria-label="Dismiss error" onClick={() => setError('')}><X size={15}/></button></div>}
        {notice && <div role="status" className="notice"><Check size={15}/>{notice}</div>}
        <div className="stats-grid"><Stat label="Episodic memories" value={state?.event_count ?? '—'} detail={`${sessions} sessions connected`} icon={Database} tone="mint"/><Stat label="Active graph facts" value={state?.active_edges ?? '—'} detail={`${state?.superseded_edges ?? 0} superseded · current truth`} icon={GitBranch} tone="sky"/><Stat label="Contradictions resolved" value={audit?.resolved_count ?? '—'} detail={audit?.unresolved_count ? `${audit.unresolved_count} unresolved` : 'History preserved'} icon={ShieldCheck} tone="violet"/><Stat label="Recall latency · p95" value={latest ? `${latest.latency_p95_ms.toFixed(1)}` : '—'} detail={latest ? 'ms · synthetic fixture' : 'Run a benchmark to measure'} icon={Zap} tone="amber"/></div>
        {tab === 'workbench' && <>
          <div className="workbench-grid"><section className="panel chat-panel">
            <div className="panel-heading"><div><span className="section-kicker">ONE QUESTION. TWO EXPERIENCES.</span><h2>Agent comparison</h2></div><div className="heading-actions"><span className="chip mono" title={session}>{session.replace('session-', '#').slice(0, 9)}</span><button className="text-button" disabled={busy} onClick={newSession}><Plus size={14}/>New session</button></div></div>
            <div className="comparison-heading"><div className="lane-on"><span className="agent-icon"><BrainCircuit size={17}/></span><span><b>Memory ON</b><small>Connected to MnemoGraph</small></span><span className="live-pill"><i/>LIVE</span></div><div className="lane-off"><span className="agent-icon off"><MessageSquareOff size={16}/></span><span><b>Memory OFF</b><small>Current message only</small></span><span className="token-pill">{memoryTokens} vs 0 tok</span></div></div>
            <div className="chat-transcript" aria-live="polite">
              {!turns.length && <div className="chat-empty"><div className="empty-orbit"><BrainCircuit size={26}/><span/><span/></div><h3>A new session.<br/><span className="gradient-text">The same understanding.</span></h3><p>Load seven sessions of memories, then ask<br/>a question the current message can't answer.</p><button className="example-question" disabled={busy || !connected} onClick={() => { void send('Where do I live now?') }}><span>Where do I live now?</span><ArrowUpRight size={15}/></button><div className="session-note"><ShieldCheck size={12}/>Session isolation · shared persistent memory</div></div>}
              {turns.map(turn => <article className="turn" key={turn.id}>
                <div className="user-message"><span>YOU</span><p>{turn.message}</p></div>
                <div className="answer-grid">
                  <div className="answer on"><span className="answer-label"><BrainCircuit size={12}/>MNEMOGRAPH<em>{turn.result.memory_on.context_tokens} ctx tokens</em></span><p>{turn.result.memory_on.answer}</p>{turn.result.memory_on.citations.length > 0 && <details><summary>{turn.result.memory_on.citations.length} memory sources · {turn.result.memory_on.context_tokens} tokens</summary>{turn.result.memory_on.citations.map(c => <div className="citation" key={c.id}><b>{c.text}</b><div className="citation-scores"><ScoreBar label="BM25" value={c.scores.bm25}/><ScoreBar label="cos" value={c.scores.cosine}/><ScoreBar label="graph" value={c.scores.graph}/></div><small title={c.event_id}>Source {c.event_id.slice(0, 8)}</small></div>)}</details>}</div>
                  <div className="answer off"><span className="answer-label"><MessageSquareOff size={12}/>STATELESS AGENT</span><p>{turn.result.memory_off.answer}</p><small>0 memory tokens</small></div>
                </div>
                <div className="turn-latency"><Activity size={11}/>{turn.result.latency_ms.toFixed(1)} ms · offline grounded adapter</div>
              </article>)}
              {busy && <div className="thinking"><LoaderCircle size={14} className="spin"/>Connecting the dots…</div>}<div ref={chatEnd}/>
            </div>
            <form className="chat-composer" onSubmit={e => { e.preventDefault(); void send(message) }}><div className="composer-input"><Sparkles size={15} className="composer-spark"/><input aria-label="Message both agents" placeholder="Ask a question, or share something to remember…" value={message} maxLength={4000} onChange={e => setMessage(e.target.value)} disabled={!connected}/><button aria-label="Send to both agents" disabled={busy || !message.trim() || !connected} type="submit"><Send size={15}/></button></div><div className="composer-foot"><label className="check-label"><input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)}/>Remember statements</label><span>Same prompt. Different context.</span></div></form>
          </section><KnowledgeGraph data={graph} showHistory={showHistory} onHistoryChange={setShowHistory}/></div>
          <MekoPanel/>
          <div className="lower-grid"><Benchmarks runs={runs} running={running} run={() => { void runBenchmark() }}/><section className="panel continuity-panel"><div className="panel-heading"><div><span className="section-kicker">BUILT TO CHANGE ITS MIND</span><h2>Updates, without amnesia.</h2></div><span className="heading-icon amber"><GitBranch size={16}/></span></div>{audit?.contradictions.length ? <div className="changes-list">{audit.contradictions.slice(-4).reverse().map((c, i) => <div className="change-row" key={`${c.subject}-${c.predicate}-${i}`}><span className="change-check"><Check size={12}/></span><div><span>{c.subject} <b>{c.predicate.replaceAll('_', ' ')}</b></span><p><del>{c.previous}</del><ArrowRight size={12}/><strong>{c.replacement}</strong></p></div><span className="change-date">{date(c.valid_to)}</span></div>)}</div> : <div className="empty-changes"><GitBranch size={22}/><p>When a fact changes, the old version becomes history. Its source stays traceable.</p></div>}<button className="panel-link" onClick={() => setTab('explorer')}>Explore the memory timeline<ArrowRight size={14}/></button></section></div>
          <div className="architecture-note"><span><Layers3 size={15}/>Three tiers. One continuous context.</span><div><b>Working buffer</b><ArrowRight size={12}/><b>Episodic event log</b><ArrowRight size={12}/><b>Temporal knowledge graph</b><ArrowRight size={12}/><b className="violet">Meko Shared Datapack</b></div><button onClick={() => setTab('explorer')} aria-label="Explore the three memory tiers"><ArrowUpRight size={16}/></button></div>
        </>}
        {tab === 'explorer' && <MemoryExplorer key={namespace} state={state} namespace={namespace} graph={graph} busy={busy} showHistory={showHistory} setShowHistory={setShowHistory} consolidate={() => { void consolidate() }} refresh={refresh} reportError={setError} setNotice={setNotice}/>}
        {tab === 'benchmarks' && <Benchmarks runs={runs} running={running} run={() => { void runBenchmark() }} expanded/>}
        <footer className="page-footer"><span><Network size={13}/>MnemoGraph <span className="muted">/</span> Remember what matters. Know what changed.</span><span>Built for ContextCon · Jan 17, 2027</span></footer>
      </div>
    </main>
  </div>
}

function MemoryExplorer({ state, namespace, graph, busy, showHistory, setShowHistory, consolidate, refresh, reportError, setNotice }: { state: State | null; namespace: string; graph: GraphData; busy: boolean; showHistory: boolean; setShowHistory: (v: boolean) => void; consolidate: () => void; refresh: () => Promise<void>; reportError: (s: string) => void; setNotice: (s: string) => void }) {
  const [query, setQuery] = useState('')
  const [asOf, setAsOf] = useState('')
  const [knownAt, setKnownAt] = useState('')
  const [historical, setHistorical] = useState<GraphData | null>(null)
  const [recalled, setRecalled] = useState<RecallResult | null>(null)
  const [searching, setSearching] = useState(false)
  const [confirm, setConfirm] = useState<string | null>(null)
  const [detail, setDetail] = useState<MemoryEvent | null>(null)
  const [filter, setFilter] = useState('')
  const [adding, setAdding] = useState(false)
  const [content, setContent] = useState('')
  const [subject, setSubject] = useState('You')
  const [predicate, setPredicate] = useState('lives_in')
  const [object, setObject] = useState('')
  const [staged, setStaged] = useState(false)
  useEffect(() => { setHistorical(null); setRecalled(null); setDetail(null); setConfirm(null) }, [namespace])
  const times = { ...(asOf ? { as_of: new Date(asOf).toISOString() } : {}), ...(knownAt ? { known_at: new Date(knownAt).toISOString() } : {}) }
  async function search() {
    setSearching(true)
    try { const params = new URLSearchParams({ namespace, ...times }); const [result, snapshot] = await Promise.all([api<RecallResult>('/api/recall', { namespace, query, ...times }), api<GraphData>(`/api/graph?${params}`)]); setRecalled(result); setHistorical(asOf || knownAt ? snapshot : null) } catch (err) { reportError((err as Error).message) } finally { setSearching(false) }
  }
  async function forget(id: string) {
    setSearching(true)
    try { await api('/api/forget', { namespace, event_id: id }); setConfirm(null); setDetail(null); setHistorical(null); setRecalled(null); await refresh(); setNotice('Source and derived memories forgotten. Affected graph history was rebuilt.') } catch (err) { reportError((err as Error).message) } finally { setSearching(false) }
  }
  async function save() {
    setSearching(true)
    try { await api('/api/remember', { namespace, content, auto_consolidate: !staged, ...(object.trim() ? { facts: [{ subject, predicate, object }] } : {}) }); setContent(''); setObject(''); setAdding(false); setHistorical(null); await refresh(); setNotice(staged ? 'Event staged. Consolidate it to create graph facts.' : 'Memory saved and consolidated.') } catch (err) { reportError((err as Error).message) } finally { setSearching(false) }
  }
  const timeTravel = Boolean(asOf || knownAt)
  return <div className="explorer-content">
    <div className="tier-grid">{[{ icon: BrainCircuit, number: '01', name: 'Working buffer', count: `${state?.working_count ?? 0} / ${state?.working_capacity ?? 8}`, note: 'Bounded recent context. Older events persist.', tone: 'mint' }, { icon: BookOpen, number: '02', name: 'Episodic event log', count: `${state?.event_count ?? 0} events`, note: `${state?.pending_count ?? 0} pending consolidation · source preserved`, tone: 'sky' }, { icon: Network, number: '03', name: 'Temporal knowledge', count: `${state?.active_edges ?? 0} active`, note: 'Valid time + recorded time. Full provenance.', tone: 'violet' }].map(({ icon: Icon, ...tier }) => <div className={`tier-card tone-${tier.tone}`} key={tier.number}><span className="tier-number">{tier.number}</span><span className="tier-icon"><Icon size={19}/></span><h3>{tier.name}</h3><strong>{tier.count}</strong><p>{tier.note}</p></div>)}</div>
    <section className="panel recall-panel"><div className="panel-heading"><div><span className="section-kicker">TRAVEL THROUGH CONTEXT</span><h2>Hybrid recall</h2></div><span className="tag">BM25 + TF-IDF + time + graph</span></div><form onSubmit={e => { e.preventDefault(); void search() }}><div className="search-input"><Search size={17}/><input aria-label="Search persistent memories" value={query} onChange={e => setQuery(e.target.value)} placeholder="Search a fact, an event, or a connected idea…" required maxLength={2000}/><button className="button primary" disabled={searching} type="submit">{searching ? 'Searching…' : 'Recall'}<ArrowRight size={13}/></button></div><div className={`time-controls ${timeTravel ? 'is-travelling' : ''}`}><span className="time-label"><Clock3 size={13}/>{timeTravel ? 'Time travel active' : 'Present'}</span><label>Valid at <input aria-label="Fact valid at" type="datetime-local" value={asOf} onChange={e => setAsOf(e.target.value)}/></label><label>Known at <input aria-label="System knew at" type="datetime-local" value={knownAt} onChange={e => setKnownAt(e.target.value)}/></label><button type="button" className="text-button" onClick={() => { setAsOf(''); setKnownAt(''); setHistorical(null) }}>Return to present</button></div></form>{recalled && <div className="recall-results"><span className="section-kicker">{recalled.results.length} RESULTS · {recalled.latency_ms.toFixed(2)} MS · {recalled.context_tokens} CONTEXT TOKENS</span>{recalled.results.length ? recalled.results.map((r, i) => <div className="recall-result" key={r.id}><span className="rank">{String(i + 1).padStart(2, '0')}</span><div><div className="recall-top"><span className="tag green">{r.tier}</span><span className="combined">combined {r.score.toFixed(3)}</span></div><strong>{r.text}</strong><div className="score-bars">{Object.entries(r.scores).map(([label, value]) => <div key={label}><span>{label}</span><i style={{ width: `${Math.min(1, value) * 100}%` }}/><b>{value.toFixed(3)}</b></div>)}</div><small>Source {r.event_id}</small></div></div>) : <p className="muted">No relevant memories at the selected times.</p>}</div>}</section>
    {historical && <div className="notice snapshot"><CircleHelp size={15}/>Historical snapshot · valid {new Date(historical.as_of).toLocaleString()} · known {new Date(historical.known_at).toLocaleString()}</div>}
    <KnowledgeGraph data={historical ?? graph} showHistory={showHistory} onHistoryChange={setShowHistory} snapshot={!!historical}/>
    <section className="panel events-panel"><div className="panel-heading"><div><span className="section-kicker">THE SOURCE OF EVERY FACT</span><h2>Episodic event log</h2></div><div className="heading-actions"><button className="text-button" disabled={busy} onClick={consolidate}><RefreshCw size={13}/>Consolidate</button><button className="button small" onClick={() => setAdding(a => !a)}><Plus size={13}/>Add memory</button></div></div>
      {adding && <form className="memory-form" onSubmit={e => { e.preventDefault(); void save() }}><label>Event content<textarea aria-label="Memory content" value={content} onChange={e => setContent(e.target.value)} required maxLength={20000} placeholder="What happened? Share an event or a fact."/></label><div className="fact-form"><label>Subject<input value={subject} onChange={e => setSubject(e.target.value)} required/></label><label>Relation<input value={predicate} onChange={e => setPredicate(e.target.value)} required/></label><label>Value (optional)<input value={object} onChange={e => setObject(e.target.value)} placeholder="Leave blank for text extraction"/></label></div><div className="form-foot"><label className="check-label"><input type="checkbox" checked={staged} onChange={e => setStaged(e.target.checked)}/>Stage without consolidation</label><button className="button primary" disabled={searching} type="submit"><ArrowDownToLine size={14}/>Save memory</button></div></form>}
      <div className="event-filter"><Search size={15}/><input aria-label="Filter event log" placeholder="Filter source events…" value={filter} onChange={e => setFilter(e.target.value)}/><span>{state?.event_count ?? 0} total · newest 100</span></div>
      <div className="table-scroll"><table><thead><tr><th>Event / source</th><th>Session</th><th>Occurred</th><th>Tier</th><th><span className="sr-only">Actions</span></th></tr></thead><tbody>{state?.events.filter(e => `${e.content} ${e.session_id}`.toLowerCase().includes(filter.toLowerCase())).map(event => <tr key={event.id}><td><button className="event-content" onClick={() => setDetail(event)}>{event.content}<small>{event.id.slice(0, 8)}</small></button></td><td><span className="session-chip">{event.session_id}</span></td><td className="mono">{date(event.occurred_at)}</td><td><span className={`tag ${event.consolidated ? 'green' : 'amber'}`}>{event.consolidated ? 'consolidated' : 'pending'}</span>{!!event.in_working && <small className="buffer-note">in working buffer</small>}</td><td>{confirm === event.id ? <div className="confirm-forget"><span>Forget source + graph history?</span><button disabled={searching} onClick={() => { void forget(event.id) }}>Forget</button><button aria-label="Cancel forgetting" onClick={() => setConfirm(null)}><X size={13}/></button></div> : <button className="icon-button" aria-label={`Forget memory ${event.id.slice(0, 8)}`} onClick={() => setConfirm(event.id)}><Trash2 size={15}/></button>}</td></tr>)}</tbody></table>{!state?.events.length && <p className="table-empty">No memories yet. Add an event or load the demo scenario.</p>}</div>
    </section>{detail && <div className="modal-backdrop" onClick={() => setDetail(null)}><section className="event-modal" role="dialog" aria-modal="true" aria-labelledby="event-title" onClick={e => e.stopPropagation()}><button className="modal-close" autoFocus aria-label="Close event details" onClick={() => setDetail(null)}><X size={18}/></button><span className="section-kicker">EPISODIC SOURCE</span><h2 id="event-title">An immutable moment.</h2><p>{detail.content}</p><dl><dt>Source ID</dt><dd>{detail.id}</dd><dt>Session</dt><dd>{detail.session_id}</dd><dt>Occurred at (valid time)</dt><dd>{new Date(detail.occurred_at).toLocaleString()}</dd><dt>Recorded at (system time)</dt><dd>{new Date(detail.recorded_at).toLocaleString()}</dd><dt>Status</dt><dd>{detail.consolidated ? 'Consolidated into long-term memory' : 'Awaiting consolidation'}</dd></dl><button className="button" onClick={() => setDetail(null)}>Close details</button></section></div>}
  </div>
}
