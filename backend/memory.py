"""SQLite cognitive memory with append-only bi-temporal graph revisions.

Valid time answers 'when was it true?'; recorded time answers 'what did we
know then?'. Intervals are half-open. Corrections never mutate old revisions.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .extraction import extract_facts
from .models import Audit, Consolidate, Fact, Forget, Recall, Remember
from .retrieval import cosine_scores, recency, terms, token_count

UTC = timezone.utc


def instant(value: datetime | str | None = None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).astimezone(UTC)


def stamp(value: datetime | str) -> str:
    return instant(value).isoformat(timespec="microseconds")


def key(value: str) -> str:
    return " ".join(value.casefold().split())


class MemoryEngine:
    def __init__(self, path: str | Path = ":memory:", *, clock: Callable = lambda: datetime.now(UTC), buffer_capacity: int = 8):
        if buffer_capacity < 1:
            raise ValueError("buffer_capacity must be positive")
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.buffer_capacity = buffer_capacity
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        row = self.db.execute("SELECT MAX(t) FROM (SELECT recorded_from AS t FROM edges UNION ALL SELECT recorded_at AS t FROM events)").fetchone()
        self.last_tx = instant(row[0]) if row[0] else datetime.min.replace(tzinfo=UTC)

    def close(self):
        with self.lock:
            self.db.close()

    def _tx(self) -> str:
        self.last_tx = max(instant(self.clock()), self.last_tx + timedelta(microseconds=1))
        return stamp(self.last_tx)

    def _known(self, value: datetime | None = None) -> str:
        return stamp(instant(value) if value else max(instant(self.clock()), self.last_tx))

    def remember(self, request: Remember) -> dict:
        with self.lock, self.db:
            recorded = self._tx()
            occurred = stamp(request.occurred_at or self.clock())
            facts = request.facts if request.facts is not None else extract_facts(request.content)
            for fact in facts:
                if fact.valid_to and stamp(fact.valid_to) <= stamp(fact.valid_from or occurred):
                    raise ValueError("valid_to must be after valid_from (or occurred_at)")
            event_id = str(uuid.uuid4())
            self.db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,0,?,?)", (
                event_id, request.namespace, request.session_id, request.content, occurred, recorded,
                json.dumps(request.metadata), json.dumps([f.model_dump(mode="json") for f in facts]),
            ))
            self.db.execute("INSERT INTO working VALUES (?,?,?)", (event_id, request.namespace, recorded))
            self.db.execute("DELETE FROM working WHERE namespace=? AND event_id NOT IN (SELECT event_id FROM working WHERE namespace=? ORDER BY inserted_at DESC LIMIT ?)", (request.namespace, request.namespace, self.buffer_capacity))
            result = self._consolidate(request.namespace, recorded) if request.auto_consolidate else {"processed_events": 0, "facts_created": 0}
            return {"event_id": event_id, "recorded_at": recorded, "occurred_at": occurred, **result}

    def _consolidate(self, namespace: str, recorded: str) -> dict:
        rows = self.db.execute("SELECT * FROM events WHERE namespace=? AND consolidated=0 ORDER BY recorded_at,id", (namespace,)).fetchall()
        pairs = set()
        count = 0
        for row in rows:
            facts = [Fact.model_validate(f) for f in json.loads(row["supplied_facts"] or "[]")]
            for fact in facts:
                subject_key = key(fact.subject)
                predicate = re.sub(r"\s+", "_", key(fact.predicate))
                self.db.execute("INSERT INTO assertions VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                    str(uuid.uuid4()), row["id"], namespace, fact.subject, subject_key, predicate,
                    fact.object, key(fact.object), stamp(fact.valid_from or row["occurred_at"]),
                    stamp(fact.valid_to) if fact.valid_to else None, recorded,
                ))
                pairs.add((subject_key, predicate))
                count += 1
            self.db.execute("UPDATE events SET consolidated=1 WHERE id=?", (row["id"],))
        for subject_key, predicate in sorted(pairs):
            self._rebuild_pair(namespace, subject_key, predicate, recorded)
        return {"processed_events": len(rows), "facts_created": count}

    def consolidate(self, request: Consolidate) -> dict:
        with self.lock, self.db:
            return self._consolidate(request.namespace, self._tx())

    def _rebuild_pair(self, namespace: str, subject_key: str, predicate: str, recorded: str):
        rows = self.db.execute("SELECT * FROM assertions WHERE namespace=? AND subject_key=? AND predicate=? ORDER BY valid_from,recorded_at,rowid", (namespace, subject_key, predicate)).fetchall()
        # Last learned assertion wins on equal valid_from. Retain losing assertions
        # as zero-width superseded revisions for inspection and audit.
        winners = {}
        for row in rows:
            winners[row["valid_from"]] = row
        timeline = list(winners.values())
        self.db.execute("UPDATE edges SET recorded_to=? WHERE namespace=? AND subject_key=? AND predicate=? AND recorded_to IS NULL", (recorded, namespace, subject_key, predicate))
        bounds = {}
        for index, row in enumerate(timeline):
            next_row = timeline[index + 1] if index + 1 < len(timeline) else None
            end = row["valid_to"]
            successor = None
            if next_row and (end is None or next_row["valid_from"] < end):
                end = next_row["valid_from"]
                successor = next_row["id"]
            bounds[row["id"]] = (end, successor)
        for row in rows:
            end, successor = bounds.get(row["id"], (row["valid_from"], winners[row["valid_from"]]["id"]))
            self.db.execute("INSERT INTO edges(assertion_id,namespace,subject,subject_key,predicate,object,object_key,event_id,valid_from,valid_to,recorded_from,superseded_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
                row["id"], namespace, row["subject"], subject_key, predicate, row["object"], row["object_key"],
                row["event_id"], row["valid_from"], end, recorded, successor,
            ))

    def _edges(self, namespace: str, as_of: str, known_at: str, include_history: bool = False) -> list[dict]:
        rows = self.db.execute("SELECT * FROM edges WHERE namespace=? AND recorded_from<=? AND (recorded_to IS NULL OR recorded_to>?) ORDER BY valid_from,revision_id", (namespace, known_at, known_at)).fetchall()
        result = []
        for row in rows:
            edge = dict(row)
            active = edge["valid_from"] <= as_of and (edge["valid_to"] is None or as_of < edge["valid_to"])
            edge["status"] = "active" if active else ("scheduled" if as_of < edge["valid_from"] else "superseded" if edge["superseded_by"] else "expired")
            if active or include_history:
                edge["id"] = edge["assertion_id"]
                edge["text"] = f'{edge["subject"]} {edge["predicate"].replace("_", " ")} {edge["object"]}'
                result.append(edge)
        return result

    def graph(self, namespace="demo", *, as_of=None, known_at=None, include_history=True) -> dict:
        with self.lock:
            valid, known = stamp(as_of or self.clock()), self._known(known_at)
            edges = self._edges(namespace, valid, known, include_history)
            nodes = {}
            for edge in edges:
                for label, kind in ((edge["subject"], "entity"), (edge["object"], "value")):
                    node_id = key(label)
                    nodes.setdefault(node_id, {"id": node_id, "label": label, "kind": kind, "active": False})
                    if kind == "entity":
                        nodes[node_id]["kind"] = "entity"
                    nodes[node_id]["active"] |= edge["status"] == "active"
                edge["source"] = edge["subject_key"]
                edge["target"] = edge["object_key"]
            return {"nodes": list(nodes.values()), "edges": edges, "as_of": valid, "known_at": known}

    def recall(self, request: Recall) -> dict:
        start = time.perf_counter()
        with self.lock:
            valid, known = stamp(request.as_of or self.clock()), self._known(request.known_at)
            edges = self._edges(request.namespace, valid, known)
            documents = [{"id": "fact:" + e["id"], "event_id": e["event_id"], "fact_id": e["id"], "text": e["text"], "tier": "knowledge", "occurred_at": e["valid_from"], "subject": e["subject"], "predicate": e["predicate"], "object": e["object"], "subject_key": e["subject_key"], "object_key": e["object_key"], "valid_from": e["valid_from"], "valid_to": e["valid_to"]} for e in edges]
            # Once consolidated, factual episodes are represented by their valid
            # graph edges, preventing obsolete raw prose from leaking into recall.
            rows = self.db.execute("SELECT e.* FROM events e WHERE namespace=? AND occurred_at<=? AND recorded_at<=? AND NOT EXISTS (SELECT 1 FROM assertions a WHERE a.event_id=e.id AND a.recorded_at<=?) ORDER BY recorded_at,id", (request.namespace, valid, known, known)).fetchall()
            documents.extend({"id": "episode:" + r["id"], "event_id": r["id"], "fact_id": None, "text": r["content"], "tier": "episodic", "occurred_at": r["occurred_at"]} for r in rows)
            words = terms(request.query, semantic=False)
            lexical = {}
            if words:
                # Tokenize first; never expose user input as an FTS expression.
                match = " OR ".join('"' + w.replace('"', '""') + '"' for w in words)
                hits = self.db.execute("SELECT event_id, bm25(event_fts) AS rank FROM event_fts WHERE event_fts MATCH ? AND namespace=?", (match, request.namespace)).fetchall()
                lexical = {r["event_id"]: max(0, -r["rank"]) for r in hits}
            maximum = max(lexical.values(), default=1) or 1
            cosines = cosine_scores(request.query, [d["text"] for d in documents])
            for doc, cosine in zip(documents, cosines):
                lexical_score = lexical.get(doc["event_id"], 0) / maximum
                # Only grant event-level BM25 to matching fact text. A multi-fact
                # source event must not make all its facts lexical matches.
                if not set(terms(request.query)) & set(terms(doc["text"])):
                    lexical_score = 0
                decay = recency(instant(doc["occurred_at"]), instant(valid), request.half_life_days)
                doc["scores"] = {"bm25": lexical_score, "cosine": cosine, "recency": decay, "graph": 0.0}
                doc["score"] = (0.55 * lexical_score + 0.45 * cosine) * (0.35 + 0.65 * decay)
            if request.graph_expansion:
                # Seeds are frozen before expansion: this is exactly one hop.
                seeds = sorted((d for d in documents if d["tier"] == "knowledge" and d["score"] > 0), key=lambda d: (-d["score"], d["text"].casefold(), d["occurred_at"], d["id"]))[:2]
                seed_ids = {d["id"] for d in seeds}
                for doc in documents:
                    if doc["tier"] != "knowledge" or doc["id"] in seed_ids:
                        continue
                    endpoints = {doc["subject_key"], doc["object_key"]}
                    strength = max((s["score"] for s in seeds if endpoints & {s["subject_key"], s["object_key"]}), default=0)
                    doc["scores"]["graph"] = 0.20 * strength * doc["scores"]["recency"]
                    doc["score"] += doc["scores"]["graph"]
            selected = sorted((d for d in documents if d["score"] > 0), key=lambda d: (-d["score"], d["text"].casefold(), d["occurred_at"], d["id"]))[:request.k]
            context, context_ids = [], []
            for doc in selected:
                line = f'[{doc["id"]}] {doc["text"]}'
                if token_count("\n".join(context + [line])) <= request.token_budget:
                    context.append(line)
                    context_ids.append(doc["id"])
            for doc in selected:
                doc.pop("subject_key", None)
                doc.pop("object_key", None)
            text = "\n".join(context)
            return {"results": selected, "context": text, "context_ids": context_ids, "context_tokens": token_count(text), "token_budget": request.token_budget, "latency_ms": round((time.perf_counter() - start) * 1000, 3), "as_of": valid, "known_at": known, "retrieval": "FTS5 BM25 + sparse TF-IDF cosine + half-life recency + 1-hop graph"}

    def forget(self, request: Forget) -> dict:
        with self.lock, self.db:
            row = self.db.execute("SELECT id FROM events WHERE id=? AND namespace=?", (request.event_id, request.namespace)).fetchone()
            if not row:
                return {"forgotten": False, "event_id": request.event_id}
            pairs = self.db.execute("SELECT DISTINCT subject_key,predicate FROM assertions WHERE event_id=?", (request.event_id,)).fetchall()
            # Remove derived snapshots too; no stale successor IDs or historical
            # reconstruction may retain the forgotten source's information.
            for pair in pairs:
                self.db.execute("DELETE FROM edges WHERE namespace=? AND subject_key=? AND predicate=?", (request.namespace, pair[0], pair[1]))
            self.db.execute("DELETE FROM events WHERE id=?", (request.event_id,))
            recorded = self._tx()
            for pair in pairs:
                self._rebuild_pair(request.namespace, pair[0], pair[1], recorded)
            return {"forgotten": True, "event_id": request.event_id, "scope": "event, working buffer, FTS, assertions and affected graph revision history"}

    def audit_contradictions(self, request: Audit) -> dict:
        with self.lock:
            rows = self.db.execute("""SELECT old.*, new.object AS replacement, new.event_id AS replacement_event_id,
                new.valid_from AS replacement_valid_from FROM edges old JOIN assertions new ON old.superseded_by=new.id
                WHERE old.namespace=? AND old.recorded_to IS NULL AND old.object_key<>new.object_key
                ORDER BY old.valid_to,old.revision_id""", (request.namespace,)).fetchall()
            conflicts = [{"subject": r["subject"], "predicate": r["predicate"], "previous": r["object"], "replacement": r["replacement"], "valid_to": r["valid_to"], "recorded_at": r["recorded_from"], "previous_event_id": r["event_id"], "replacement_event_id": r["replacement_event_id"], "status": "resolved", "rule": "latest effective assertion supersedes overlapping value"} for r in rows]
            # By construction, canonical graph intervals for a functional relation
            # never overlap. This SQL verifies that invariant rather than assuming it.
            unresolved = self.db.execute("""SELECT COUNT(*) FROM edges a JOIN edges b ON a.namespace=b.namespace
                AND a.subject_key=b.subject_key AND a.predicate=b.predicate AND a.revision_id<b.revision_id
                WHERE a.namespace=? AND a.recorded_to IS NULL AND b.recorded_to IS NULL
                AND a.valid_from<COALESCE(b.valid_to,'9999') AND b.valid_from<COALESCE(a.valid_to,'9999')
                AND (a.valid_to IS NULL OR a.valid_from<a.valid_to) AND (b.valid_to IS NULL OR b.valid_from<b.valid_to)
                AND a.object_key<>b.object_key""", (request.namespace,)).fetchone()[0]
            return {"contradictions": conflicts, "resolved_count": len(conflicts), "unresolved_count": unresolved}

    def state(self, namespace="demo") -> dict:
        with self.lock:
            rows = self.db.execute("SELECT e.*, EXISTS(SELECT 1 FROM working w WHERE w.event_id=e.id) AS in_working FROM events e WHERE namespace=? ORDER BY recorded_at DESC,id DESC", (namespace,)).fetchall()
            graph = self.graph(namespace)
            return {"namespace": namespace, "working_capacity": self.buffer_capacity,
                    "working_count": sum(r["in_working"] for r in rows), "event_count": len(rows),
                    "pending_count": sum(not r["consolidated"] for r in rows),
                    "active_edges": sum(e["status"] == "active" for e in graph["edges"]),
                    "superseded_edges": sum(e["status"] == "superseded" for e in graph["edges"]),
                    "events": [{k: r[k] for k in ("id", "content", "session_id", "occurred_at", "recorded_at", "consolidated", "in_working")} for r in rows[:100]]}
