"""Shared REST and MCP validation contracts."""
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    namespace: str = Field(default="demo", min_length=1, max_length=80, pattern=r"^[\w.-]+$")


class Fact(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    subject: str = Field(min_length=1, max_length=160)
    predicate: str = Field(min_length=1, max_length=100)
    object: str = Field(min_length=1, max_length=320)
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    @model_validator(mode="after")
    def valid_interval(self):
        if self.valid_from and self.valid_to:
            start = self.valid_from if self.valid_from.tzinfo else self.valid_from.replace(tzinfo=timezone.utc)
            end = self.valid_to if self.valid_to.tzinfo else self.valid_to.replace(tzinfo=timezone.utc)
            if start >= end:
                raise ValueError("valid_to must be after valid_from")
        return self


class Remember(Contract):
    content: str = Field(min_length=1, max_length=20000)
    session_id: str = Field(default="default", min_length=1, max_length=100)
    occurred_at: datetime | None = None
    facts: list[Fact] | None = Field(default=None, max_length=100)
    auto_consolidate: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


class Recall(Contract):
    query: str = Field(min_length=1, max_length=2000)
    k: int = Field(default=5, ge=1, le=50)
    as_of: datetime | None = None
    known_at: datetime | None = None
    half_life_days: float = Field(default=30, gt=0, le=36500, allow_inf_nan=False)
    graph_expansion: bool = True
    token_budget: int = Field(default=800, ge=32, le=8000)


class Forget(Contract):
    event_id: str = Field(min_length=1, max_length=80)


class Consolidate(Contract):
    pass


class Audit(Contract):
    pass


class Promote(Contract):
    event_id: str = Field(min_length=1, max_length=80)
    reviewer: str = Field(min_length=1, max_length=80, pattern=r"^[\w.-]+$")
    verification: str = Field(min_length=1, max_length=2000)
    verified: bool = False


class Chat(Contract):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str = Field(default="workbench", min_length=1, max_length=100)
    remember_message: bool = True


class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    k: int = Field(default=3, ge=1, le=10)

