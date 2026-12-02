# MnemoGraph validation

Verified in this workspace on **December 2, 2026**, with Windows PowerShell, Python 3.10.9 in `.venv`, Node 24.20.0, and npm 11.19.0.

## Automated checks

| Check | Result |
| --- | --- |
| `.venv/Scripts/python.exe -m pytest -q` | **116 passed** (all original 81 + 35 Meko cases), zero warnings |
| `npm --prefix frontend run build` | **Passed**, TypeScript and Vite, zero errors or warnings |
| `.venv/Scripts/python.exe -m pip check` | No broken requirements |
| `npm install` audit | Zero reported vulnerabilities at installation |
| `git diff --check` | Passed; repository began with no tracked project files |
| SQLite integrity after concurrent writes | `ok` (asserted in pytest) |
| REST and MCP HTTP + stdio | Covered by lifecycle, schema, error, transport and persistence tests |

The reproducible combined Windows check is `scripts/check.ps1`. Global Python was not used for final testing: an unrelated preinstalled xonsh pytest plugin crashes without an interactive Windows console. The workspace virtual environment avoids that plugin and isolates dependencies. Port 8000 could not bind on this host; the application uses 8765 without changing host networking settings.

## Benchmark evidence

See [output/benchmark.json](output/benchmark.json) for the complete measured report and the exact p50/p95 of that run. The fixture's fixed valid-time snapshot is January 17, 2027; `created_at` records actual execution time separately.

| Metric | Fixture result |
| --- | --- |
| Sessions / events | 12 / 12 |
| Labeled retrieval questions | 9 |
| Recall@3 | **1.0** |
| Contradiction-update accuracy | **1.0**, including correct rank-1 recall |
| Full-transcript tokens across questions | **3,690** |
| Retrieved context tokens across questions | **445** |
| Compression ratio | **8.292×** |
| Context tokens saved | **87.94%** |
| Recall latency p95 | **Under 50 ms** in the shipped fixture, asserted by pytest |

Tokens are lexical estimates including citation overhead. The fixture is synthetic and relatively small. In-process timings exclude HTTP, frontend rendering and any external model. Actual latency varies; the implementation scans the visible corpus and does not promise this latency at arbitrary scale. Raw API-run results are also downloadable from the workbench.

## Real-browser checks

### Meko context-layer upgrade

The upgrade was checked against the supplied `docs/meko_readme.md` and the upstream API specification saved in `docs/meko_api_reference.md`. `backend/tests/test_meko_adapter.py` uses `httpx.MockTransport` with Meko's real `{data, error}` REST envelopes, UUID datapacks/memories, MCP conversation tool responses, native promotion semantics and paginated memory lists. The fake rejects unknown routes and incorrect Bearer headers.

The 35 Meko cases cover environment/default configuration; token and tokenless auth; separate Private/Shared Datapacks and configured shared UUID; idempotent durable sync; explicit independent review; stale/staged/cross-namespace promotion rejection; cross-agent isolation; real conversation turns and seeded decision audit; native conversation trace reads correlated to actual private/shared search conversations; API/MCP errors, malformed replies, HTTP 401/503, timeout and offline fallback; restart replay; partial/lost-response promotion recovery; two independent instances restoring shared context; equal-effective-time learned ordering and local known-at behavior; private restore without echo; offline/replica forgetting and remote retraction; paginated reconciliation with no deletion on an incomplete read; and excluding unverified/foreign documents from shared context.

Production browser verification used a dedicated SQLite file (`output/meko-browser-validation.db`) served by FastAPI on port 8772. No existing demo/user database was changed. Verified saving a private source, no shared result before promotion, explicit review gating, promotion, cited recall as agent-b, persisted decision details, and a failed explicit Meko connection returning the clearly labeled local fallback. Desktop (1440×1100) and mobile (390×844) had no horizontal overflow. A clean final browser session reported **0 console errors and 0 warnings**. Screenshots:

- [Meko panel, desktop](output/playwright/meko-workbench-desktop.png)
- [Meko panel, mobile](output/playwright/meko-workbench-mobile.png)

**Verification boundary:** Meko network integration was HTTP-mocked, not tested against a provisioned local/Cloud Meko instance in this Windows environment. Screenshots show the real production application using its honest **Local Emulated Datapack** fallback. They do not claim Live Meko. The exact upstream install/start and live judging procedure are documented in README and DEMO_SCRIPT. A live submission recording still needs a supported Meko server and credentials.

### Original continuity workflow

Used the Playwright CLI with a fresh Chromium session against the **production frontend served directly by FastAPI at port 8765**, not a mocked API. Browser console check reported **0 errors and 0 warnings**. Development-mode Vite was also started and used during implementation.

Verified interactions:

1. Same question: Memory ON answers Kyoto using source evidence; OFF asks for information again.
2. New conversation: persistent recall survives chat reset.
3. History toggle removes/restores superseded graph relations.
4. Relation inspector shows valid and recorded intervals plus provenance.
5. Actual pointer dragging changes a node's position; zoom and reset work.
6. Valid-time recall retrieves Lisbon at the earlier snapshot.
7. A system-time snapshot before ingestion returns no memories.
8. Present-time recall returns Kyoto after temporal filters are cleared.
9. Sandbox ingestion stays pending until explicit consolidation.
10. Consolidation creates the favorite-color graph fact.
11. Clicking a source opens its session and two timestamps in a modal.
12. Forgetting the sandbox event removes the event and derived fact.
13. Benchmark run renders nine measured case rows and adds run-history points.
14. Export produces a readable JSON download with real metric values.
15. At **390 × 844**, the workbench remains usable with **390 px document width**, and no horizontal page overflow.

Screenshots inspected visually:

- [Desktop workbench](output/playwright/workbench-desktop.png)
- [Memory explorer](output/playwright/explorer-desktop.png)
- [Benchmark report](output/playwright/benchmarks-desktop.png)
- [Mobile workbench](output/playwright/workbench-mobile.png)

CLI workflow scripts are preserved as [smoke.js](output/playwright/smoke.js) and [workflows.js](output/playwright/workflows.js). Run against a seeded demo and an empty sandbox using a dedicated Playwright CLI session named `mnemo-prod`. These are imperative browser smoke checks, not an additional frontend test framework. The workflow creates and then forgets one sandbox event; demo source memories are retained.

## Scope and limits

The offline chat is a deterministic response adapter. It does not call or simulate the quality of an external LLM. TF-IDF with aliases supplies the semantic-like component; no dense embedding model is downloaded. All graph predicates are functional, single-valued relations. General multi-valued graph semantics, arbitrary natural-language fact extraction, multi-writer process coordination, remote authentication and large-corpus performance are outside this implementation. Full behavior, including forgetting's effect on historical snapshots, is documented in [README.md](README.md).
