import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowRight, BadgeCheck, CloudOff, Database, Eye, GitPullRequestArrow, KeyRound, LoaderCircle, Lock, RefreshCw, Search, Share2, UsersRound, Waypoints } from 'lucide-react'
import { api } from './api'
import type { MemoryEvent, RecallResult } from './types'

type Status = { live: boolean; mode: string; base_url: string; token_configured: boolean; last_error: string; pending_memories: number; pending_promotions: number; pending_traces: number; pending_retractions: number; datapacks: { scope: string; remote_id: string }[]; promotions: { id: string; reviewer: string; verification: string }[] }
type Trace = { id: string; operation: string; summary: string; details: unknown; created_at: string; conversation_id: string | null }
const OP_TONE: Record<string, string> = { remember: 'mint', recall: 'sky', promote: 'violet', consolidate: 'teal', forget: 'rose', sync: 'amber' }
const short = (id: string) => id.length > 18 ? `${id.slice(0, 8)}…${id.slice(-6)}` : id

export default function MekoPanel() {
  const [agent, setAgent] = useState('agent-a')
  const [reviewer, setReviewer] = useState('agent-b')
  const [status, setStatus] = useState<Status | null>(null)
  const [events, setEvents] = useState<MemoryEvent[]>([])
  const [traces, setTraces] = useState<Trace[]>([])
  const [selected, setSelected] = useState('')
  const [content, setContent] = useState('Project Aurora is hosted in Helsinki.')
  const [verification, setVerification] = useState('Checked the project deployment record.')
  const [verified, setVerified] = useState(false)
  const [query, setQuery] = useState('Project Aurora')
  const [shared, setShared] = useState<RecallResult | null>(null)
  const [remote, setRemote] = useState<unknown>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const activeAgent = useRef(agent)
  activeAgent.current = agent
  const refresh = useCallback(async () => {
    const [next, state, audit] = await Promise.all([
      api<Status>(`/api/meko/status?namespace=${agent}`),
      api<{ events: MemoryEvent[] }>(`/api/state?namespace=${agent}`),
      api<{ traces: Trace[] }>(`/api/meko/traces?namespace=${agent}`),
    ])
    if (activeAgent.current !== agent) return
    setStatus(next); setEvents(state.events); setTraces(audit.traces)
  }, [agent])
  useEffect(() => {
    setSelected(''); setStatus(null); setEvents([]); setTraces([]); setShared(null); setRemote(null); setVerified(false)
    void refresh().catch(e => setError((e as Error).message))
  }, [refresh])
  async function act(action: () => Promise<unknown>) {
    setBusy(true); setError('')
    try { await action(); await refresh() } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  const privatePack = status?.datapacks.find(p => p.scope !== 'meko-shared')
  const sharedPack = status?.datapacks.find(p => p.scope === 'meko-shared')
  const source = events.find(e => e.id === selected)
  const canPromote = !!selected && verified && reviewer !== agent && !!verification.trim()
  const step = shared ? 3 : (status?.promotions.length ?? 0) > 0 ? 2 : selected ? 1 : 0
  const pending = [{ label: 'memories', value: status?.pending_memories ?? 0 }, { label: 'promotions', value: status?.pending_promotions ?? 0 }, { label: 'traces', value: status?.pending_traces ?? 0 }, { label: 'retractions', value: status?.pending_retractions ?? 0 }]

  return <section className="panel meko-panel" aria-labelledby="meko-title">
    <div className="panel-heading"><div className="meko-title"><span className="meko-logo" aria-hidden="true"><Waypoints size={18}/></span><div><span className="section-kicker">COLLABORATING AGENTS · GOVERNED CONTEXT</span><h2 id="meko-title">Shared Memory &amp; Meko Context Layer</h2></div></div><span role="status" className={`tag mode-tag ${status?.live ? 'green' : 'amber'}`}><i className="dot"/>{status?.mode ?? 'Checking context layer'}</span></div>
    <div className="meko-body">
      <p className="meko-intro">Meko stores durable memories, conversations and collective knowledge. MnemoGraph applies bi-temporal contradiction resolution to its local projection. Only explicitly reviewed memories enter the Shared Datapack.</p>
      <div className="meko-status">
        <div className="meko-endpoint">{status?.live ? <Share2 size={15}/> : <CloudOff size={15}/>}<code>{status?.base_url ?? '—'}</code><span className={`chip ${status?.token_configured ? 'chip-on' : ''}`}><KeyRound size={11}/>{status?.token_configured ? 'token configured' : 'no token'}</span></div>
        <div className="meko-pending" aria-label="Pending sync work">{pending.map(p => <span key={p.label} className={p.value ? 'has-value' : ''}><b>{p.value}</b>{p.label}</span>)}</div>
        <button className="button" disabled={busy} onClick={() => void act(() => api('/api/meko/sync', { namespace: agent }))}>{busy ? <LoaderCircle size={13} className="spin"/> : <RefreshCw size={13}/>}Connect / sync Meko</button>
      </div>
      <p className="meko-sub">{status?.pending_memories ?? 0} memories awaiting sync · {status?.promotions.length ?? 0} explicit promotions · offline work replays on reconnect</p>
      {status?.last_error && <p className="meko-warning"><CloudOff size={13}/>{status.last_error}</p>}
      {error && <p role="alert" className="error-banner">{error}</p>}
      <ol className="meko-progress" aria-label="Promotion progress">{['Capture private', 'Select source', 'Verify & promote', 'Shared recall'].map((label, i) => <li key={label} className={i <= step ? 'done' : ''}><i>{i + 1}</i>{label}</li>)}</ol>
      <div className="meko-columns">
        <form className="meko-step step-private" onSubmit={e => { e.preventDefault(); void act(async () => { const saved = await api<{ event_id: string }>('/api/remember', { namespace: agent, session_id: 'collaboration', content }); setSelected(saved.event_id) }) }}>
          <div className="step-head"><span className="step-icon"><Lock size={15}/></span><div><h3>1. Private agent memory</h3><small>Private Datapack · isolated per agent</small></div></div>
          <label>Source agent<select aria-label="Source agent" disabled={busy} value={agent} onChange={e => { setAgent(e.target.value); setReviewer(e.target.value === 'agent-a' ? 'agent-b' : 'agent-a') }}><option>agent-a</option><option>agent-b</option></select></label>
          <label>Private memory<textarea required maxLength={20000} value={content} onChange={e => setContent(e.target.value)}/></label>
          <button className="button" disabled={busy || !content.trim()}><Database size={13}/>Save private memory</button>
          <label>Memory to review<select aria-label="Memory to promote" disabled={busy} value={selected} onChange={e => { setSelected(e.target.value); setVerified(false) }}><option value="">Select a private source</option>{events.map(e => <option key={e.id} value={e.id}>{e.content.slice(0, 100)}</option>)}</select></label>
          <div className="pack-id">{privatePack ? <><span>Private Datapack</span><code title={privatePack.remote_id}>{short(privatePack.remote_id)}</code></> : <><span>Private Datapack</span><code>local · {events.length} events</code></>}</div>
        </form>
        <span className="step-arrow" aria-hidden="true"><ArrowRight size={16}/></span>
        <form className="meko-step step-verify" onSubmit={e => { e.preventDefault(); void act(async () => { await api('/api/meko/promote', { namespace: agent, event_id: selected, reviewer, verification, verified }); setVerified(false) }) }}>
          <div className="step-head"><span className="step-icon"><BadgeCheck size={15}/></span><div><h3>2. Verify → Shared Datapack</h3><small>Human-in-the-loop governance</small></div></div>
          {source ? <blockquote className="source-preview"><span>Source · {source.id.slice(0, 8)}</span>{source.content}</blockquote> : <p className="source-empty">Select a private source to review.</p>}
          <label>Reviewing agent<select aria-label="Reviewing agent" disabled={busy} value={reviewer} onChange={e => setReviewer(e.target.value)}><option>agent-a</option><option>agent-b</option></select></label>
          <label>Verification evidence<textarea required maxLength={2000} value={verification} onChange={e => { setVerification(e.target.value); setVerified(false) }}/></label>
          <label className="meko-check"><input type="checkbox" checked={verified} onChange={e => setVerified(e.target.checked)}/>I verified this source as current shared knowledge.</label>
          <button className={`button primary promote ${canPromote ? 'is-ready' : ''}`} disabled={busy || !canPromote}><GitPullRequestArrow size={14}/>Promote Private → Shared</button>
          {reviewer === agent && <p className="meko-hint">The reviewing agent must differ from the source agent.</p>}
          <p className="meko-hint">{status?.promotions.length ?? 0} explicit promotions by this agent. Offline promotions persist and replay when Meko reconnects.</p>
        </form>
        <span className="step-arrow" aria-hidden="true"><ArrowRight size={16}/></span>
        <form className="meko-step step-shared" onSubmit={e => { e.preventDefault(); void act(async () => setShared(await api<RecallResult>('/api/meko/shared-recall', { namespace: reviewer, query }))) }}>
          <div className="step-head"><span className="step-icon"><UsersRound size={15}/></span><div><h3>3. Collaborating agent recall</h3><small>Team Shared Datapack</small></div></div>
          <p><strong className="agent-chip">{reviewer}</strong> reads the shared projection. Unpromoted private memories stay isolated.</p>
          <label>Shared context query<input required maxLength={2000} value={query} onChange={e => setQuery(e.target.value)}/></label>
          <button className="button" disabled={busy || !query.trim()}><Search size={13}/>Recall as {reviewer}</button>
          {shared && <pre className="meko-context">{shared.context || 'No promoted memory matches this query.'}</pre>}
          <div className="pack-id shared">{sharedPack ? <><span>Shared Datapack</span><code title={sharedPack.remote_id}>{short(sharedPack.remote_id)}</code></> : <><span>Shared Datapack</span><code>{status?.live ? 'discovering…' : 'local emulated'}</code></>}</div>
        </form>
      </div>
      <div className="meko-traces"><div className="traces-head"><div><h3>Decision Traces</h3><p>Recorded policy decisions and cited source IDs; synced turns link to Meko conversations with native call traces.</p></div><button className="text-button" disabled={busy} onClick={() => void act(async () => setRemote(await api(`/api/meko/conversations?namespace=${agent}`)))}><Eye size={13}/>View Meko conversations</button></div>
        {remote !== null && <pre className="meko-context">{JSON.stringify(remote, null, 2)}</pre>}
        {!traces.length && <p className="muted">Save, recall or promote a memory to create a decision trace.</p>}
        <div className="trace-list">{traces.slice(0, 20).map(t => <details key={t.id} className={`trace tone-${OP_TONE[t.operation] ?? 'sky'}`}><summary><i className="trace-dot"/><b>{t.operation}</b><span className="trace-summary">{t.summary}</span><small>{new Date(t.created_at).toLocaleString()} · <em className={t.conversation_id ? 'synced' : ''}>{t.conversation_id ? 'Synced to Meko' : 'Local / pending'}</em></small></summary><pre>{JSON.stringify(t.details, null, 2)}</pre>{t.conversation_id && <button className="text-button" disabled={busy} onClick={() => void act(async () => setRemote(await api(`/api/meko/conversations?namespace=${agent}&conversation_id=${encodeURIComponent(t.conversation_id!)}`)))}>View native Meko decision trace</button>}</details>)}</div>
      </div>
    </div>
  </section>
}
