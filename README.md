# MnemoGraph

**An inspectable continuity layer for agents. Remember the event. Update the fact. Keep the history.**

Built for HackerEarth **ContextCon: Remember Everything**, January 17, 2027, from [SPEC.md](SPEC.md).
Python FastAPI + **Yugabyte Meko context layer** + SQLite FTS5 temporal projection, React + TypeScript + Vite + Tailwind. Meko stores durable memories, conversations, shared knowledge and decision traces. An automatic local fallback keeps the zero-setup demo usable without a Meko server or API keys. Installing dependencies requires internet access.

## Meko Context Layer (ContextCon integration)

[Meko](https://github.com/yugabyte/meko) is the context layer. The implementation in [backend/meko_adapter.py](backend/meko_adapter.py) follows the supplied [Meko README](docs/meko_readme.md) and the upstream [REST/MCP API specification](https://github.com/yugabyte/meko/blob/main/src/meko/docs/api.md), saved locally as [meko_api_reference.md](docs/meko_api_reference.md). It makes real HTTP requests, rather than emulating Meko routes on the MnemoGraph server. The workbench labels the fallback **Local Emulated Datapack**; that mode alone is not evidence of a live Meko integration for judging.

### Install and start Meko

Run these upstream commands on **Linux x64/arm64 or Apple Silicon macOS 14+**. The supplied Meko README says native Windows and Intel Macs are unsupported. On Windows, run Meko in a compatible Linux environment (such as WSL2) and set MnemoGraph's URL to an address reachable from Windows.

```sh
curl -fsSL https://mekodata.ai/install.sh | sh
meko start
meko status
meko ui
```

The first start downloads the embedding model (23 MB). Wait until `meko status` reports the context engine ready; early calls can return `CONTEXT_ENGINE_NOT_READY`. These are also the exact upstream source-build commands after cloning the repository:

```sh
git clone https://github.com/yugabyte/meko.git
cd meko/src/meko
make build context_engine web_ui
./bin/meko start
```

Source-build prerequisites: Go 1.26, a C compiler, and Node 22.13+. To connect MnemoGraph after installing the application dependencies below, run it from the application root:

```sh
export MEKO_BASE_URL=http://127.0.0.1:7777
export MEKO_TOKEN="$(meko token)"
# Optional: UUID of an existing team Shared Datapack; otherwise one is discovered/created.
# export MEKO_DATAPACK_ID=your-existing-datapack-uuid
.venv/bin/python run.py --demo
```

**Port distinction:** this adapter defaults to the requested `http://127.0.0.1:7778`. The supplied Meko README's `meko start` listens on **7777**. Set `MEKO_BASE_URL=http://127.0.0.1:7777` for the upstream installation; no unverified Meko port flag is required. `MEKO_BASE_URL` accepts the server root or a root ending in `/api/v1`. Requests send `Authorization: Bearer <MEKO_TOKEN>` to both REST and MCP. The token is never sent to the browser or stored in SQLite.

For a Windows MnemoGraph process with Meko already running in Linux, set these in the same PowerShell terminal before starting the app. Obtain the client token using `meko token` in Meko's Linux terminal:

```powershell
$env:MEKO_BASE_URL = 'http://127.0.0.1:7777'
$env:MEKO_TOKEN = Read-Host 'Paste the output of meko token'
# Optional existing Shared Datapack UUID:
# $env:MEKO_DATAPACK_ID = 'your-existing-datapack-uuid'
.\.venv\Scripts\python.exe run.py --demo
```

For Meko Cloud, the documented upstream path is `meko cloud-link` (browser sign-in or an API key), then keep MnemoGraph pointed at the local Meko gateway. The gateway forwards datapack operations to Cloud. Creating Cloud datapacks can require the gateway's owner/admin credential; using an existing datapack avoids creating the shared one, while private packs still need provision permission. A directly hosted endpoint can be selected with `MEKO_BASE_URL` when it exposes the same documented REST/MCP contract; bare Cloud REST endpoints are not assumed to implement local-only memory/search routes.

```sh
meko cloud-link
meko status
curl -s http://127.0.0.1:7777/api/v1/datapacks -H "Authorization: Bearer $(meko token)"
```

### Private → verified → Shared, across agents

In **Shared Memory & Meko Context Layer**:

1. Select **agent-a**, save a private memory, and select its source. Each agent namespace gets its own Meko Private Datapack. Private facts are never automatically copied into the team pack.
2. Choose **agent-b** as the reviewing agent, enter verification evidence, and explicitly check the verification box. Historical, scheduled, expired or unconsolidated facts cannot be promoted as current knowledge.
3. Click **Promote Private → Shared**. The adapter preserves the private source, creates a provenance-bearing memory in a separate team Shared Datapack, then calls Meko's real `POST /api/v1/promote-memories`. This native operation moves the copied learning into that datapack's collective knowledge. Meko's promotion endpoint itself operates within one datapack; the explicit cross-datapack copy is MnemoGraph's governed workflow.
4. **Recall as agent-b** retrieves the promoted shared projection while agent-b's normal private recall remains isolated. A second MnemoGraph instance using the same Meko endpoint/shared datapack can sync and recall the same promoted knowledge. Open **Decision Traces**, expand a decision, and use **View native Meko decision trace** after sync to inspect its conversation turns and native call audit.

The reviewer identity and explicit verification are application-level attestations, not cryptographic proof or automatic fact checking. Local datapacks/namespaces provide logical separation; the local app is not an authenticated multi-tenant service. Use Meko Cloud's access controls and an application auth layer for a hosted deployment.

### What MnemoGraph adds on top of Meko

Meko supplies datapacks, verbatim durable memories, semantic context search, conversations, collective knowledge and native call logs. MnemoGraph stores a versioned event envelope (`mnemograph.event.v1`) in each Meko memory, including source ID, content, structured facts, occurrence/recording times and promotion provenance. It pulls paginated private memories and promoted shared memories into SQLite and applies its existing **valid-time + recorded-time** contradiction resolver before returning context. Meko search is called in live mode, but raw old semantic matches cannot bypass temporal filtering. Unknown foreign documents are not guessed into structured facts.

SQLite is the local temporal projection and offline outbox. Locally staged events remain staged until consolidation; a new remote projection consolidates the immutable declared source facts. On import, source recording time is retained as provenance, while local recorded time means when this instance learned the source. It does not pretend a new replica knew a fact before syncing it. Events replay in source learned order, preserving equal-effective-time correction ordering.

Remember, recall, consolidation, promotion and forgetting produce inspectable policy decisions. Meko has no standalone decision-trace POST route: the adapter uses the documented `conversation_create` and `conversation_add_message` tools at `/mcp`, storing `input`, `output`, concise decision rationale, `plan`, provenance `metadata` and a stable idempotent `seed`. Meko's REST conversation thread exposes these turns with its own `calls`/timing steps. The rationale is an application policy explanation, not hidden model reasoning. The existing five MnemoGraph MCP tools remain compatible; HTTP MCP, stdio, chat and REST all use the adapter.

With no configuration the app immediately uses **Local Emulated Datapack**. Configured operations attempt sync automatically; **Connect / sync Meko** explicitly retries and also supports a tokenless Meko instance configured with upstream `auth=none`. Connection failures, timeouts, invalid responses, 401s and a not-ready context engine keep local operations working. Failed automatic connections have a 15-second retry cooldown. Offline events, promotions, traces and memory retractions survive restart and replay on sync. Promotion and conversation replay are idempotent; incomplete native promotion is retried and confirmed against promoted memories after a lost response. Remote deletions reconcile imported projections only after a complete successful paginated read. Explicit forget retracts private/shared memory copies; already stored conversation/audit records remain audit history, not a promise of forensic erasure.

Sync is scoped to the selected agent plus the team pack; trigger sync for each agent with pending private work. It is synchronous with a two-second timeout per HTTP request; large backlogs can take multiple requests. A live badge records the last successful sync/search state and can change after the next connection attempt. The UI's pending counts and local decision records remain available offline. No live Meko process was required for the automated HTTP-mocked contract tests; use the live judging steps in [DEMO_SCRIPT.md](DEMO_SCRIPT.md) to demonstrate a real server.

![MnemoGraph workbench](output/playwright/workbench-desktop.png)

![Shared memory workbench with offline fallback explicitly labeled](output/playwright/meko-workbench-desktop.png)

## Run the complete application

Requirements: **Python 3.10+**, **Node.js 20.19+ or 22.12+**, npm, and Python's SQLite built with FTS5 (standard CPython distributions include it). All commands run from this workspace. No administrator shell is needed.

Windows PowerShell:

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock.txt
```

```powershell
npm --prefix frontend ci
```

```powershell
npm --prefix frontend run build
```

```powershell
.\.venv\Scripts\python.exe run.py --demo
```

Open **http://127.0.0.1:8765**. The single FastAPI process serves the built workbench, REST API, and MCP endpoint. `--demo` seeds seven sessions only if the `demo` namespace is empty. Stop with Ctrl+C. Restarting preserves SQLite memories.

macOS / Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.lock.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python run.py --demo
```

`backend/requirements.txt` lists direct compatible dependency ranges; `backend/requirements.lock.txt` records the tested environment. `frontend/package-lock.json` locks JavaScript dependencies. `httpx2` supports current Starlette TestClient; `httpx` retains compatibility with older FastAPI installations.

For a fresh demo without altering any existing database:

```powershell
.\.venv\Scripts\python.exe run.py --demo --port 8766 --db backend/data/fresh-demo.db
```

For hot reload, use two terminals:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8765 --reload
```

```powershell
npm --prefix frontend run dev
```

Then open http://127.0.0.1:5173. Vite proxies API, MCP, and API documentation requests to port 8765. Override with `frontend/.env` using [frontend/.env.example](frontend/.env.example). Direct uvicorn uses `MNEMOGRAPH_DB` if set; `run.py --db` selects an explicit file. Runtime storage defaults to `backend/data/mnemo.db`. No project files are written outside the workspace.

## What the workbench demonstrates

- **Agent comparison:** the same input goes to Memory ON and Memory OFF. Start a new session and ask “Where do I live now?” ON retrieves Kyoto from prior sessions; OFF only has the current message. Expand source citations to inspect ranking components. “Remember statements” controls ingestion; questions are not stored as facts.
- **Knowledge graph:** deterministic force layout, draggable nodes, zoom/reset, keyboard-selectable relations, active edges and dashed superseded edges. Select a relation for its valid interval, recorded interval and source ID. Hide history to show the current snapshot.
- **Memory explorer:** all three tier counts, source events, structured fact entry, staged ingestion, consolidation, forgetting, hybrid retrieval, and separate valid-at / known-at time controls. Date controls use your browser's local time and send UTC to the API.
- **Benchmarks:** execute the isolated fixture, inspect per-question results, chart measured run history and transcript/context compression, and export raw JSON. No fabricated initial metrics: cards remain blank until a run completes. Workspace state polls every eight seconds and refreshes after mutations.

**The chat adapter is deterministic and grounded, not an LLM.** It formats retrieved facts and episodes with provenance. Both comparators can use facts explicitly present in the current message; only ON can use persisted memory. This isolates the value of the memory engine without external model variability. An external agent can consume `recall.context` through REST or MCP with its own model.

## Architecture and memory semantics

```mermaid
flowchart LR
    A[Agent / workbench] --> B[REST + MCP tools]
    B --> M[Meko adapter: Private and Shared Datapacks]
    M <--> D[Meko durable memories + conversations + collective knowledge]
    M --> W
    B --> W[Working buffer: recent 8 events]
    W --> E[Durable episodic event log]
    E --> C[Consolidation / triple extraction]
    C --> G[Bi-temporal entity-relation graph]
    E --> F[SQLite FTS5 BM25]
    G --> R[TF-IDF + recency + one-hop expansion]
    F --> R
    R --> X[Budgeted context + source citations]
    X --> A
```

### Three tiers

1. **Working buffer:** the most recent eight event references per namespace, persisted in SQLite and bounded with FIFO eviction. Eviction never deletes the durable event. `MemoryEngine(buffer_capacity=...)` configures capacity for embedded use.
2. **Episodic event log:** immutable input content, session, occurrence time, recorded time, metadata and consolidation status. Unstructured text remains searchable even when no triples can be extracted. All source events are retained until explicitly forgotten.
3. **Knowledge graph:** functional `(namespace, normalized subject, normalized predicate) → object` assertions with provenance. Every consolidation creates new graph revisions and closes prior recorded-time revisions. Previous values are retained as historical valid-time intervals.

`remember` defaults to eager consolidation so a newly corrected fact immediately becomes usable. Set `auto_consolidate=false` to stage events, then call `consolidate` to process **all pending events** in the namespace, including those evicted from the working buffer. Consolidation is idempotent. The working buffer continues to reference the recent source events after consolidation.

### Two independent clocks

| Field | Meaning |
| --- | --- |
| `occurred_at` | When the source event happened; default effective time for its facts |
| `valid_from`, `valid_to` | When a fact is true in the world |
| `recorded_from`, `recorded_to` | When the graph revision was believed by this database |
| `as_of` | Recall/graph valid-time snapshot; defaults to now |
| `known_at` | Recall/graph system-time snapshot; defaults to latest accepted revision |

All intervals are **half-open `[from, to)`**, and `null` ends are unbounded. Timestamps are normalized to UTC; naive timestamps are treated as UTC. Knowledge recorded exactly at `known_at` is included. A fact starting exactly at `as_of` is included; one ending there is excluded.

Example: Lisbon is effective December 1. On January 10 the agent learns Kyoto was effective January 1. Asking about January 5 with knowledge as of January 9 returns Lisbon; the same valid-time query with knowledge as of January 10 returns Kyoto. A January 1 valid-time update closes the prior fact at that instant; future-effective updates remain scheduled until then. Backdated arrivals rebuild the effective timeline. On equal effective timestamps, the last learned assertion wins; within one event, later declared triples win. Explicit expiration can leave a gap. A superseded value does not automatically resume after a later value expires.

Every predicate is **single-valued per subject** in this implementation. Use separate predicates or episodic text for multi-valued relations. The offline text extractor intentionally supports a small grammar: `I live in ...`, `I moved to ...`, `I work at ...`, `My favorite beverage/color/food/language is ...`, `My name is ...`, and simple named-subject variants. It does not infer arbitrary facts or resolve arbitrary prose contradictions. Supply explicit `facts` for general integrations; `facts: []` forces an episodic-only memory.

### Hybrid retrieval

For each temporal-eligible graph fact or unstructured episode:

```text
lexical = max(0, -FTS5_BM25(source)) / maximum_matching_source_score
cosine  = cosine(sparse_TFIDF(query), sparse_TFIDF(document))
decay   = exp(-ln(2) × max(age_days, 0) / half_life_days)
base    = (0.55 × lexical + 0.45 × cosine) × (0.35 + 0.65 × decay)
graph   = 0.20 × strongest_adjacent_seed_base × decay
score   = base + graph
```

- BM25 uses actual FTS5 ranking with Porter tokenization. User queries are tokenized and quoted before entering `MATCH`; SQL values are parameterized.
- Sparse TF-IDF cosine is implemented in Python's standard library with a small documented alias map (`employer → works`, `home → lives`, etc.). This is lexical semantic approximation, **not a pretrained embedding model**.
- Two top directly matching graph facts form a frozen seed set. Shared subject/object endpoints expand exactly one hop. Expanded neighbors never seed a second expansion. Zero-relevance documents receive no recency-only boost.
- Source BM25 is granted to a fact only if that fact's text also overlaps the query. Consolidated factual episodes are represented by valid graph facts so outdated raw prose cannot re-enter present-day recall.
- Ties break by text, effective timestamp and ID. A fixed corpus/query/snapshot has reproducible semantic rankings. Latency and generated IDs vary.
- Context includes only whole cited results fitting `token_budget`. Top-K results remain inspectable even if too long to fit; `context_ids` identifies what actually entered context. Token counts use reproducible word/punctuation estimates, not a proprietary LLM tokenizer.

The supplied fixture exercises **sub-50 ms in-process recall**. Corpus scans and TF-IDF computation are linear in visible content, and ranking sorts candidates; this is a small-corpus reference engine, not a guaranteed sub-50 ms service at arbitrary scale. HTTP, rendering, hardware and lock contention affect end-to-end latency.

### Forgetting and isolation

Namespaces isolate agent/workspace memories; sessions identify conversations within a namespace. Forgetting one source removes its event, working reference, FTS entries, assertions, and **all recorded-time graph revisions for affected subject/relation pairs**, then rebuilds surviving assertions. This prevents a historical snapshot or successor link from retaining the forgotten source. The affected recorded-time history is intentionally discarded, and removing a correcting source can restore the prior surviving value. Other pairs and namespaces remain intact.

SQLite deletion is logical deletion, not forensic disk erasure. Chat text already displayed in the browser is not retroactively erased. Namespaces are logical isolation, not authentication. The app binds to loopback by default; hosted multi-user deployment would need authentication and authorization. Run one process/worker per SQLite file: locks coordinate requests inside one engine, not multiple independent graph writers.

## REST API

Interactive schemas at **http://127.0.0.1:8765/docs**, machine-readable schemas at `/openapi.json`. FastAPI's Swagger UI assets are CDN-hosted; the MnemoGraph workbench itself uses local bundled assets.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/remember` | Persist an episode, buffer reference, optional facts |
| POST | `/api/recall` | Hybrid recall with K, token budget and both clocks |
| POST | `/api/forget` | Forget exact source event ID in its namespace |
| POST | `/api/consolidate` | Consolidate pending namespace events |
| POST | `/api/audit_contradictions` | Resolved changes and verified overlap count |
| POST | `/api/chat` | Grounded Memory ON / OFF comparison |
| GET | `/api/graph` | Nodes/edges; `namespace`, `as_of`, `known_at`, `include_history` |
| GET | `/api/state` | Tier counts and latest 100 source events |
| POST | `/api/demo` | Idempotent demo seed in an empty namespace |
| POST | `/api/benchmark` | Evaluate fixture with `k` (default 3) |
| GET | `/api/benchmarks` | Latest 30 stored measured runs |
| GET | `/api/health` | Local engine status |
| GET | `/api/meko/status?namespace=agent-a` | Live/local mode, datapacks, pending work, promotions |
| POST | `/api/meko/sync` | Push durable events/traces, pull private and promoted shared context |
| POST | `/api/meko/promote` | Explicit cross-agent verification and Private → Shared promotion |
| POST | `/api/meko/shared-recall` | Temporal recall of promoted team knowledge as a reader agent |
| GET | `/api/meko/traces?namespace=agent-a` | Persisted decision audit and synced conversation IDs |
| GET | `/api/meko/conversations?namespace=agent-a&conversation_id=...` | Native Meko conversation thread/call traces; omit ID to list |

Default namespace is `demo`. Namespace names accept letters, digits, underscore, period and hyphen, up to 80 characters. Unknown fields and invalid time intervals are rejected. Standard API errors use HTTP 422.

Structured memory request:

```json
{
  "namespace": "assistant-1",
  "session_id": "relocation",
  "content": "Maya moved to Kyoto, effective January 1.",
  "occurred_at": "2027-01-10T09:00:00Z",
  "facts": [
    {"subject": "Maya", "predicate": "lives_in", "object": "Kyoto", "valid_from": "2027-01-01T00:00:00Z"}
  ]
}
```

PowerShell recall against that namespace:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8765/api/recall -Method Post -ContentType application/json -Body '{"namespace":"assistant-1","query":"Where does Maya live?","k":3,"as_of":"2027-01-05T12:00:00Z","half_life_days":30,"token_budget":800}'
```

## MCP integration

The same five memory tools are exposed via **stateless MCP 2025-03-26 JSON-RPC**, over HTTP `/mcp` and a newline-delimited stdio adapter. Supports `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`, parameter schemas, JSON-RPC errors, batches, and notifications (HTTP 202 with no body). Initialization is not batched. HTTP uses JSON responses; optional SSE streams, server notifications, sampling, resources, prompts, OAuth, and session IDs are not implemented. GET and DELETE `/mcp` return 405. Notifications cannot execute mutating tool calls. Browser Origins are allowlisted to local default ports.

Protocol design follows the official [MCP HTTP transport](https://modelcontextprotocol.io/specification/2025-03-26/basic/transports), [lifecycle](https://modelcontextprotocol.io/specification/2025-03-26/basic/lifecycle), and [tools](https://modelcontextprotocol.io/specification/2025-03-26/server/tools) specifications. FTS implementation follows [SQLite FTS5 documentation](https://www.sqlite.org/fts5.html).

HTTP tool call:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8765/mcp -Method Post -Headers @{ Accept='application/json, text/event-stream' } -ContentType application/json -Body '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"recall","arguments":{"namespace":"demo","query":"Where do I live?","k":3}}}'
```

An actual MCP client should initialize first, acknowledge with `notifications/initialized`, then discover/call tools. Initialize request:

```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"my-agent","version":"1.0"}}}
```

For a stdio client, replace paths below with your absolute workspace paths. Use stdio alone, or a separate DB, rather than simultaneous writers to the HTTP server's DB:

```json
{
  "mcpServers": {
    "mnemograph": {
      "command": "F:\\code\\remote_server_control\\competitions\\08_contextcon_memory\\.venv\\Scripts\\python.exe",
      "args": ["-m", "backend.stdio", "--db", "backend/data/stdio.db"],
      "cwd": "F:\\code\\remote_server_control\\competitions\\08_contextcon_memory"
    }
  }
}
```

## Benchmark methodology and verification

```powershell
.\.venv\Scripts\python.exe -m backend.benchmark
```

The versioned [multi-session fixture](backend/fixtures/multi_session.json) contains **12 sessions, 12 source events, 9 labeled queries, 3 changed facts**, an unstructured incident, aliases, distractors and a connected project. Every benchmark creates a fresh in-memory engine; only its result JSON is saved to the workbench DB. It never uses or alters your actual memories.

| Metric | Definition |
| --- | --- |
| Recall@K | Macro mean of `relevant source event IDs ∩ top-K source event IDs / relevant source event IDs` |
| Contradiction-update accuracy | Fraction with exactly one expected active value **and** that value at recall rank 1 |
| Token compression ratio | Full transcript lexical tokens × query count / total actual returned context lexical tokens, including citations |
| p50/p95 latency | In-process wall time for recall; nearest-rank p95; HTTP and rendering excluded |

Baseline results on this machine: **Recall@3 = 100%, update accuracy = 100%, compression ≈ 8.3×**. See [output/benchmark.json](output/benchmark.json) for measured latency, raw cases, counts and formulas. These are synthetic acceptance results, not external evaluation or an LLM quality claim. K=1 produces a different score and shorter context; changing K genuinely re-evaluates retrieval.

Run the comprehensive test suite and production build:

```powershell
.\scripts\check.ps1
```

Or individually:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

```powershell
npm --prefix frontend run build
```

The suite covers contradiction superseding, system/valid-time queries, backdated and scheduled updates, equal-time ties, interval boundaries and expiration, namespaces, source deletion and FTS cleanup, restart durability, concurrent transactions, working eviction and pending consolidation, BM25/cosine scoring, recency half-life, exactly one graph hop, query safety, token budgeting, benchmark arithmetic, measured latency, REST/chat, HTTP MCP and stdio MCP. Browser verification captures desktop/mobile screenshots in `output/playwright/`; see [VALIDATION.md](VALIDATION.md).

If global pytest plugins interfere, use this workspace's virtual environment rather than a system-wide Python. No shell activation is required by the commands above. The lockfile was generated on Python 3.10 / Windows; the core uses standard SQLite and is platform independent.

## Project map

```text
backend/
  memory.py          Temporal engine, cognitive tiers, hybrid recall
  meko_adapter.py    Meko REST/MCP context layer, governed sharing, offline replay
  meko_schema.sql    Persistent sync mappings, promotions, decision audit and retractions
  schema.sql         SQLite tables, indexes, FTS5 and deletion triggers
  retrieval.py       Sparse TF-IDF, aliasing, recency and token estimation
  extraction.py      Explicit offline demo grammar
  models.py          Shared Pydantic REST / MCP contracts
  main.py            REST, MCP HTTP, static workbench serving
  mcp.py / stdio.py  JSON-RPC tools and stdio transport
  benchmark.py       Isolated fixture evaluation and evidence
  fixtures/          Versioned multi-session dataset
  tests/             Engine, API, MCP, benchmark and regression coverage
frontend/
  src/               Workbench, SVG graph, explorer, metrics charts
  package-lock.json  Reproducible frontend dependencies
run.py               One-process local demo entry point
scripts/check.ps1    Backend + frontend validation
DEMO_SCRIPT.md       Five-minute judging walkthrough
VALIDATION.md        Verification evidence and limits
```

MIT licensed. See [LICENSE](LICENSE).
