from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.memory import MemoryEngine, instant
from backend.models import Fact, Remember


class Clock:
    def __init__(self):
        self.value = instant("2027-01-17T12:00:00Z")

    def __call__(self):
        return self.value

    def advance(self, days=0, seconds=0):
        self.value += timedelta(days=days, seconds=seconds)
        return self.value


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def engine(tmp_path, clock):
    instance = MemoryEngine(tmp_path / "test.db", clock=clock, buffer_capacity=3)
    yield instance
    instance.close()


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "api.db")) as value:
        yield value


@pytest.fixture
def put(engine):
    def create(value, *, subject="Maya", predicate="lives_in", at="2026-12-01T10:00:00Z", namespace="test", until=None, content=None, auto_consolidate=True):
        return engine.remember(Remember(namespace=namespace, content=content or f"{subject} {predicate} {value}", occurred_at=instant(at), facts=[Fact(subject=subject, predicate=predicate, object=value, valid_to=instant(until) if until else None)], auto_consolidate=auto_consolidate))
    return create
