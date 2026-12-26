"""A ChatService with a scripted Maya and a fake Decider, for tests."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from backend.agent.service import ChatService
from backend.approvals import ApprovalDesk
from backend.database import Database
from backend.decider import DeciderChecker, FakeDeciderClient
from backend.rag import InMemoryIndex
from tests.fakes import ScriptedModel

Calls = list[tuple[str, dict[str, Any]]]

REFUND: Calls = [
    ("get_order_status", {"order_id": "A1001"}),
    ("issue_refund", {"order_id": "A1001", "amount": 40}),
]


def make_service(
    calls: Calls | None = None,
    *,
    scores: dict[str, float] | None = None,
    final: str = "All done.",
    db: Database | None = None,
    timeout: timedelta = timedelta(minutes=15),
) -> ChatService:
    return ChatService(
        ScriptedModel(calls or [], final=final),
        DeciderChecker(FakeDeciderClient({**(scores or {}), "*": 0.95})),
        approvals=ApprovalDesk(db.approvals if db else None, timeout=timeout),
        persist=db,
        index=InMemoryIndex.for_tests(),
    )


def statuses(service: ChatService) -> list[tuple[str, str]]:
    """(tool, status) of every action, oldest first."""
    return [(r.tool, r.status.value) for r in reversed(service.activity.recent())]
