import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.main import create_app
from backend.memory import MemoryEngine
from backend.models import Remember
from fastapi.testclient import TestClient


def rpc(client, method, params=None, request_id=1):
    return client.post("/mcp", json={"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}})


def test_rest_end_to_end(client):
    assert client.get("/api/health").json()["offline"]
    old = client.post("/api/remember", json={"content": "I live in Lisbon."}).json()
    new = client.post("/api/remember", json={"content": "I live in Kyoto."}).json()
    recalled = client.post("/api/recall", json={"query": "Where do I live?"}).json()
    assert recalled["results"][0]["object"] == "Kyoto"
    assert client.get("/api/state").json()["working_count"] == 2
    assert client.post("/api/audit_contradictions", json={}).json()["resolved_count"] == 1
    assert client.post("/api/consolidate", json={}).json()["facts_created"] == 0
    client.post("/api/forget", json={"event_id": new["event_id"]})
    assert client.post("/api/recall", json={"query": "live"}).json()["results"][0]["event_id"] == old["event_id"]


@pytest.mark.parametrize("path,payload", [
    ("remember", {"content": ""}), ("remember", {"content": "   "}), ("remember", {"content": "x", "unexpected": 1}),
    ("remember", {"content": "x", "facts": [{"subject":"a", "predicate":"p", "object":"b", "valid_from":"2027-01-02", "valid_to":"2027-01-01"}]}),
    ("recall", {"query": "x", "k": 0}), ("recall", {"query": "x", "k": 51}), ("recall", {"query": "x", "half_life_days": 0}),
    ("recall", {"query": "x", "token_budget": 1}), ("recall", {"query": ""}), ("remember", {"content": "x", "namespace": "../secret"}),
])
def test_validation(client, path, payload):
    assert client.post(f"/api/{path}", json=payload).status_code == 422


def test_graph_filters_and_invalid_dates(client):
    client.post("/api/demo", json={})
    assert all(e["status"] == "active" for e in client.get("/api/graph?include_history=false").json()["edges"])
    assert client.get("/api/graph?as_of=nonsense").status_code == 422
    assert client.get("/api/graph?namespace=../bad").status_code == 422


def test_demo_idempotent_and_isolated(client):
    assert client.post("/api/demo", json={}).json()["seeded"]
    assert not client.post("/api/demo", json={}).json()["seeded"]
    assert client.get("/api/state").json()["event_count"] == 7
    assert client.get("/api/state?namespace=other").json()["event_count"] == 0


def test_chat_comparison_and_new_session_continuity(client):
    saved = client.post("/api/chat", json={"message": "I live in Kyoto.", "session_id":"one"}).json()
    assert saved["remembered_event_id"]
    response = client.post("/api/chat", json={"message":"Where do I live now?", "session_id":"two"}).json()
    assert "Kyoto" in response["memory_on"]["answer"]
    assert "Kyoto" not in response["memory_off"]["answer"]
    assert response["memory_on"]["citations"] and not response["memory_off"]["citations"]
    assert response["mode"] == "deterministic grounded adapter (no LLM)"
    assert client.get("/api/state").json()["event_count"] == 1


def test_chat_remember_toggle_and_questions_do_not_persist(client):
    client.post("/api/chat", json={"message":"I live in Kyoto.", "remember_message":False})
    client.post("/api/chat", json={"message":"Where do I live?"})
    assert client.get("/api/state").json()["event_count"] == 0


def test_mcp_initialize_discover_and_call_all_tools(client):
    init = rpc(client, "initialize", {"protocolVersion":"2025-03-26", "capabilities":{}, "clientInfo":{"name":"test","version":"1"}}).json()
    assert init["result"]["protocolVersion"] == "2025-03-26"
    listed = rpc(client, "tools/list").json()["result"]["tools"]
    assert {t["name"] for t in listed} == {"remember","recall","forget","consolidate","audit_contradictions"}
    assert all(t["inputSchema"]["type"] == "object" for t in listed)
    saved = rpc(client, "tools/call", {"name":"remember", "arguments":{"content":"I live in Kyoto."}}).json()
    event_id = json.loads(saved["result"]["content"][0]["text"])["event_id"]
    for name, arguments in [("recall", {"query":"Kyoto"}), ("consolidate", {}), ("audit_contradictions", {}), ("forget", {"event_id":event_id})]:
        response = rpc(client, "tools/call", {"name":name, "arguments":arguments}).json()
        assert not response["result"]["isError"]
        assert json.loads(response["result"]["content"][0]["text"])


@pytest.mark.parametrize("method,params,code", [("unknown",{},-32601), ("tools/call",{"name":"missing"},-32602), ("tools/call",{"name":"recall","arguments":{}},-32602), ("tools/call",{"name":[]},-32602)])
def test_mcp_errors(client, method, params, code):
    assert rpc(client, method, params).json()["error"]["code"] == code


def test_mcp_invalid_json_notifications_and_transport(client):
    assert client.post("/mcp", content="{bad").json()["error"]["code"] == -32700
    for payload in [[], None, {"id":1}, {"jsonrpc":"2.0","id":True,"method":"ping"}]:
        assert client.post("/mcp", content=json.dumps(payload)).json()["error"]["code"] == -32600
    assert client.post("/mcp", json={"jsonrpc":"2.0","method":"notifications/initialized"}).status_code == 202
    assert client.post("/mcp", json={"jsonrpc":"2.0","method":"tools/call","params":{"name":"remember","arguments":{"content":"DO NOT STORE"}}}).status_code == 202
    assert client.get("/api/state").json()["event_count"] == 0
    assert client.get("/mcp").status_code == client.delete("/mcp").status_code == 405
    assert rpc(client, "ping").json()["result"] == {}


def test_mcp_rejects_untrusted_browser_origin(client):
    assert client.post("/mcp", headers={"Origin":"https://untrusted.example"}, json={"jsonrpc":"2.0","id":1,"method":"ping"}).status_code == 403
    assert client.post("/mcp", headers={"Origin":"http://localhost:5173"}, json={"jsonrpc":"2.0","id":1,"method":"ping"}).status_code == 200


def test_sqlite_persists_across_restart(tmp_path):
    path = tmp_path / "restart.db"
    with TestClient(create_app(path)) as first:
        first.post("/api/remember", json={"content":"I live in Kyoto."})
    with TestClient(create_app(path)) as second:
        assert second.post("/api/recall", json={"query":"live"}).json()["results"][0]["object"] == "Kyoto"
        assert second.get("/api/state").json()["event_count"] == 1


def test_concurrent_remember_transactions_are_consistent(engine):
    def write(i):
        return engine.remember(Remember(namespace="threads", content=f"unique event {i}", facts=[]))["event_id"]
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(write, range(24)))
    assert len(set(ids)) == 24
    assert engine.state("threads")["event_count"] == 24
    assert engine.state("threads")["working_count"] == 3
    assert engine.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
