# MnemoGraph · ContextCon judging walkthrough

**Length:** about five minutes. **Theme:** “Give an agent a past, and the ability to change its mind.”

## Meko setup before recording (required for the live submission)

Use a supported Linux x64/arm64 machine or Apple Silicon Mac with macOS 14+; the supplied [Meko README](docs/meko_readme.md) does not support native Windows or Intel Macs. On Windows, run Meko in compatible Linux/WSL2 and ensure its address is reachable. These commands match that README:

```sh
curl -fsSL https://mekodata.ai/install.sh | sh
meko start
meko status
meko ui
```

Wait for the context engine to be ready (first start downloads a 23 MB model). In the MnemoGraph shell after installing its dependencies:

```sh
export MEKO_BASE_URL=http://127.0.0.1:7777
export MEKO_TOKEN="$(meko token)"
# Optional existing team Shared Datapack UUID:
# export MEKO_DATAPACK_ID=your-existing-datapack-uuid
.venv/bin/python run.py --demo --port 8766 --db backend/data/judging-meko.db
```

Meko's upstream default is **7777**. MnemoGraph's requested adapter default is **7778**, so the explicit URL above is necessary with upstream defaults. `MEKO_TOKEN` supplies the Bearer header; `MEKO_DATAPACK_ID` selects the Shared Datapack, while each source agent has a separate Private Datapack. For Cloud, run `meko cloud-link` and continue using the local gateway; see [README.md](README.md#meko-context-layer-contextcon-integration) for provisioning permissions and Windows environment commands.

Optional upstream source build (Go 1.26, C compiler, Node 22.13+):

```sh
git clone https://github.com/yugabyte/meko.git
cd meko/src/meko
make build context_engine web_ui
./bin/meko start
```

## Shared-memory judging sequence (about two additional minutes)

1. Open the **Shared Memory & Meko Context Layer** panel. Click **Connect / sync Meko**. Show **Live Meko** and the separate Private/Shared Datapack UUIDs. Open Meko's own UI to corroborate those datapacks.
2. As **agent-a**, save **Project Aurora is hosted in Helsinki.** Select the new private source. Before promotion, click **Recall as agent-b** for **Project Aurora**: it should have no shared result in a fresh team pack.
3. Keep **agent-b** as reviewer. Enter the actual verification basis, explicitly check **I verified this source as current shared knowledge**, and click **Promote Private → Shared**. Show the decision's source and reviewer. Open the Shared Datapack in Meko to show its native collective/promoted knowledge; the original private source remains in agent-a's pack.
4. Click **Recall as agent-b** again. Show the cited shared fact. Switch the source to **agent-b** to show its private source list is empty, then save/promote a second verified contribution from agent-b with agent-a reviewing. Switch back to see both agents read the shared team knowledge. These are independently addressed agent namespaces, without pretending the deterministic demo runs autonomous LLM agents.
5. Expand **Decision Traces**. Click **Connect / sync Meko** if a trace is pending. Click **View native Meko decision trace** to show the real conversation's rationale, plan and Meko call audit. The adapter uses documented conversation MCP writes and REST trace reads; it does not invent a trace-write REST endpoint.
6. Optional second process: start another MnemoGraph process with a fresh SQLite file and the same Meko URL/token/Shared Datapack. Sync as agent-b; the promoted source is imported and available. Private agent-a sources remain in its separate datapack.

Say: “Meko is our durable context layer. MnemoGraph adds two clocks and contradiction resolution to the context it stores. Meko finds related context; MnemoGraph checks when a fact was true and when this agent learned it before returning it. Shared knowledge requires explicit review and preserves its private origin.”

For an offline resilience cutaway, stop Meko with the documented `meko stop`, click sync, and show **Local Emulated Datapack**. Save and explicitly promote another source; shared recall and local decision audit still work. Restart with `meko start`, wait for readiness, and sync each contributing agent. The pending records replay into the real Meko packs. Label this cutaway as offline fallback; keep the **Live Meko** segment in the competition recording.

## Before recording the original continuity walkthrough

Follow the installation in [README.md](README.md). Build the frontend and start a fresh local demo DB without changing existing memories:

```powershell
.\.venv\Scripts\python.exe run.py --demo --port 8766 --db backend/data/judging-demo.db
```

Open http://127.0.0.1:8766 at a desktop width of at least 1280 pixels. If reusing that database, leave its contents intact or choose another unused filename. The demo scenario loads only into an empty namespace. The backend can also start empty and be seeded with **Load demo scenario**.

Say: “This workbench runs entirely locally. The response adapter is deterministic so we can isolate memory behavior. The memory tools can also supply context to an external LLM agent.”

## 0:00–0:50 · The continuity gap

1. Show **7 episodic memories**, **5 active graph facts**, and **3 resolved contradictions**.
2. Click **New session**. Ask **Where do I live now?**
3. ON should say **You live in Kyoto** with source citations. OFF should ask for the information again.
4. Expand ON's **memory sources**. Show BM25, TF-IDF cosine and graph evidence. Context tokens count the actual cited retrieval context.

Say: “Neither side received the earlier conversation in this prompt. One has persistent memory; the other has only this message. Starting a new chat does not erase the underlying memory.”

## 0:50–1:50 · Change a fact, preserve its history

1. Send **I now live in Seoul.** Keep **Remember statements** checked.
2. Send **Where do I live now?** ON should answer **Seoul**.
3. The graph and resolved-update list refresh. Kyoto becomes superseded; Seoul becomes active. Lisbon remains historical.
4. Select the **You → Kyoto** relation in the graph. Inspect **valid from**, **valid until**, **learned at**, and its source ID.
5. Toggle **Show history** off, then on. Drag a node and use zoom/reset.

Say: “The event is immutable. The graph makes the previous value historical. A corrected fact cannot silently return from old raw prose during current recall.”

## 1:50–2:50 · Two clocks, three tiers

1. Open **Memory explorer**. Show the bounded working buffer, durable episodes and temporal facts.
2. Search **Where do I live?** Choose **Valid at** about ten days before the demo's run date, leaving **Known at** blank. The seeded current city then was **Lisbon**; Kyoto became effective seven days before seeding.
3. For **Known at**, choose a time before this demo database was first seeded. Recall and graph should be empty even with the older valid date: the system had not learned those facts yet.
4. Click **Return to present**, then **Recall** again.
5. Click **Add memory**. Enter content **My favorite color is green.** Leave optional Value blank, check **Stage without consolidation**, then **Save memory**.
6. Show the pending event, then click **Consolidate**. The **You → green** graph fact appears. Consolidating again adds no duplicates.

Say: “Valid time is when something was true. Recorded time is when the agent knew it. Late-arriving corrections preserve both questions.”

## 2:50–3:25 · A connected recollection

1. In Hybrid recall, search **Project Aurora** and inspect results and score bars.
2. Show **You leads Project Aurora** and **Project Aurora hosted in Helsinki** in the graph.
3. Explain the frozen seed set: direct BM25/cosine hits seed adjacent facts once; retrieved neighbors cannot expand again.
4. Open a source event by clicking its text. Show session, occurrence time and system recorded time.

Say: “Memory isn't just similarity search. Relationships supply nearby context, and every result keeps its source.”

## 3:25–4:15 · Measure it

1. Open **Benchmarks**, click **Run benchmark**, then run it a second time to populate run history.
2. Show **Recall@3 100%**, **update accuracy 100%**, and approximately **8.3× compression** on the shipped fixture. Point to the measured p95; it should be under the 50 ms acceptance target on ordinary local hardware.
3. Show the run-history accuracy chart, full-transcript versus retrieved-context token bars, and the per-question casebook.
4. Click **Export results** for the actual JSON.

Say: “This replays a versioned 12-session fixture in an isolated database. The numerator, denominator and expected source labels are inspectable. These are synthetic measurements, not a claim about arbitrary corpora or model intelligence.”

## 4:15–4:45 · Tool integration

Show `/docs` and `/mcp`, or use the README's initialize and `tools/call` examples. The five tools are **remember**, **recall**, **forget**, **consolidate**, and **audit_contradictions**. The stdio adapter exposes the same contracts.

Say: “An agent can use this engine through ordinary REST or MCP. It gets a budgeted context block, temporal provenance, and independently auditable contradictions.”

## 4:45–5:00 · Close with control

In Memory explorer, find the staged favorite-color event, click its trash icon, then confirm **Forget**. Show that the green fact and source event disappear while unrelated facts remain. Forgetting rebuilds the affected relation history; deleting a correcting source may restore its surviving predecessor.

Finish: “MnemoGraph gives agents continuity without treating every old statement as timeless truth. It remembers what happened, knows what changed, and can show its work.”

## Recovery notes

- **No memories:** click Load demo scenario in an empty workspace.
- **No metrics:** click Run benchmark; values are deliberately not prefilled.
- **A scenario is already present:** New session clears only the chat; it preserves memory. Use an unused DB filename for a clean recording.
- **UI cannot reach backend:** use the one-process `run.py` path, or verify Vite's proxy target matches the backend port.
- **Names or dates vary:** seeding uses dates relative to the run, so historical time selection should use the stated offsets.
