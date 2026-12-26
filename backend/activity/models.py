from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from backend.guard.decision import DecisionSource, Outcome, RiskTier


class ActivityKind(StrEnum):
    TOOL = "tool"
    KNOWLEDGE = "knowledge"  # a search of the shop's documents
    CLAIM = "claim"  # a check of something Maya told the customer


class ActivityStatus(StrEnum):
    # Still open
    RUNNING = "running"
    WAITING = "waiting"  # for the supervisor
    # The tool ran
    COMPLETED = "completed"
    FAILED = "failed"
    # The tool did not run
    NEEDS_ANSWER = "needs_answer"
    DECLINED = "declined"
    EXPIRED = "expired"
    BLOCKED = "blocked"
    # Knowledge searches
    FOUND = "found"
    NOT_FOUND = "not_found"
    # Claims
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"


OPEN = frozenset({ActivityStatus.RUNNING, ActivityStatus.WAITING})


class Score(BaseModel):
    """One Decider answer: ``p_ok`` is the probability that the check is satisfied."""

    model_config = ConfigDict(frozen=True)

    kind: str
    subject: str | None = None
    p_ok: float


class Activity(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str  # the audit record's id
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    conversation_id: str
    kind: ActivityKind = ActivityKind.TOOL
    status: ActivityStatus
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    tool_use_id: str | None = None
    # Why
    outcome: Outcome
    source: DecisionSource
    risk: RiskTier
    reason: str
    rule_id: str | None = None
    scores: tuple[Score, ...] = ()
    guard_ms: float = 0.0
    # Afterwards
    approval_id: str | None = None
    resolved_by: str | None = None
    resolved_at: datetime | None = None
    note: str = ""
    error: str | None = None
    passages: tuple[str, ...] = ()
    trace_id: str | None = None  # in Langfuse
