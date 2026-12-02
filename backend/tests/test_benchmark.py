import pytest

from backend.benchmark import run_benchmark


def test_benchmark_acceptance_and_arithmetic():
    result = run_benchmark()
    assert result["event_count"] == result["session_count"] == 12
    assert result["query_count"] == len(result["cases"]) == 9
    assert result["recall_at_k"] >= .95
    assert result["contradiction_update_accuracy"] == 1
    assert result["token_compression_ratio"] > 3
    assert result["token_compression_ratio"] == pytest.approx(result["baseline_tokens"] / result["retrieved_tokens"])
    assert result["tokens_saved_fraction"] == pytest.approx(1 - result["retrieved_tokens"] / result["baseline_tokens"])
    assert result["retrieved_tokens"] == sum(c["context_tokens"] for c in result["cases"])
    assert result["latency_p50_ms"] <= result["latency_p95_ms"]
    assert result["under_50ms"] == all(c["latency_ms"] < 50 for c in result["cases"])


def test_recall_k_is_a_real_parameter():
    one, three = run_benchmark(1), run_benchmark(3)
    assert one["k"] == 1 and three["k"] == 3
    assert one["recall_at_k"] < three["recall_at_k"]
    assert one["retrieved_tokens"] < three["retrieved_tokens"]
    assert three["recall_at_k"] == sum(c["recall"] for c in three["cases"]) / three["query_count"]


def test_benchmark_endpoint_persists_results_without_polluting_memory(client):
    client.post("/api/demo", json={})
    before = client.get("/api/state").json()
    response = client.post("/api/benchmark", json={"k":3})
    assert response.status_code == 200
    result = response.json()
    assert result["recall_at_k"] == result["contradiction_update_accuracy"] == 1
    assert client.get("/api/benchmarks").json()["runs"][0]["id"] == result["id"]
    assert client.get("/api/state").json() == before
    assert client.get("/api/state?namespace=benchmark").json()["event_count"] == 0


def test_benchmark_invalid_k(client):
    assert client.post("/api/benchmark", json={"k":0}).status_code == 422
