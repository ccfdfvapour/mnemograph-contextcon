"""Grounded offline response adapter, deliberately not a simulated LLM."""
import re
import time

from .memory import MemoryEngine
from .models import Chat, Recall, Remember
from .extraction import extract_facts


def statement(subject: str, predicate: str, value: str) -> str:
    if predicate.startswith("favorite_"):
        owner = "Your" if subject == "You" else subject + "'s"
        return f"{owner} {predicate.replace('_', ' ')} is {value}"
    verbs = {"lives_in": "live in", "works_at": "work at", "leads": "lead", "name": "are named"}
    if subject == "You" and predicate in verbs:
        return f"You {verbs[predicate]} {value}"
    return f"{subject} {predicate.replace('_', ' ')} {value}"


def chat(engine: MemoryEngine, request: Chat) -> dict:
    start = time.perf_counter()
    question = "?" in request.message or bool(re.match(r"^(where|what|who|when|how|which|do|does|did|can|tell|remind)\b", request.message, re.I))
    learned = extract_facts(request.message)
    remembered = None
    if request.remember_message and not question:
        remembered = engine.remember(Remember(namespace=request.namespace, content=request.message, session_id=request.session_id))
    recall = engine.recall(Recall(namespace=request.namespace, query=request.message, k=4))
    if not question and remembered:
        triples = "; ".join(statement(f.subject, f.predicate, f.object) for f in learned)
        on = "Saved to this session's persistent memory." + (f" Consolidated: {triples}." if triples else " Preserved as an episodic event.")
        off = "I can read this message now, but I won't retain it across sessions."
    elif question and learned:
        on = off = "From this message: " + "; ".join(statement(f.subject, f.predicate, f.object) for f in learned) + "."
    elif recall["results"]:
        direct = [r for r in recall["results"] if r["scores"]["cosine"] > 0 and r["id"] in recall["context_ids"]]
        on = ("From your persistent memory: " + "; ".join(statement(r["subject"], r["predicate"], r["object"]) if r["tier"] == "knowledge" else r["text"] for r in direct[:3]) + ".") if direct else "I don't have a matching memory within this context budget."
        off = "I don't have that information in this message. Please tell me again."
    else:
        on = "I don't have a matching memory yet. Tell me a fact, or load the demo scenario."
        off = "I don't have that information in this message. Please tell me again."
    return {"memory_on": {"answer": on, "citations": [r for r in recall["results"] if r["id"] in recall["context_ids"]], "context_tokens": recall["context_tokens"]}, "memory_off": {"answer": off, "citations": [], "context_tokens": 0}, "remembered_event_id": remembered["event_id"] if remembered else None, "latency_ms": round((time.perf_counter()-start)*1000, 3), "mode": "deterministic grounded adapter (no LLM)", "recall": recall}
