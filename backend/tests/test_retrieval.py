from datetime import timedelta

import pytest

from backend.memory import instant
from backend.models import Consolidate, Recall, Remember
from backend.retrieval import cosine_scores, recency, token_count


def test_recency_half_life_and_future_clamp(clock):
    assert recency(clock(), clock(), 30) == 1
    assert recency(clock()-timedelta(days=30), clock(), 30) == pytest.approx(.5)
    assert recency(clock()-timedelta(days=60), clock(), 30) == pytest.approx(.25)
    assert recency(clock()+timedelta(days=1), clock(), 30) == 1


def test_temporal_decay_changes_rank(engine, clock):
    old = engine.remember(Remember(namespace="test", content="orchid garden sunlight", facts=[], occurred_at=clock()-timedelta(days=120)))
    new = engine.remember(Remember(namespace="test", content="orchid garden sunlight", facts=[], occurred_at=clock()-timedelta(days=1)))
    response = engine.recall(Recall(namespace="test", query="orchid garden", half_life_days=10))
    assert [r["event_id"] for r in response["results"]] == [new["event_id"], old["event_id"]]
    assert response["results"][0]["scores"]["recency"] > response["results"][1]["scores"]["recency"]


def test_fts_bm25_and_sparse_cosine_both_contribute(engine, put):
    put("Kyoto")
    result = engine.recall(Recall(namespace="test", query="Maya Kyoto"))["results"][0]
    assert result["scores"]["bm25"] > 0
    assert result["scores"]["cosine"] > 0


def test_alias_recall_without_keyword_overlap(engine, put):
    put("Cedar", subject="Maya", predicate="works_at")
    response = engine.recall(Recall(namespace="test", query="employer", graph_expansion=False))
    assert response["results"][0]["object"] == "Cedar"
    assert response["results"][0]["scores"]["bm25"] == 0
    assert response["results"][0]["scores"]["cosine"] > 0


def test_graph_expansion_is_exactly_one_hop(engine, put):
    put("Beta", subject="Alpha", predicate="owns")
    put("Gamma", subject="Beta", predicate="belongs")
    put("Delta", subject="Gamma", predicate="tagged")
    without = engine.recall(Recall(namespace="test", query="Alpha", graph_expansion=False))
    with_graph = engine.recall(Recall(namespace="test", query="Alpha", graph_expansion=True))
    assert len(without["results"]) == 1
    assert {r["object"] for r in with_graph["results"]} == {"Beta", "Gamma"}
    neighbor = next(r for r in with_graph["results"] if r["object"] == "Gamma")
    assert neighbor["scores"]["graph"] > 0
    assert neighbor["scores"]["bm25"] == neighbor["scores"]["cosine"] == 0


@pytest.mark.parametrize("query", ['" OR * -', 'x\"; DROP TABLE events;--', ': NEAR(foo bar)', '() ***', '你好 京都', '🤖🧠', 'the and is'])
def test_fts_query_is_safe_and_handles_unicode(engine, put, query):
    put("京都")
    result = engine.recall(Recall(namespace="test", query=query))
    assert isinstance(result["results"], list)
    assert engine.state("test")["event_count"] == 1


def test_namespaces_isolate_all_tiers(engine, put):
    put("Kyoto", namespace="secret")
    assert engine.recall(Recall(namespace="public", query="Maya Kyoto"))["results"] == []
    assert engine.graph("public")["edges"] == []
    assert engine.state("public")["event_count"] == 0


def test_episdodic_events_survive_without_extracted_facts(engine):
    event = engine.remember(Remember(namespace="test", content="The sapphire sensor overheated.", facts=[]))
    result = engine.recall(Recall(namespace="test", query="sapphire"))
    assert result["results"][0]["event_id"] == event["event_id"]
    assert result["results"][0]["tier"] == "episodic"


def test_buffer_eviction_preserves_episodes_and_pending_consolidation(engine, put):
    for i in range(7):
        put(f"City-{i}", subject=f"Person-{i}", auto_consolidate=False)
    state = engine.state("test")
    assert state["event_count"] == state["pending_count"] == 7
    assert state["working_count"] == state["working_capacity"] == 3
    assert state["active_edges"] == 0
    assert engine.consolidate(Consolidate(namespace="test"))["facts_created"] == 7
    assert engine.state("test")["pending_count"] == 0
    assert engine.state("test")["active_edges"] == 7
    assert engine.consolidate(Consolidate(namespace="test"))["processed_events"] == 0


def test_text_extraction_consolidates_supported_grammar(engine):
    engine.remember(Remember(namespace="test", content="I live in Kyoto. I work at Cedar AI. My favorite beverage is matcha."))
    edges = engine.graph("test", include_history=False)["edges"]
    assert {(e["predicate"], e["object"]) for e in edges} == {("lives_in", "Kyoto"), ("works_at", "Cedar AI"), ("favorite_beverage", "matcha")}


def test_future_events_do_not_leak(engine, clock):
    engine.remember(Remember(namespace="test", content="secret future password", facts=[], occurred_at=clock()+timedelta(days=1)))
    assert engine.recall(Recall(namespace="test", query="password"))["results"] == []


def test_recall_respects_k(engine, put):
    for i in range(8):
        put(str(i), subject=f"Maya-{i}", predicate="owns")
    assert len(engine.recall(Recall(namespace="test", query="Maya", k=2))["results"]) == 2


def test_context_never_exceeds_budget_even_with_long_episode(engine):
    engine.remember(Remember(namespace="test", content="orchid " * 200, facts=[]))
    result = engine.recall(Recall(namespace="test", query="orchid", token_budget=32))
    assert len(result["results"]) == 1
    assert result["context_tokens"] <= 32
    assert result["context_ids"] == []  # Never cut a fact or a citation in half.


def test_context_count_includes_source_citations(engine, put):
    put("Kyoto")
    response = engine.recall(Recall(namespace="test", query="Maya lives"))
    assert response["context_tokens"] == token_count(response["context"])
    assert response["context_ids"][0] == response["results"][0]["id"]
    assert "[fact:" in response["context"]


def test_no_matches_does_not_return_recency_only_documents(engine, put):
    put("Kyoto")
    assert engine.recall(Recall(namespace="test", query="extraterrestrial zqxv"))["results"] == []


def test_tfidf_empty_and_exact_vectors():
    assert cosine_scores("anything", []) == []
    assert cosine_scores("orchid", ["orchid", "steel"])[0] == pytest.approx(1)
    assert cosine_scores("", ["orchid"]) == [0]
