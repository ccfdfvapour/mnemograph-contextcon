# Competition: ContextCon: Remember Everything (HackerEarth Online AI Agent Hackathon, Deadline: Jan 17, 2027)
URL: https://www.hackerearth.com/challenges/hackathon/contextcon-remember-everything/
Theme: Solving long-term memory, episodic recall, contradiction resolution, and context continuity for agentic apps.

## Product Blueprint: MnemoGraph — Hybrid Episodic + Temporal Knowledge-Graph Memory Engine for AI Agents
1. **Memory Core & MCP/REST Server (`backend/` — Python FastAPI + SQLite FTS5 + Vector/BM25 Hybrid)**:
   - Implements 3-tier cognitive agent memory: Working Buffer -> Episodic Event Log -> Temporal Entity-Relation Graph (with explicit `valid_from` / `valid_to` bi-temporal edges so contradictions automatically supersede outdated facts instead of hallucinating!);
   - Real Hybrid Retrieval (BM25/FTS5 + semantic embedding/TF-IDF cosine + temporal recency decay + graph 1-hop expansion) with deterministic sub-50ms recall;
   - Built-in **Memory Benchmark Harness** evaluating Recall@K, Contradiction-Update Accuracy, and Token Compression Ratio over multi-session conversations;
   - Standard REST + MCP-compatible tool interface (`remember`, `recall`, `forget`, `consolidate`, `audit_contradictions`).
2. **Interactive Memory Graph & Live Agent Workbench (`frontend/` — React + TS + Vite + Tailwind)**:
   - Live side-by-side Agent Chat (with Memory ON vs Memory OFF comparison!) + interactive force/SVG Knowledge Graph showing superseded vs active memories + live Recall/Compression benchmark chart.
3. **Tests & Docs**: Comprehensive `pytest` (including contradiction resolution, temporal decay, and benchmark assertions) + `npm run build` PASSING, `README.md`, `DEMO_SCRIPT.md`, MIT `LICENSE`.
