"""HTTP-mocked integration against Meko's published REST/MCP wire shapes.

The fake rejects invented routes, missing envelopes and wrong authorization. No
Meko process, credentials, internet access or embedding model is needed to test.
"""
import json
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.memory import MemoryEngine
from backend.meko_adapter import FORMAT, SHARED, MekoAdapter
from backend.models import Consolidate, Fact, Forget, Recall, Remember


class MekoHTTP:
    def __init__(self, token="test-token"):
        self.token = token
        self.packs = {}
        self.memories = {}
        self.promoted = {}
        self.conversations = {}
        self.turns = {}
        self.requests = []
        self.offline = False
        self.fail_promotion = False
        self.lose_promotion_reply = False
        self.page_size = 100

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self.handle))

    def handle(self, request):
        self.requests.append(request)
        if self.offline:
            raise httpx.ConnectError("secret test-token must never be shown", request=request)
        expected = "Bearer " + self.token if self.token else None
        assert request.headers.get("authorization") == expected
        assert request.url.host == "meko.test"
        path = request.url.path
        body = json.loads(request.content) if request.content else None

        def ok(data, code=200):
            return httpx.Response(code, json={"data": data, "error": None})

        if path == "/mcp":
            assert "text/event-stream" in request.headers["accept"]
            assert body["method"] == "tools/call"
            tool, args = body["params"]["name"], body["params"]["arguments"]
            assert args["datapack_id"] in self.packs
            if tool == "conversation_create":
                key = (args["datapack_id"], args["agent_id"], args["session_id"])
                result = self.conversations.setdefault(key, {"id": uuid.uuid4().hex, **args})
            elif tool == "conversation_add_message":
                assert args["conversation_id"] in {c["id"] for c in self.conversations.values()}
                assert isinstance(args["plan"], list) and isinstance(json.loads(args["metadata"]), dict)
                self.turns.setdefault(args["seed"], args)
                result = {"status": "accepted", "message_id": uuid.uuid4().hex, "conversation_id": args["conversation_id"]}
            else:
                raise AssertionError(f"Unexpected Meko tool {tool}")
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
                "content": [{"type": "text", "text": json.dumps(result)}], "isError": False}})
        assert path.startswith("/api/v1/")
        route = path[len("/api/v1"):]
        if route == "/datapacks":
            if request.method == "GET":
                return ok(list(self.packs.values()))
            assert request.method == "POST" and 3 <= len(body["name"]) <= 60
            pack = str(uuid.uuid4())
            self.packs[pack] = {"datapack_id": pack, "datapack_name": body["name"]}
            return ok({"datapack_id": pack, "name": body["name"]}, 201)
        if route.startswith("/datapacks/"):
            parts = route.split("/")
            pack = parts[2]
            if len(parts) == 3:
                return ok(self.packs[pack])
            if parts[3] == "memories":
                assert request.method == "POST"
                assert set(body) == {"text", "agent_id", "conversation_id"}
                # Meko's verbatim memory dedup makes a lost-response replay safe.
                found = next((m for m in self.memories.values() if m["pack"] == pack and m["data"] == body["text"]), None)
                memory_id = found["id"] if found else str(uuid.uuid4())
                self.memories[memory_id] = {"id": memory_id, "pack": pack, "data": body["text"], "agent_id": body["agent_id"]}
                return ok({"results": [{"id": memory_id, "memory": body["text"], "event": "ADD"}]})
            if parts[3] == "search":
                assert body["query"] and body["conversation_id"]
                return ok({"results": {"memory": [], "knowledge_base": [], "conversation": {"hits": [], "thread": []}}})
            if parts[3] == "conversations":
                if len(parts) == 4:
                    return ok({"conversations": list(self.conversations.values()), "has_more": False})
                return ok({"messages": [{"reasoning": t["reasoning"], "plan": t["plan"], "calls": [{"tool": "memory_add", "ok": True}]} for t in self.turns.values() if t["conversation_id"] == parts[4]]})
        if route in ("/memories", "/promoted-memories") and request.method == "GET":
            pack = request.url.params["datapack_id"]
            records = self.promoted if route == "/promoted-memories" else self.memories
            rows = [m for m in records.values() if m["pack"] == pack][::-1]
            page = int(request.url.params["page"])
            size = min(int(request.url.params["page_size"]), self.page_size)
            return ok({"promoted_memories" if route == "/promoted-memories" else "memories": rows[(page-1)*size:page*size],
                "page": page, "total_pages": max(1, (len(rows)+size-1)//size), "total": len(rows)})
        if route == "/promote-memories":
            assert set(body) == {"datapack_id", "agent_id", "memory_ids"}
            if self.fail_promotion:
                return httpx.Response(503, json={"data": None, "error": {"code": "CONTEXT_ENGINE_NOT_READY"}})
            inserted, missing = [], []
            for memory_id in body["memory_ids"]:
                if memory_id in self.memories:
                    memory = self.memories.pop(memory_id)
                    assert memory["pack"] == body["datapack_id"]
                    self.promoted[memory_id] = memory
                    inserted.append(memory_id)
                else:
                    missing.append(memory_id)
            if self.lose_promotion_reply:
                self.lose_promotion_reply = False
                raise httpx.ReadTimeout("response lost", request=request)
            return ok({"inserted_ids": inserted, "updated_ids": [], "not_found_ids": missing})
        if request.method == "DELETE" and route.startswith(("/memories/", "/promoted-memories/")):
            records = self.promoted if route.startswith("/promoted") else self.memories
            records.pop(route.split("/")[-1], None)
            return ok({"deleted": True})
        raise AssertionError(f"Unspecified Meko API route: {request.method} {route}")


@pytest.fixture
def remote():
    return MekoHTTP()


@pytest.fixture
def adapter(remote):
    layer = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="test-token", client=remote.client())
    yield layer
    layer.close()


def private(layer, city="Kyoto", namespace="agent-a"):
    return layer.remember(Remember(namespace=namespace, content=f"Maya lives in {city}.", facts=[Fact(subject="Maya", predicate="lives_in", object=city)]))["event_id"]


def promote(layer, event_id, namespace="agent-a"):
    return layer.promote(namespace, event_id, "agent-b", "Verified against current deployment record", True)


def test_defaults_and_environment(monkeypatch):
    for name in ("MEKO_BASE_URL", "MEKO_TOKEN", "MEKO_DATAPACK_ID"):
        monkeypatch.delenv(name, raising=False)
    layer = MekoAdapter(MemoryEngine())
    assert layer.base_url == "http://127.0.0.1:7778"
    assert layer.status()["mode"] == "Local Emulated Datapack"
    layer.close()
    pack = str(uuid.uuid4())
    monkeypatch.setenv("MEKO_BASE_URL", "https://cloud.example/api/v1/")
    monkeypatch.setenv("MEKO_TOKEN", "from-env")
    monkeypatch.setenv("MEKO_DATAPACK_ID", pack)
    layer = MekoAdapter(MemoryEngine())
    assert layer.base_url == "https://cloud.example" and layer.token == "from-env" and layer.datapack_id == pack
    assert "from-env" not in json.dumps(layer.status())
    layer.close()


def test_private_datapack_sync_auth_and_idempotency(adapter, remote):
    event = private(adapter)
    assert adapter.live and len(remote.memories) == 1
    memory = next(iter(remote.memories.values()))
    document = json.loads(memory["data"])
    assert document["format"] == FORMAT and document["event_id"] == event
    assert document["facts"][0]["object"] == "Kyoto"
    assert document["occurred_at"] and document["recorded_at"]
    assert len(remote.packs) == 2 and not remote.promoted
    adapter.sync("agent-a")
    assert len(remote.memories) == 1 and adapter.state("agent-a")["event_count"] == 1
    assert adapter.status("agent-a")["pending_memories"] == 0
    assert all(r.headers["authorization"] == "Bearer test-token" for r in remote.requests)


def test_token_optional_for_meko_auth_none(remote):
    remote.token = ""
    layer = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="", client=remote.client())
    try:
        private(layer)
        assert layer.live
        assert all("authorization" not in r.headers for r in remote.requests)
    finally:
        layer.close()


def test_configured_shared_datapack(adapter, remote):
    pack = str(uuid.uuid4())
    remote.packs[pack] = {"datapack_id": pack, "datapack_name": "Team"}
    layer = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="test-token", datapack_id=pack, client=remote.client())
    try:
        event = private(layer)
        promote(layer, event)
        assert next(iter(remote.promoted.values()))["pack"] == pack
        assert len(remote.packs) == 2  # supplied Shared + one isolated Private
    finally:
        layer.close()


def test_verified_private_to_shared_multi_agent_promotion(adapter, remote):
    event = private(adapter)
    assert not adapter.shared_recall(Recall(namespace="agent-b", query="Maya lives"))["results"]
    first = promote(adapter, event)
    second = promote(adapter, event)
    assert first["id"] == second["id"]
    assert len(remote.promoted) == 1 and len(remote.memories) == 1
    shared = next(iter(remote.promoted.values()))
    private_pack = next(iter(remote.memories.values()))["pack"]
    assert shared["pack"] != private_pack
    metadata = json.loads(shared["data"])["metadata"]
    assert metadata["source_agent"] == "agent-a" and metadata["reviewer"] == "agent-b" and metadata["verified"]
    assert adapter.shared_recall(Recall(namespace="agent-b", query="Maya lives"))["results"][0]["object"] == "Kyoto"
    assert not adapter.recall(Recall(namespace="agent-b", query="Maya lives"))["results"]
    assert any(r.url.path.endswith("/search") for r in remote.requests)


@pytest.mark.parametrize("verified,reviewer,verification", [(False,"agent-b","checked"), (True,"agent-a","checked"), (True,"agent-b"," ")])
def test_promotion_requires_explicit_independent_verification(adapter, verified, reviewer, verification):
    event = private(adapter)
    with pytest.raises(ValueError):
        adapter.promote("agent-a", event, reviewer, verification, verified)
    assert adapter.state(SHARED)["event_count"] == 0


def test_cross_namespace_staged_and_stale_promotion_rejected(adapter):
    event = private(adapter)
    with pytest.raises(ValueError):
        promote(adapter, event, namespace="other")
    private(adapter, "Seoul")
    with pytest.raises(ValueError, match="Historical"):
        promote(adapter, event)
    staged = adapter.remember(Remember(namespace="agent-a", content="A staged episode", auto_consolidate=False))["event_id"]
    with pytest.raises(ValueError, match="consolidated"):
        promote(adapter, staged)
    with pytest.raises(ValueError, match="explicit"):
        adapter.remember(Remember(namespace=SHARED, content="unreviewed"))


def test_decision_traces_conversation_seed_and_native_view(adapter, remote):
    event = private(adapter)
    adapter.recall(Recall(namespace="agent-a", query="Maya"))
    promote(adapter, event)
    adapter.sync("agent-a")
    traces = adapter.traces("agent-a")["traces"]
    assert {t["operation"] for t in traces} >= {"remember", "recall", "promote"}
    recall = next(t for t in traces if t["operation"] == "recall")
    assert recall["details"]["context_ids"] and recall["details"]["as_of"] and recall["details"]["known_at"]
    assert all(t["conversation_id"] for t in traces)
    search = next(json.loads(r.content) for r in remote.requests if r.url.path.endswith("/search"))
    assert search["conversation_id"] == recall["conversation_id"]
    count = len(remote.turns)
    adapter.sync("agent-a")
    assert len(remote.turns) == count
    native = adapter.remote_traces("agent-a", traces[0]["conversation_id"])
    assert native["data"]["messages"][0]["calls"][0]["tool"] == "memory_add"


def test_offline_fallback_and_replay_survive_restart(tmp_path, remote):
    path = tmp_path / "offline.db"
    remote.offline = True
    layer = MekoAdapter(MemoryEngine(path), base_url="http://meko.test", token="test-token", client=remote.client())
    event = private(layer)
    promote(layer, event)
    assert not layer.live
    assert layer.shared_recall(Recall(namespace="agent-b", query="Maya"))["results"]
    assert "test-token" not in json.dumps(layer.status("agent-a"))
    layer.close()
    remote.offline = False
    layer = MekoAdapter(MemoryEngine(path), base_url="http://meko.test", token="test-token", client=remote.client())
    try:
        assert layer.sync("agent-a")["live"]
        assert len(remote.promoted) == 1 and len(remote.memories) == 1
        assert any(t["operation"] == "promote" for t in layer.traces("agent-a")["traces"])
    finally:
        layer.close()


@pytest.mark.parametrize("kind", ["timeout", "401", "503", "bad-json", "api-error", "bad-envelope", "mcp-error"])
def test_transport_and_protocol_failures_keep_local_memories(kind):
    def handler(request):
        if kind == "timeout":
            raise httpx.ReadTimeout("secret", request=request)
        if kind.isdigit():
            return httpx.Response(int(kind), json={"error": {"message": "secret"}})
        if kind == "bad-json":
            return httpx.Response(200, text="not JSON")
        if kind == "api-error":
            return httpx.Response(200, json={"data": None, "error": {"code": "not_ready"}})
        if kind == "mcp-error":
            return httpx.Response(200, json={"error": {"code": -32602}})
        return httpx.Response(200, json={"unexpected": []})
    layer = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="secret", client=httpx.Client(transport=httpx.MockTransport(handler)))
    try:
        private(layer)
        assert layer.recall(Recall(namespace="agent-a", query="Maya"))["results"][0]["object"] == "Kyoto"
        assert not layer.live and "secret" not in json.dumps(layer.status())
    finally:
        layer.close()


def test_partial_promotion_retry_and_lost_reply(adapter, remote):
    event = private(adapter)
    remote.fail_promotion = True
    promote(adapter, event)
    assert not adapter.live and len(remote.promoted) == 0
    assert adapter.state(SHARED)["event_count"] == 1
    remote.fail_promotion = False
    remote.lose_promotion_reply = True
    assert not adapter.sync("agent-a")["live"]
    assert len(remote.promoted) == 1
    assert adapter.sync("agent-a")["live"]
    assert len(remote.promoted) == 1 and len(remote.memories) == 1


def test_two_instances_pull_shared_and_preserve_temporal_history(adapter, remote):
    old = private(adapter, "Lisbon")
    promote(adapter, old)
    new = private(adapter, "Kyoto")
    promote(adapter, new)
    remote.page_size = 1
    reader = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="test-token", client=remote.client())
    try:
        assert reader.sync("agent-b")["live"]
        assert reader.state("agent-a")["event_count"] == 0
        assert reader.state(SHARED)["event_count"] == 2
        assert reader.shared_recall(Recall(namespace="agent-b", query="Maya lives"))["results"][0]["object"] == "Kyoto"
        assert reader.audit_contradictions(Consolidate(namespace=SHARED))["resolved_count"] == 1
        reader.sync("agent-b")
        assert reader.state(SHARED)["event_count"] == 2
        adapter.forget(Forget(namespace="agent-a", event_id=new))
        reader.sync("agent-b")
        assert reader.shared_recall(Recall(namespace="agent-b", query="Maya lives"))["results"][0]["object"] == "Lisbon"
    finally:
        reader.close()


def test_private_restore_and_echo_prevention(adapter, remote):
    private(adapter)
    restored = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="test-token", client=remote.client())
    try:
        assert restored.sync("agent-a")["live"]
        assert restored.state("agent-a")["event_count"] == 1
        restored.sync("agent-a")
        assert len(remote.memories) == 1
    finally:
        restored.close()


def test_forget_queues_remote_retraction_offline(adapter, remote):
    event = private(adapter)
    promote(adapter, event)
    remote.offline = True
    assert adapter.forget(Forget(namespace="agent-a", event_id=event))["forgotten"]
    assert not adapter.shared_recall(Recall(namespace="agent-b", query="Maya"))["results"]
    remote.offline = False
    assert adapter.sync("agent-a")["live"]
    assert not remote.memories and not remote.promoted


def test_rest_and_mcp_use_context_layer(tmp_path, remote, monkeypatch):
    monkeypatch.setenv("MEKO_BASE_URL", "http://meko.test")
    monkeypatch.setenv("MEKO_TOKEN", "test-token")
    with TestClient(create_app(tmp_path / "api.db", meko_client=remote.client())) as client:
        result = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "remember", "arguments": {"namespace": "agent-a", "content": "I live in Kyoto."}}}).json()
        event_id = json.loads(result["result"]["content"][0]["text"])["event_id"]
        assert remote.memories
        denied = client.post("/api/meko/promote", json={"namespace":"agent-a", "event_id":event_id, "reviewer":"agent-b", "verification":"checked"})
        assert denied.status_code == 422
        assert client.post("/api/meko/promote", json={"namespace":"agent-a", "event_id":event_id, "reviewer":"agent-b", "verification":"checked", "verified":True}).status_code == 200
        shared = client.post("/api/meko/shared-recall", json={"namespace":"agent-b", "query":"live"}).json()
        assert shared["results"][0]["object"] == "Kyoto"
        assert client.get("/api/meko/status?namespace=agent-a").json()["live"]
        assert client.get("/api/meko/traces?namespace=agent-a").json()["traces"]
        assert client.get("/api/meko/conversations?namespace=agent-a").json()["data"]
        assert client.get("/api/meko/status?namespace=../bad").status_code == 422
        assert client.post("/api/meko/sync", json={"namespace":"agent-a"}).json()["live"]


def test_chat_conversation_stores_real_turn_and_citations(tmp_path, remote, monkeypatch):
    monkeypatch.setenv("MEKO_BASE_URL", "http://meko.test")
    monkeypatch.setenv("MEKO_TOKEN", "test-token")
    with TestClient(create_app(tmp_path / "chat.db", meko_client=remote.client())) as client:
        client.post("/api/chat", json={"namespace":"agent-a", "session_id":"first", "message":"I live in Kyoto."})
        result = client.post("/api/chat", json={"namespace":"agent-a", "session_id":"second", "message":"Where do I live?"}).json()
        turn = next(t for t in remote.turns.values() if t["input"] == "Where do I live?")
        assert turn["output"] == result["memory_on"]["answer"] and "Kyoto" in turn["output"]
        assert json.loads(turn["metadata"])["context_ids"]
        conversation = next(c for c in remote.conversations.values() if c["id"] == turn["conversation_id"])
        assert conversation["session_id"].endswith(":agent-a:second")


def test_zero_setup_never_waits_for_network(monkeypatch):
    for name in ("MEKO_BASE_URL", "MEKO_TOKEN", "MEKO_DATAPACK_ID"):
        monkeypatch.delenv(name, raising=False)
    def network_forbidden(request):
        raise AssertionError("Zero-setup operations must be local")
    layer = MekoAdapter(MemoryEngine(), client=httpx.Client(transport=httpx.MockTransport(network_forbidden)))
    try:
        event = private(layer)
        promote(layer, event)
        assert layer.shared_recall(Recall(namespace="agent-b", query="Maya"))["results"]
        assert layer.status("agent-a")["pending_memories"] == 2
    finally:
        layer.close()


@pytest.mark.parametrize("reply", [
    {"result": {"isError": True, "content": []}},
    {"result": {"content": [{"type": "text", "text": '{"error":"agent_id_mismatch"}'}]}},
    {"result": {"content": [{"type": "text", "text": "Error: invalid metadata"}]}},
    {"result": {"content": []}},
    {"result": "invalid"},
])
def test_mcp_tool_failures_are_offline_not_false_live(reply, remote):
    def handler(request):
        if request.url.path == "/mcp":
            return httpx.Response(200, json={"jsonrpc":"2.0", "id":"1", **reply})
        return remote.handle(request)
    layer = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="test-token", client=httpx.Client(transport=httpx.MockTransport(handler)))
    try:
        private(layer)
        assert not layer.live
        assert layer.state("agent-a")["event_count"] == 1
        assert layer.status("agent-a")["pending_memories"] == 1
    finally:
        layer.close()


def test_imported_private_forget_retracts_remote(adapter, remote):
    private(adapter)
    replica = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="test-token", client=remote.client())
    try:
        replica.sync("agent-a")
        event = replica.state("agent-a")["events"][0]["id"]
        replica.forget(Forget(namespace="agent-a", event_id=event))
        replica.sync("agent-a")
        assert not remote.memories and not replica.state("agent-a")["events"]
    finally:
        replica.close()


def test_same_effective_time_corrections_replay_in_learned_order(adapter, remote):
    for city in ("Lisbon", "Kyoto"):
        event = adapter.remember(Remember(namespace="agent-a", content=f"Maya lives in {city}.",
            occurred_at="2026-01-01T00:00:00Z", facts=[Fact(subject="Maya", predicate="lives_in", object=city)]))["event_id"]
        promote(adapter, event)
    replica = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="test-token", client=remote.client())
    try:
        before_sync = replica.engine.clock()
        replica.sync("agent-b")
        assert replica.shared_recall(Recall(namespace="agent-b", query="Maya"))["results"][0]["object"] == "Kyoto"
        assert not replica.engine.recall(Recall(namespace=SHARED, query="Maya", known_at=before_sync))["results"]
    finally:
        replica.close()


def test_unverified_and_foreign_shared_documents_are_not_injected(adapter, remote):
    event = private(adapter)
    promote(adapter, event)
    memory = next(iter(remote.promoted.values()))
    unverified = json.loads(memory["data"])
    unverified["metadata"]["verified"] = False
    unverified["event_id"] = str(uuid.uuid4())
    for text in ("arbitrary foreign prose", json.dumps(unverified), '{"format":"mnemograph.event.v1","metadata":"invalid"}'):
        item = {"id":str(uuid.uuid4()), "pack":memory["pack"], "data":text}
        remote.promoted[item["id"]] = item
    replica = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="test-token", client=remote.client())
    try:
        assert replica.sync("agent-b")["live"]
        assert replica.state(SHARED)["event_count"] == 1
    finally:
        replica.close()


def test_failed_pagination_does_not_delete_imported_context(adapter, remote):
    promote(adapter, private(adapter))
    promote(adapter, private(adapter, "Kyoto"))
    replica = MekoAdapter(MemoryEngine(), base_url="http://meko.test", token="test-token", client=remote.client())
    try:
        replica.sync("agent-b")
        assert replica.state(SHARED)["event_count"] == 2
        remote.page_size = 1
        original = replica.client
        def handler(request):
            if request.url.path.endswith("/promoted-memories") and request.url.params.get("page") == "2":
                return httpx.Response(503, json={"error": {"code":"UNAVAILABLE"}})
            return remote.handle(request)
        replica.client = httpx.Client(transport=httpx.MockTransport(handler))
        original.close()
        assert not replica.sync("agent-b")["live"]
        assert replica.state(SHARED)["event_count"] == 2
    finally:
        replica.close()


def test_shared_recall_trace_uses_shared_search_conversation(adapter, remote):
    promote(adapter, private(adapter))
    adapter.shared_recall(Recall(namespace="agent-b", query="Maya"))
    adapter.sync("agent-b")
    trace = next(t for t in adapter.traces("agent-b")["traces"] if t["operation"] == "shared_recall")
    search = [r for r in remote.requests if r.url.path.endswith("/search")][-1]
    assert json.loads(search.content)["conversation_id"] == trace["conversation_id"]
    assert adapter.remote_traces("agent-b", trace["conversation_id"])["data"]["messages"]
    assert remote.requests[-1].url.path.split("/")[4] == search.url.path.split("/")[4]
