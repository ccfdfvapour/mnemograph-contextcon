"""Meko context layer with a durable SQLite projection and replayable offline writes.

Wire contract: docs/meko_api_reference.md (upstream REST envelopes + MCP tools).
Meko has no REST conversation-write or decision-trace-write route: conversation
tools at /mcp store turns with reasoning/plan; Meko attaches its own call audit.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import uuid
from pathlib import Path

import httpx

from .memory import MemoryEngine, stamp
from .models import Consolidate, Forget, Recall, Remember

SHARED = "meko-shared"
FORMAT = "mnemograph.event.v1"


class MekoError(Exception):
    """Sanitized transport/protocol error, safe to show in the workbench."""


class MekoAdapter:
    def __init__(self, engine: MemoryEngine, *, base_url=None, token=None,
                 datapack_id=None, client: httpx.Client | None = None):
        self.engine = engine
        self.base_url = (base_url or os.getenv("MEKO_BASE_URL", "http://127.0.0.1:7778")).rstrip("/")
        if self.base_url.endswith("/api/v1"):
            self.base_url = self.base_url[:-7]
        self.token = token if token is not None else os.getenv("MEKO_TOKEN", "")
        self.datapack_id = datapack_id or os.getenv("MEKO_DATAPACK_ID", "")
        if self.datapack_id:
            self.datapack_id = str(uuid.UUID(self.datapack_id))
        # Remote ids must never leak across endpoint/datapack changes on restart.
        self.target = hashlib.sha256(f"{self.base_url}|{self.datapack_id}".encode()).hexdigest()
        self.client = client or httpx.Client(timeout=2.0, follow_redirects=False, trust_env=False)
        self.lock = threading.RLock()
        self.live = False
        self.last_success = None
        self.last_error = "Not connected; local writes are durable and pending sync."
        self.last_attempt = 0.0
        self.configured = bool(self.token or os.getenv("MEKO_BASE_URL") or base_url)
        with engine.lock:
            engine.db.executescript(Path(__file__).with_name("meko_schema.sql").read_text(encoding="utf-8"))

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def close(self):
        self.client.close()
        self.engine.close()

    def _rows(self, sql, args=()):
        with self.engine.lock:
            return [dict(r) for r in self.engine.db.execute(sql, args).fetchall()]

    def _write(self, sql, args=()):
        with self.engine.lock, self.engine.db:
            self.engine.db.execute(sql, args)

    def _request(self, method, path, *, body=None, params=None, mcp=False):
        headers = {"Accept": "application/json, text/event-stream" if mcp else "application/json"}
        if mcp:
            headers["MCP-Protocol-Version"] = "2025-06-18"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            response = self.client.request(method, self.base_url + path, json=body, params=params, headers=headers)
            if not response.is_success:
                # Never echo remote bodies, URLs or exception strings (may contain credentials).
                raise MekoError(f"Meko HTTP {response.status_code}; local context remains available.")
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise MekoError("Meko unavailable or invalid JSON; local context remains available.") from exc
        if not isinstance(payload, dict) or payload.get("error"):
            raise MekoError("Meko returned an API error; operation remains pending.")
        if mcp:
            return payload
        if "data" not in payload:
            raise MekoError("Meko REST response is missing its data envelope.")
        return payload["data"]

    def _rest(self, method, path, **kwargs):
        return self._request(method, "/api/v1" + path, **kwargs)

    def _tool(self, name, arguments):
        reply = self._request("POST", "/mcp", mcp=True, body={
            "jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        })
        try:
            result = reply["result"]
            if not isinstance(result, dict):
                raise MekoError("Invalid Meko conversation tool result.")
            if result.get("isError"):
                raise MekoError("Meko conversation tool failed; trace remains pending.")
            value = json.loads(next(c["text"] for c in result["content"] if c["type"] == "text"))
            if not isinstance(value, dict) or value.get("error"):
                raise MekoError("Meko conversation tool returned an error.")
            return value
        except (KeyError, StopIteration, ValueError, TypeError) as exc:
            raise MekoError("Invalid Meko conversation tool response.") from exc

    def _pack(self, scope):
        cached = self._rows("SELECT remote_id FROM meko_packs WHERE target=? AND scope=?", (self.target, scope))
        if cached:
            return cached[0]["remote_id"]
        if scope == SHARED and self.datapack_id:
            data = self._rest("GET", f"/datapacks/{self.datapack_id}")
        else:
            # Stable names let independent agents reconnect to the same shared pack.
            name = "MnemoGraph Shared" if scope == SHARED else "MnemoGraph Private " + hashlib.sha256(scope.encode()).hexdigest()[:16]
            packs = self._rest("GET", "/datapacks")
            if not isinstance(packs, list) or any(not isinstance(p, dict) for p in packs):
                raise MekoError("Invalid Meko datapack list.")
            data = next((p for p in packs if p.get("datapack_name", p.get("name")) == name), None)
            if data is None:
                data = self._rest("POST", "/datapacks", body={"name": name, "description": f"MnemoGraph {scope}; temporal event projection"})
        try:
            remote_id = str(uuid.UUID(data["datapack_id"]))
        except (ValueError, TypeError, KeyError) as exc:
            raise MekoError("Invalid Meko datapack id.") from exc
        self._write("INSERT OR REPLACE INTO meko_packs VALUES (?,?,?)", (self.target, scope, remote_id))
        return remote_id

    def _conversation(self, pack, agent, session):
        data = self._tool("conversation_create", {"datapack_id": pack, "agent_id": agent,
            "session_id": f"mnemograph:{pack}:{agent}:{session}", "title": f"MnemoGraph: {session}"[:100]})
        if not isinstance(data.get("id"), str) or not data["id"]:
            raise MekoError("Meko did not return a conversation id.")
        return data["id"]

    def _trace(self, namespace, operation, summary, details):
        trace_id = str(uuid.uuid4())
        self._write("INSERT INTO meko_traces VALUES (?,?,?,?,?,?)", (trace_id, namespace, operation, summary,
            json.dumps(details), stamp(self.engine.clock())))
        return trace_id

    def record_chat(self, request, result):
        self._trace(request.namespace, "chat", "Answered from temporally filtered, cited context", {
            "input": request.message, "output": result["memory_on"]["answer"], "session_id": request.session_id,
            "context_ids": result["recall"]["context_ids"], "event_id": result["remembered_event_id"]})
        self._auto_sync(request.namespace)

    def _auto_sync(self, namespace):
        if self.configured and (self.live or time.monotonic() - self.last_attempt >= 15):
            self.sync(namespace)

    def remember(self, request: Remember):
        if request.namespace == SHARED:
            raise ValueError("Shared memories require explicit verified promotion")
        with self.lock:
            result = self.engine.remember(request)
            self._trace(request.namespace, "remember", "Stored private durable memory", {"event_id": result["event_id"], "session_id": request.session_id})
            self._auto_sync(request.namespace)
            return result

    def consolidate(self, request: Consolidate):
        result = self.engine.consolidate(request)
        self._trace(request.namespace, "consolidate", "Consolidated pending local temporal assertions", result)
        self._auto_sync(request.namespace)
        return result

    def recall(self, request: Recall):
        self._auto_sync(request.namespace)
        self._search(request.namespace, request.query)
        result = self.engine.recall(request)
        self._trace(request.namespace, "recall", "Applied valid-time and recorded-time filters before ranking", {
            "query": request.query, "as_of": result["as_of"], "known_at": result["known_at"], "context_ids": result["context_ids"], "session_id": "retrieval"})
        return result

    def promote(self, namespace, event_id, reviewer, verification, verified):
        if not verified or not verification.strip() or reviewer == namespace or namespace == SHARED:
            raise ValueError("Promotion requires explicit verification by a different collaborating agent")
        with self.lock:
            previous = self._rows("SELECT * FROM meko_promotions WHERE event_id=? AND namespace=?", (event_id, namespace))
            if previous:
                self._auto_sync(namespace)
                return {**previous[0], "context_layer": self.status(namespace)}
            rows = self._rows("SELECT * FROM events WHERE id=? AND namespace=?", (event_id, namespace))
            if not rows or not rows[0]["consolidated"]:
                raise ValueError("Choose a consolidated private memory from this agent")
            source = rows[0]
            assertions = self._rows("SELECT id FROM assertions WHERE event_id=?", (event_id,))
            active = {e["id"] for e in self.engine.graph(namespace, include_history=False)["edges"]}
            if any(a["id"] not in active for a in assertions):
                raise ValueError("Historical, expired or scheduled facts cannot be promoted as current knowledge")
            promotion_id = str(uuid.uuid4())
            # Persist a local shared copy and provenance; remote steps replay independently.
            with self.engine.lock, self.engine.db:
                shared = self.engine.remember(Remember(namespace=SHARED, session_id="promotion", content=source["content"],
                    occurred_at=source["occurred_at"], facts=json.loads(source["supplied_facts"]), metadata={
                        "promotion_id": promotion_id, "source_agent": namespace, "source_event_id": event_id,
                        "reviewer": reviewer, "verification": verification, "verified": True}))
                created = stamp(self.engine.clock())
                self.engine.db.execute("INSERT INTO meko_promotions VALUES (?,?,?,?,?,?,?)", (
                    promotion_id, namespace, event_id, shared["event_id"], reviewer, verification, created))
            self._trace(namespace, "promote", "Verified private memory promoted into Shared Datapack", {
                "event_id": event_id, "shared_event_id": shared["event_id"], "source_agent": namespace,
                "reviewer": reviewer, "verification": verification})
            self._auto_sync(namespace)
            return {"id": promotion_id, "shared_event_id": shared["event_id"], "context_layer": self.status(namespace)}

    def shared_recall(self, request: Recall):
        self._auto_sync(request.namespace)
        self._search(request.namespace, request.query, shared=True)
        result = self.engine.recall(request.model_copy(update={"namespace": SHARED}))
        self._trace(request.namespace, "shared_recall", "Collaborating agent read only promoted shared context", {
            "reader": request.namespace, "query": request.query, "context_ids": result["context_ids"], "session_id": "retrieval", "scope": "shared"})
        return result

    def _search(self, agent, query, *, shared=False):
        """Meko supplies retrieval/call provenance; temporal projection gates facts.

        Never inject raw Meko matches into current context: an old episodic match
        can describe a superseded fact. Sync first, then apply both local clocks.
        """
        if not self.live:
            return
        with self.lock:
            try:
                pack = self._pack(SHARED if shared else agent)
                conversation = self._conversation(pack, agent, "retrieval")
                self._rest("POST", f"/datapacks/{pack}/search", body={"query": query,
                    "agent_id": agent, "conversation_id": conversation, "limit": 10})
            except MekoError as exc:
                self.live, self.last_error = False, str(exc)

    def _push_event(self, event, pack):
        links = self._rows("SELECT * FROM meko_links WHERE target=? AND event_id=?", (self.target, event["id"]))
        agent = event["namespace"]
        metadata = json.loads(event["metadata"])
        shared = agent == SHARED
        if shared:
            agent = metadata.get("source_agent", "mnemograph")
        conversation = self._conversation(pack, agent, event["session_id"])
        if not links:
            envelope = {"format": FORMAT, "event_id": event["id"], "agent_id": agent,
                "content": event["content"], "occurred_at": event["occurred_at"], "recorded_at": event["recorded_at"],
                "facts": json.loads(event["supplied_facts"]), "metadata": metadata}
            data = self._rest("POST", f"/datapacks/{pack}/memories", body={"text": json.dumps(envelope, sort_keys=True),
                "agent_id": agent, "conversation_id": conversation})
            try:
                memory_id = str(uuid.UUID(data["results"][0]["id"]))
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise MekoError("Meko did not confirm a durable memory id.") from exc
            self._write("INSERT INTO meko_links VALUES (?,?,?,?,0)", (self.target, event["id"], pack, memory_id))
            links = [{"memory_id": memory_id, "promoted": 0}]
        if shared and not links[0]["promoted"]:
            memory_id = links[0]["memory_id"]
            result = self._rest("POST", "/promote-memories", body={"datapack_id": pack, "agent_id": agent, "memory_ids": [memory_id]})
            if not isinstance(result, dict) or memory_id not in result.get("inserted_ids", []) + result.get("updated_ids", []):
                # A prior promotion may have succeeded before the response was lost.
                # Confirm by provenance rather than assuming HTTP 200 means success.
                confirmed = any(self._event_payload(p).get("event_id") == event["id"] for p in self._pages(pack, promoted=True))
                if not confirmed:
                    raise MekoError("Meko did not confirm shared knowledge promotion.")
            self._write("UPDATE meko_links SET promoted=1 WHERE target=? AND event_id=?", (self.target, event["id"]))

    def _pages(self, pack, *, promoted=False):
        page = 1
        while True:
            data = self._rest("GET", "/promoted-memories" if promoted else "/memories",
                params={"datapack_id": pack, "page": page, "page_size": 100})
            name = "promoted_memories" if promoted else "memories"
            if not isinstance(data, dict) or not isinstance(data.get(name), list):
                raise MekoError("Invalid Meko memory page.")
            total_pages = data.get("total_pages", 1)
            if not isinstance(total_pages, int) or total_pages < 1 or any(not isinstance(row, dict) for row in data[name]):
                raise MekoError("Invalid Meko memory pagination.")
            yield from data[name]
            if page >= total_pages:
                break
            page += 1

    @staticmethod
    def _event_payload(row):
        try:
            data = json.loads(row.get("data", row.get("memory", "")))
            return data if isinstance(data, dict) and data.get("format") == FORMAT else {}
        except (ValueError, TypeError):
            return {}

    def _pull(self, pack, namespace, *, promoted=False):
        rows = list(self._pages(pack, promoted=promoted))
        # API pages are newest-first; replay learned order for equal-effective-time corrections.
        rows.sort(key=lambda r: (str(self._event_payload(r).get("recorded_at", r.get("created_at", ""))), str(r.get("id", ""))))
        seen = set()
        for row in rows:
            payload = self._event_payload(row)
            remote_id = row.get("id")
            if not payload or not isinstance(remote_id, str) or not isinstance(payload.get("metadata", {}), dict) or (not promoted and payload.get("agent_id") != namespace):
                continue
            if promoted and payload.get("metadata", {}).get("verified") is not True:
                continue
            remote_key = pack + ":" + remote_id
            seen.add(remote_key)
            # Our own events are already projected. No echo and no duplicate timeline revisions.
            if self._rows("SELECT 1 FROM meko_links WHERE target=? AND event_id=?", (self.target, payload.get("event_id"))):
                continue
            if self._rows("SELECT 1 FROM meko_imports WHERE target=? AND remote_key=?", (self.target, remote_key)):
                continue
            try:
                request = Remember(namespace=namespace, session_id="meko-import", content=payload["content"],
                    occurred_at=payload["occurred_at"], facts=payload["facts"], metadata={**payload.get("metadata", {}),
                        "meko_remote_id": remote_id, "meko_recorded_at": payload.get("recorded_at")},
                    auto_consolidate=True)
            except (ValueError, KeyError, TypeError):
                continue  # Foreign/unrecognized documents are never invented temporal facts.
            try:
                result = self.engine.remember(request)
            except ValueError:
                continue
            self._write("INSERT INTO meko_imports VALUES (?,?,?)", (self.target, remote_key, result["event_id"]))
        # Only reconcile after every page succeeded. A partial/offline read deletes nothing.
        imports = self._rows("SELECT i.* FROM meko_imports i JOIN events e ON e.id=i.event_id WHERE i.target=? AND e.namespace=?", (self.target, namespace))
        for item in imports:
            if item["remote_key"].startswith(pack + ":") and item["remote_key"] not in seen:
                self.engine.forget(Forget(namespace=namespace, event_id=item["event_id"]))
                self._write("DELETE FROM meko_imports WHERE target=? AND remote_key=?", (self.target, item["remote_key"]))

    def sync(self, namespace="demo"):
        with self.lock:
            self.configured = True  # An explicit connect opts into subsequent automatic retries.
            self.last_attempt = time.monotonic()
            try:
                shared_pack, private_pack = self._pack(SHARED), self._pack(namespace)
                for row in self._rows("SELECT path FROM meko_deletions WHERE target=?", (self.target,)):
                    try:
                        self._rest("DELETE", row["path"])
                    except MekoError as exc:
                        if "HTTP 404;" not in str(exc):
                            raise
                    self._write("DELETE FROM meko_deletions WHERE target=? AND path=?", (self.target, row["path"]))
                for scope, pack in ((namespace, private_pack), (SHARED, shared_pack)):
                    events = self._rows("SELECT * FROM events WHERE namespace=? AND id NOT IN (SELECT event_id FROM meko_imports) ORDER BY recorded_at,id", (scope,))
                    for event in events:
                        link = self._rows("SELECT promoted FROM meko_links WHERE target=? AND event_id=?", (self.target, event["id"]))
                        if not link or (scope == SHARED and not link[0]["promoted"]):
                            self._push_event(event, pack)
                self._pull(private_pack, namespace)
                self._pull(shared_pack, SHARED, promoted=True)
                for trace in self._rows("SELECT * FROM meko_traces WHERE namespace=? AND id NOT IN (SELECT trace_id FROM meko_trace_sync WHERE target=?) ORDER BY created_at,id", (namespace, self.target)):
                    details = json.loads(trace["details"])
                    trace_pack = shared_pack if details.get("scope") == "shared" else private_pack
                    conversation = self._conversation(trace_pack, namespace, details.get("session_id", "decision-traces"))
                    self._tool("conversation_add_message", {"datapack_id": trace_pack, "agent_id": namespace,
                        "conversation_id": conversation, "input": details.get("input", trace["operation"]), "output": details.get("output", trace["summary"]),
                        "reasoning": trace["summary"], "plan": ["Inspect source provenance", "Apply temporal and sharing policy"],
                        "metadata": trace["details"], "seed": trace["id"]})
                    self._write("INSERT INTO meko_trace_sync VALUES (?,?,?)", (self.target, trace["id"], conversation))
                self.live, self.last_error = True, ""
                self.last_success = stamp(self.engine.clock())
            except MekoError as exc:
                self.live, self.last_error = False, str(exc)
            return self.status(namespace)

    def status(self, namespace="demo"):
        packs = self._rows("SELECT scope,remote_id FROM meko_packs WHERE target=? AND scope IN (?,?)", (self.target, namespace, SHARED))
        pending = self._rows("SELECT COUNT(*) AS n FROM events WHERE namespace IN (?,?) AND id NOT IN (SELECT event_id FROM meko_links WHERE target=?) AND id NOT IN (SELECT event_id FROM meko_imports)", (namespace, SHARED, self.target))[0]["n"]
        return {"live": self.live, "mode": "Live Meko" if self.live else "Local Emulated Datapack",
            "base_url": self.base_url, "token_configured": bool(self.token), "last_error": self.last_error, "last_success": self.last_success,
            "datapacks": packs, "pending_memories": pending,
            "pending_promotions": self._rows("SELECT COUNT(*) AS n FROM meko_links l JOIN events e ON e.id=l.event_id WHERE l.target=? AND e.namespace=? AND l.promoted=0", (self.target, SHARED))[0]["n"],
            "pending_traces": self._rows("SELECT COUNT(*) AS n FROM meko_traces WHERE namespace=? AND id NOT IN (SELECT trace_id FROM meko_trace_sync WHERE target=?)", (namespace, self.target))[0]["n"],
            "pending_retractions": self._rows("SELECT COUNT(*) AS n FROM meko_deletions WHERE target=?", (self.target,))[0]["n"],
            "promotions": self._rows("SELECT * FROM meko_promotions WHERE namespace=? ORDER BY created_at DESC", (namespace,))}

    def traces(self, namespace="demo"):
        rows = self._rows("SELECT t.*,s.conversation_id FROM meko_traces t LEFT JOIN meko_trace_sync s ON s.trace_id=t.id AND s.target=? WHERE t.namespace=? ORDER BY t.created_at DESC LIMIT 100", (self.target, namespace))
        for row in rows:
            row["details"] = json.loads(row["details"])
        return {"traces": rows}

    def remote_traces(self, namespace="demo", conversation_id=""):
        # The REST conversation thread includes Meko's actual calls/steps per turn.
        with self.lock:
            try:
                pack = self._pack(namespace)
                if conversation_id:
                    conversation_id = uuid.UUID(conversation_id).hex
                    traces = self._rows("SELECT t.operation FROM meko_trace_sync s JOIN meko_traces t ON t.id=s.trace_id WHERE s.target=? AND t.namespace=? AND REPLACE(s.conversation_id,'-','')=?", (self.target, namespace, conversation_id))
                    if any(t["operation"] == "shared_recall" for t in traces):
                        pack = self._pack(SHARED)
                path = f"/datapacks/{pack}/conversations" + ("/" + conversation_id if conversation_id else "")
                return {"data": self._rest("GET", path), "error": None}
            except (MekoError, ValueError) as exc:
                self.live, self.last_error = False, str(exc)
                return {"data": None, "error": str(exc)}

    def forget(self, request: Forget):
        with self.lock:
            events = [request.event_id]
            events += [p["shared_event_id"] for p in self._rows("SELECT shared_event_id FROM meko_promotions WHERE namespace=? AND event_id=?", (request.namespace, request.event_id))]
            if not self._rows("SELECT 1 FROM events WHERE namespace=? AND id=?", (request.namespace, request.event_id)):
                return self.engine.forget(request)
            for event_id in events:
                for imported in self._rows("SELECT * FROM meko_imports WHERE event_id=?", (event_id,)):
                    pack, memory_id = imported["remote_key"].split(":", 1)
                    row = self._rows("SELECT namespace FROM events WHERE id=?", (event_id,))
                    prefix = "/promoted-memories/" if row and row[0]["namespace"] == SHARED else "/memories/"
                    self._write("INSERT OR IGNORE INTO meko_deletions VALUES (?,?)", (
                        imported["target"], f"{prefix}{memory_id}?datapack_id={pack}"))
                for link in self._rows("SELECT * FROM meko_links WHERE event_id=?", (event_id,)):
                    path = f'/promoted-memories/{link["memory_id"]}' if link["promoted"] else f'/memories/{link["memory_id"]}'
                    path += f'?datapack_id={link["datapack_id"]}'
                    self._write("INSERT OR IGNORE INTO meko_deletions VALUES (?,?)", (link["target"], path))
                self._write("DELETE FROM meko_links WHERE event_id=?", (event_id,))
                if event_id != request.event_id:
                    self.engine.forget(Forget(namespace=SHARED, event_id=event_id))
            self._write("DELETE FROM meko_promotions WHERE namespace=? AND event_id=?", (request.namespace, request.event_id))
            result = self.engine.forget(request)
            self._trace(request.namespace, "forget", "Removed local source and queued remote memory retraction", {"event_id": request.event_id})
            self._auto_sync(request.namespace)
            return result
