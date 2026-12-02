"""Run from the workspace root: python -m uvicorn backend.main:app --port 8765 --reload."""
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .benchmark import run_benchmark
from .chat import chat
from .demo import seed_demo
from .mcp import dispatch, rpc_error
from .memory import MemoryEngine, stamp
from .meko_adapter import MekoAdapter
from .models import Audit, BenchmarkRequest, Chat, Consolidate, Contract, Forget, Promote, Recall, Remember


def create_app(db_path: str | Path | None = None, *, meko_client=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        local = MemoryEngine(db_path or os.getenv("MNEMOGRAPH_DB", str(Path(__file__).with_name("data") / "mnemo.db")))
        app.state.engine = MekoAdapter(local, client=meko_client)
        yield
        app.state.engine.close()

    app = FastAPI(title="MnemoGraph", version="1.1.0", lifespan=lifespan, description="Meko context layer with offline bi-temporal graph projection.")
    origins = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8765", "http://127.0.0.1:8765"]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Accept", "MCP-Protocol-Version"])

    @app.exception_handler(ValueError)
    async def value_error(_request, exc):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.get("/api/health")
    def health():
        return {"status": "ok", "engine": "Meko + SQLite FTS5 + TF-IDF", "version": "1.1.0", "offline": not app.state.engine.live}

    @app.get("/api/meko/status")
    def meko_status(body: Contract = Query()):
        app.state.engine._auto_sync(body.namespace)
        return app.state.engine.status(body.namespace)

    @app.post("/api/meko/sync")
    def meko_sync(body: Contract):
        return app.state.engine.sync(body.namespace)

    @app.post("/api/meko/promote")
    def meko_promote(body: Promote):
        return app.state.engine.promote(**body.model_dump())

    @app.post("/api/meko/shared-recall")
    def shared_recall(body: Recall):
        return app.state.engine.shared_recall(body)

    @app.get("/api/meko/traces")
    def meko_traces(body: Contract = Query()):
        return app.state.engine.traces(body.namespace)

    @app.get("/api/meko/conversations")
    def meko_conversations(namespace: str = Query("demo", pattern=r"^[\w.-]+$", max_length=80), conversation_id: str = Query("", max_length=36)):
        return app.state.engine.remote_traces(namespace, conversation_id)

    @app.post("/api/remember")
    def remember(body: Remember):
        return app.state.engine.remember(body)

    @app.post("/api/recall")
    def recall(body: Recall):
        return app.state.engine.recall(body)

    @app.post("/api/forget")
    def forget(body: Forget):
        return app.state.engine.forget(body)

    @app.post("/api/consolidate")
    def consolidate(body: Consolidate):
        return app.state.engine.consolidate(body)

    @app.post("/api/audit_contradictions")
    def audit_contradictions(body: Audit):
        return app.state.engine.audit_contradictions(body)

    @app.get("/api/state")
    def state(namespace: str = Query("demo", min_length=1, max_length=80, pattern=r"^[\w.-]+$")):
        return app.state.engine.state(namespace)

    @app.get("/api/graph")
    def graph(namespace: str = Query("demo", min_length=1, max_length=80, pattern=r"^[\w.-]+$"), as_of: datetime | None = None, known_at: datetime | None = None, include_history: bool = True):
        return app.state.engine.graph(namespace, as_of=as_of, known_at=known_at, include_history=include_history)

    @app.post("/api/demo")
    def demo(body: Contract):
        return seed_demo(app.state.engine, body.namespace)

    @app.post("/api/chat")
    def agent_chat(body: Chat):
        result = chat(app.state.engine, body)
        app.state.engine.record_chat(body, result)
        return result

    @app.post("/api/benchmark")
    def benchmark(body: BenchmarkRequest):
        result = run_benchmark(body.k)
        engine = app.state.engine
        result["created_at"] = stamp(engine.clock())
        with engine.lock, engine.db:
            engine.db.execute("INSERT INTO benchmark_runs VALUES (?,?,?)", (result["id"], result["created_at"], json.dumps(result)))
        return result

    @app.get("/api/benchmarks")
    def benchmarks():
        engine = app.state.engine
        with engine.lock:
            return {"runs": [json.loads(r[0]) for r in engine.db.execute("SELECT result FROM benchmark_runs ORDER BY created_at DESC LIMIT 30").fetchall()]}

    @app.api_route("/mcp", methods=["POST", "GET", "DELETE"])
    async def mcp(request: Request):
        if request.headers.get("origin") and request.headers["origin"] not in origins:
            raise HTTPException(403, "Origin is not allowed")
        if request.method != "POST":
            return Response(status_code=405, headers={"Allow": "POST"})
        try:
            message = await request.json()
        except (ValueError, UnicodeDecodeError):
            return JSONResponse(rpc_error(None, -32700, "Parse error"))
        result = await run_in_threadpool(dispatch, app.state.engine, message)
        return Response(status_code=202) if result is None else JSONResponse(result)

    dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if (dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="frontend-assets")

    @app.get("/", include_in_schema=False)
    def workbench():
        if (dist / "index.html").exists():
            return FileResponse(dist / "index.html")
        return {"name": "MnemoGraph", "message": "Build frontend with npm run build, or start Vite on port 5173.", "docs": "/docs"}

    @app.get("/favicon.svg", include_in_schema=False)
    def favicon():
        return FileResponse(Path(__file__).resolve().parent.parent / "frontend" / "public" / "favicon.svg")

    return app


app = create_app()
