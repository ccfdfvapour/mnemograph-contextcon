from datetime import timedelta

import pytest

from backend.memory import MemoryEngine, instant
from backend.models import Consolidate, Fact, Recall, Remember


def test_same_event_contradiction_uses_declaration_order(engine):
    engine.remember(Remember(namespace="test", content="A relocation correction", facts=[Fact(subject="Maya", predicate="lives_in", object=value) for value in ["Lisbon", "Berlin", "Kyoto"]]))
    assert [e["object"] for e in engine.graph("test", include_history=False)["edges"]] == ["Kyoto"]


def test_pending_event_visible_before_later_consolidation(engine, put, clock):
    event = put("Kyoto", auto_consolidate=False)
    clock.advance(seconds=10)
    engine.consolidate(Consolidate(namespace="test"))
    response = engine.recall(Recall(namespace="test", query="Kyoto", known_at=instant(event["recorded_at"])))
    assert response["results"][0]["tier"] == "episodic"
    assert response["results"][0]["event_id"] == event["event_id"]


def test_restart_recorded_time_remains_monotonic_for_episodes(tmp_path, clock):
    path = tmp_path / "clock.db"
    first = MemoryEngine(path, clock=clock)
    recorded = first.remember(Remember(content="an episode", facts=[]))["recorded_at"]
    first.close()
    clock.value -= timedelta(days=1)
    second = MemoryEngine(path, clock=clock)
    try:
        result = second.remember(Remember(content="another episode", facts=[]))
        assert result["recorded_at"] > recorded
    finally:
        second.close()


def test_benchmark_semantics_reproducible_across_fresh_databases():
    from backend.benchmark import run_benchmark
    first, second = run_benchmark(), run_benchmark()
    for name in ["recall_at_k", "contradiction_update_accuracy", "token_compression_ratio", "retrieved_tokens"]:
        assert first[name] == second[name]
    assert [c["retrieved_labels"] for c in first["cases"]] == [c["retrieved_labels"] for c in second["cases"]]


def test_current_message_is_available_to_stateless_comparator(client):
    response = client.post("/api/chat", json={"message":"I live in Kyoto. Where do I live?"}).json()
    assert "Kyoto" in response["memory_off"]["answer"]
    assert "Kyoto" in response["memory_on"]["answer"]
    assert client.get("/api/state").json()["event_count"] == 0


def test_mcp_batches_and_notifications(client):
    response = client.post("/mcp", json=[{"jsonrpc":"2.0","id":1,"method":"ping"}, {"jsonrpc":"2.0","method":"notifications/initialized"}, {"jsonrpc":"2.0","id":2,"method":"tools/list"}])
    assert [r["id"] for r in response.json()] == [1, 2]
    assert client.post("/mcp", json=[{"jsonrpc":"2.0","method":"notifications/initialized"}]).status_code == 202
    assert client.post("/mcp", json={"jsonrpc":"2.0","id":42,"result":{}}).status_code == 202
    assert client.post("/mcp", json=[{"jsonrpc":"2.0","id":1,"method":"initialize"}]).json()["error"]["code"] == -32600


def test_built_ui_and_favicon_served_by_api(client):
    assert client.get("/favicon.svg").status_code == 200
    response = client.get("/")
    assert response.status_code == 200
    assert "MnemoGraph" in response.text


def test_benchmark_small_corpus_latency_target():
    from backend.benchmark import run_benchmark
    # An empirical acceptance check for the supplied fixture, not a universal SLO.
    assert run_benchmark()["latency_p95_ms"] < 50


def test_graph_value_becoming_subject_has_entity_role(engine):
    engine.remember(Remember(namespace="test", content="Connected project", facts=[Fact(subject="Maya", predicate="leads", object="Aurora"), Fact(subject="Aurora", predicate="hosted_in", object="Helsinki")]))
    nodes = engine.graph("test")["nodes"]
    assert next(n for n in nodes if n["id"] == "aurora")["kind"] == "entity"


def test_buffer_capacity_is_validated():
    with pytest.raises(ValueError, match="buffer_capacity"):
        MemoryEngine(buffer_capacity=0)
