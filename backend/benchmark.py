"""Reproducible benchmarks that never write test memories into user namespaces."""
import json
import math
import statistics
import uuid
from pathlib import Path

from .memory import MemoryEngine, instant, stamp
from .models import Fact, Recall, Remember
from .retrieval import token_count

FIXTURE = Path(__file__).with_name("fixtures") / "multi_session.json"


def run_benchmark(k: int = 3, fixture_path: Path = FIXTURE) -> dict:
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    engine = MemoryEngine(clock=lambda: instant("2027-01-17T12:00:00Z"))
    try:
        labels = {}
        for item in fixture["events"]:
            result = engine.remember(Remember(namespace="benchmark", content=item["content"], session_id=item["session"], occurred_at=instant(item["at"]), facts=[Fact(subject=s, predicate=p, object=o) for s, p, o in item["facts"]]))
            labels[item["label"]] = result["event_id"]
        cases, latencies, context_tokens = [], [], 0
        for case in fixture["queries"]:
            result = engine.recall(Recall(namespace="benchmark", query=case["query"], k=k))
            expected = {labels[label] for label in case["relevant"]}
            retrieved = {r["event_id"] for r in result["results"]}
            recall = len(expected & retrieved) / len(expected)
            cases.append({"query": case["query"], "expected_labels": case["relevant"], "retrieved_labels": [label for label, eid in labels.items() if eid in retrieved], "recall": recall, "latency_ms": result["latency_ms"], "context_tokens": result["context_tokens"]})
            latencies.append(result["latency_ms"])
            context_tokens += result["context_tokens"]
        updates = []
        active = engine.graph("benchmark", include_history=False)["edges"]
        for case in fixture["updates"]:
            matching = [e for e in active if e["subject"] == case["subject"] and e["predicate"] == case["predicate"]]
            recalled = engine.recall(Recall(namespace="benchmark", query=case["query"], k=1))["results"]
            correct = len(matching) == 1 and matching[0]["object"] == case["expected"] and bool(recalled) and recalled[0].get("object") == case["expected"]
            updates.append({**case, "actual": matching[0]["object"] if matching else None, "correct": correct})
        baseline = sum(token_count(e["content"]) for e in fixture["events"]) * len(cases)
        ordered = sorted(latencies)
        return {"id": str(uuid.uuid4()), "created_at": stamp(instant()), "fixture_as_of": stamp(engine.clock()), "dataset": fixture["name"], "dataset_description": fixture["description"], "k": k,
                "event_count": len(fixture["events"]), "session_count": len({e["session"] for e in fixture["events"]}), "query_count": len(cases),
                "recall_at_k": statistics.mean(c["recall"] for c in cases),
                "contradiction_update_accuracy": sum(c["correct"] for c in updates) / len(updates),
                "token_compression_ratio": baseline / max(1, context_tokens),
                "tokens_saved_fraction": 1 - context_tokens / max(1, baseline),
                "baseline_tokens": baseline, "retrieved_tokens": context_tokens,
                "latency_p50_ms": statistics.median(latencies), "latency_p95_ms": ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)],
                "under_50ms": all(v < 50 for v in latencies), "cases": cases, "updates": updates,
                "methodology": {"recall": "Macro average |relevant source events intersect top-K source events| / |relevant source events|.", "contradiction": "Fraction with exactly one expected active graph value AND the same value at recall rank 1.", "compression": "Full transcript lexical tokens per query / actual returned context lexical tokens, aggregated across all queries. Includes citation overhead; not an LLM tokenizer.", "latency": "In-process recall wall time only, includes lock and SQLite, excludes HTTP and rendering. Synthetic small-corpus result, not a universal latency guarantee."}}
    finally:
        engine.close()


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2))
