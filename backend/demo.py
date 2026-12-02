"""Idempotent demo seed used by the workbench's explicit Load scenario action."""
from datetime import timedelta

from .memory import MemoryEngine, instant
from .models import Fact, Remember


def seed_demo(engine: MemoryEngine, namespace: str = "demo") -> dict:
    with engine.lock:
        if engine.state(namespace)["event_count"]:
            return {"seeded": False, "reason": "Namespace already contains memories."}
        now = instant(engine.clock())
        entries = [
            (35, "01 / Introductions", "I live in Lisbon.", [("You", "lives_in", "Lisbon")]),
            (30, "02 / Work", "I work at Atlas Labs. I lead Project Aurora.", [("You", "works_at", "Atlas Labs"), ("You", "leads", "Project Aurora")]),
            (24, "03 / Infrastructure", "Project Aurora is hosted in Helsinki.", [("Project Aurora", "hosted_in", "Helsinki")]),
            (18, "04 / Preferences", "My favorite beverage is coffee.", [("You", "favorite_beverage", "coffee")]),
            (7, "05 / A new chapter", "I now live in Kyoto. My favorite beverage is matcha.", [("You", "lives_in", "Kyoto"), ("You", "favorite_beverage", "matcha")]),
            (3, "06 / Career update", "I now work at Cedar AI.", [("You", "works_at", "Cedar AI")]),
            (1, "07 / A small detail", "The Aurora launch checklist is in the blue notebook on the studio desk.", []),
        ]
        for days, session, content, facts in entries:
            engine.remember(Remember(namespace=namespace, session_id=session, content=content, occurred_at=now-timedelta(days=days), facts=[Fact(subject=s, predicate=p, object=o) for s, p, o in facts]))
        return {"seeded": True, "events": len(entries)}
