import pytest

from backend.memory import instant
from backend.models import Audit, Fact, Forget, Recall, Remember


def values(engine, at=None, known=None):
    return [e["object"] for e in engine.graph("test", as_of=at, known_at=known, include_history=False)["edges"]]


def test_contradiction_supersedes_and_preserves_source(engine, put, clock):
    original = put("Lisbon")
    clock.advance(seconds=1)
    update = put("Kyoto", at="2027-01-01T10:00:00Z")
    assert values(engine) == ["Kyoto"]
    history = engine.graph("test")["edges"]
    old = next(e for e in history if e["object"] == "Lisbon")
    assert old["status"] == "superseded"
    assert old["valid_to"] == update["occurred_at"]
    assert old["superseded_by"] == next(e["id"] for e in history if e["object"] == "Kyoto")
    assert len(engine.state("test")["events"]) == 2
    assert engine.db.execute("SELECT content FROM events WHERE id=?", (original["event_id"],)).fetchone()[0].endswith("Lisbon")
    audit = engine.audit_contradictions(Audit(namespace="test"))
    assert audit["resolved_count"] == 1 and audit["unresolved_count"] == 0


def test_bitemporal_valid_and_recorded_time(engine, put, clock):
    old = put("Lisbon")
    clock.advance(seconds=10)
    correction = put("Kyoto", at="2026-12-15T10:00:00Z")
    assert values(engine, instant("2026-12-20T00:00:00Z"), instant(old["recorded_at"])) == ["Lisbon"]
    assert values(engine, instant("2026-12-20T00:00:00Z"), instant(correction["recorded_at"])) == ["Kyoto"]
    assert values(engine, instant("2026-12-10T00:00:00Z")) == ["Lisbon"]
    assert engine.db.execute("SELECT COUNT(*) FROM edges WHERE recorded_to IS NOT NULL").fetchone()[0] == 1


def test_backdated_insert_rebuilds_ordered_timeline(engine, put):
    put("Lisbon", at="2026-10-01T00:00:00Z")
    put("Kyoto", at="2027-01-01T00:00:00Z")
    put("Berlin", at="2026-11-01T00:00:00Z")
    assert values(engine, instant("2026-10-20T00:00:00Z")) == ["Lisbon"]
    assert values(engine, instant("2026-12-20T00:00:00Z")) == ["Berlin"]
    assert values(engine) == ["Kyoto"]
    assert engine.audit_contradictions(Audit(namespace="test"))["unresolved_count"] == 0


def test_half_open_interval_boundary(engine, put):
    put("Lisbon")
    put("Kyoto", at="2027-01-01T00:00:00Z")
    assert values(engine, instant("2026-12-31T23:59:59.999999Z")) == ["Lisbon"]
    assert values(engine, instant("2027-01-01T00:00:00Z")) == ["Kyoto"]


def test_same_effective_instant_latest_learned_wins(engine, put):
    put("Lisbon")
    put("Kyoto")
    assert values(engine) == ["Kyoto"]
    old = next(e for e in engine.graph("test")["edges"] if e["object"] == "Lisbon")
    assert old["valid_from"] == old["valid_to"]
    assert engine.audit_contradictions(Audit(namespace="test"))["unresolved_count"] == 0


def test_repeated_identical_fact_is_not_a_contradiction(engine, put):
    put("Kyoto")
    put("kyoto", at="2027-01-01T00:00:00Z")
    assert len(values(engine)) == 1
    assert engine.audit_contradictions(Audit(namespace="test"))["resolved_count"] == 0


def test_scheduled_changes_do_not_retire_current_fact_early(engine, put):
    put("Kyoto")
    put("Tokyo", at="2027-02-01T00:00:00Z")
    assert values(engine) == ["Kyoto"]
    assert next(e for e in engine.graph("test")["edges"] if e["object"] == "Tokyo")["status"] == "scheduled"
    assert values(engine, instant("2027-03-01T00:00:00Z")) == ["Tokyo"]


def test_expiration_and_gaps_are_respected(engine, put):
    put("Lisbon", until="2026-12-05T00:00:00Z")
    put("Kyoto", at="2027-01-01T00:00:00Z")
    assert values(engine, instant("2026-12-10T00:00:00Z")) == []
    assert engine.audit_contradictions(Audit(namespace="test"))["resolved_count"] == 0


def test_no_graph_before_recorded_time(engine, put):
    put("Kyoto")
    assert values(engine, known=instant("2026-01-01T00:00:00Z")) == []


def test_recall_does_not_leak_obsolete_raw_prose(engine, put):
    put("Lisbon", content="Maya lives in Lisbon, her preferred city.")
    put("Kyoto", at="2027-01-01T00:00:00Z")
    response = engine.recall(Recall(namespace="test", query="Maya Lisbon lives"))
    assert "Lisbon" not in response["context"]
    assert all(r.get("object") != "Lisbon" for r in response["results"])


def test_historical_recall_uses_old_valid_fact(engine, put):
    put("Lisbon")
    put("Kyoto", at="2027-01-01T00:00:00Z")
    response = engine.recall(Recall(namespace="test", query="Maya lives", as_of=instant("2026-12-15T00:00:00Z")))
    assert response["results"][0]["object"] == "Lisbon"


def test_normalized_entity_and_relation_identity(engine, put):
    put("Lisbon", subject="MAYA", predicate="Lives In")
    put("Kyoto", subject="maya", predicate="lives_in", at="2027-01-01T00:00:00Z")
    assert values(engine) == ["Kyoto"]


@pytest.mark.parametrize("until", ["2026-11-01T00:00:00Z", "2026-12-01T10:00:00Z"])
def test_invalid_effective_interval_is_atomic(engine, put, until):
    with pytest.raises(ValueError):
        put("Lisbon", until=until)
    assert engine.state("test")["event_count"] == 0


def test_timezone_aware_interval_validation():
    # Start is 09:00 UTC, end is 10:00 UTC despite the local clock values.
    fact = Fact(subject="A", predicate="p", object="B", valid_from="2027-01-01T12:00:00+03:00", valid_to="2027-01-01T10:00:00Z")
    assert fact.valid_to > fact.valid_from


def test_forget_cascades_and_rebuilds_surviving_fact(engine, put):
    old = put("Lisbon")
    new = put("Kyoto", at="2027-01-01T00:00:00Z")
    assert engine.forget(Forget(namespace="test", event_id=new["event_id"]))["forgotten"]
    assert values(engine) == ["Lisbon"]
    assert engine.db.execute("SELECT COUNT(*) FROM event_fts WHERE content MATCH 'Kyoto'").fetchone()[0] == 0
    assert not engine.db.execute("SELECT 1 FROM edges WHERE event_id=?", (new["event_id"],)).fetchone()
    assert not engine.db.execute("SELECT 1 FROM edges WHERE superseded_by IS NOT NULL").fetchone()
    assert engine.audit_contradictions(Audit(namespace="test"))["resolved_count"] == 0
    assert engine.state("test")["events"][0]["id"] == old["event_id"]


def test_forget_old_fact_keeps_current_and_removes_history(engine, put):
    old = put("Lisbon")
    put("Kyoto", at="2027-01-01T00:00:00Z")
    engine.forget(Forget(namespace="test", event_id=old["event_id"]))
    assert values(engine) == ["Kyoto"]
    assert "Lisbon" not in str(engine.graph("test"))


def test_forget_wrong_namespace_does_not_delete(engine, put):
    item = put("Kyoto")
    assert not engine.forget(Forget(namespace="other", event_id=item["event_id"]))["forgotten"]
    assert values(engine) == ["Kyoto"]


def test_forget_idempotent(engine, put):
    item = put("Kyoto")
    assert engine.forget(Forget(namespace="test", event_id=item["event_id"]))["forgotten"]
    assert not engine.forget(Forget(namespace="test", event_id=item["event_id"]))["forgotten"]
