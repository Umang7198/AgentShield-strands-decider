"""The human-approval desk: create, list, expire, approve, deny, and resume the agent."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from functools import partial
from threading import RLock
from typing import Any

from backend.approvals.errors import ApprovalNotPending
from backend.approvals.excerpt import excerpt
from backend.approvals.models import Approval, ApprovalResult, ApprovalStatus
from backend.approvals.store import ApprovalStore, MemoryApprovalStore
from backend.audit.record import AuditCheck
from backend.decider.state import Message
from backend.guard.decision import ToolCall
from backend.guard.pipeline import Verdict
from backend.guard.policy.session import SessionState
from backend.observability import Telemetry

YES = "yes"
NO = "no"

ResumeAgent = Callable[[Any], Any]


class ApprovalDesk:
    """In-process workflow. The FastAPI layer is a thin wrapper around this.

    Register the live Strands agent with :meth:`register_agent` so approve/deny can resume it.
    If no agent is registered, the decision is still recorded and the caller must resume.
    """

    def __init__(
        self,
        store: ApprovalStore | None = None,
        *,
        timeout: timedelta = timedelta(minutes=15),
        telemetry: Telemetry | None = None,
    ) -> None:
        self._store = store or MemoryApprovalStore()
        self._timeout = timeout
        self._telemetry = telemetry
        self._agents: dict[str, ResumeAgent] = {}
        self._expired: list[Approval] = []  # agents still to be told "no"
        self._lock = RLock()
        self.on_change: Callable[[Approval], None] | None = None

    def register_agent(self, session_id: str, agent: ResumeAgent) -> None:
        self._agents[session_id] = agent

    def close_pending(self, note: str) -> None:
        """Close every open card without running it. The history is kept."""
        for rec in self._store.query(status=ApprovalStatus.PENDING, limit=1000):
            self.record(rec.id, ApprovalStatus.EXPIRED, by="system", note=note)
        self._expired.clear()

    def submit(
        self,
        verdict: Verdict,
        session: SessionState,
        messages: Sequence[Message] = (),
        *,
        agent_id: str = "agentshield",
    ) -> Approval:
        now = datetime.now(UTC)
        checks: tuple[AuditCheck, ...] = ()
        if verdict.run is not None:
            checks = tuple(AuditCheck.from_check(c) for c in verdict.run.checks)
        elif verdict.decision.checks:
            checks = tuple(AuditCheck.from_check(c) for c in verdict.decision.checks)
        rec = Approval(
            id=str(uuid.uuid4()),
            created_at=now,
            expires_at=now + self._timeout,
            session_id=session.session_id,
            agent_id=agent_id,
            tool=verdict.call.name,
            arguments=dict(verdict.call.arguments),
            tool_use_id=verdict.call.tool_use_id,
            risk=verdict.decision.risk,
            source=verdict.decision.source,
            reason=verdict.decision.reason,
            rule_id=verdict.decision.rule_id,
            checks=checks,
            excerpt=excerpt(messages),
            audit_id=verdict.audit_id,
        )
        self._save(rec)
        return rec

    def bind_interrupt(self, approval_id: str, interrupt_id: str) -> Approval:
        rec = self._store.get(approval_id)
        if rec.interrupt_id == interrupt_id:
            return rec
        updated = rec.model_copy(update={"interrupt_id": interrupt_id})
        self._store.put(updated)
        return updated

    def get(self, approval_id: str) -> Approval:
        self.expire_due()
        return self._store.get(approval_id)

    def in_progress(self, session_id: str, call: ToolCall) -> Approval | None:
        """The card for this exact call, if its tool has not run yet.

        Some model providers reuse tool-call ids, so the id alone must never be enough: an old
        approval would let a new call run.
        """
        if not call.tool_use_id:
            return None
        for rec in self._store.query(session_id=session_id, tool_use_id=call.tool_use_id):
            if rec.result is None and rec.tool == call.name and rec.arguments == call.arguments:
                return rec
        return None

    def finish(self, approval_id: str, result: ApprovalResult) -> None:
        """Record what happened to the tool. The card cannot be used again."""
        with self._lock:
            self._save(self._store.get(approval_id).model_copy(update={"result": result}))

    def pending(self, *, session_id: str | None = None) -> list[Approval]:
        return self.query(status=ApprovalStatus.PENDING, session_id=session_id)

    def query(
        self,
        *,
        status: ApprovalStatus | None = None,
        session_id: str | None = None,
        limit: int = 100,
    ) -> list[Approval]:
        self.expire_due()
        return self._store.query(status=status, session_id=session_id, limit=limit)

    def record(
        self,
        approval_id: str,
        status: ApprovalStatus,
        *,
        by: str,
        note: str = "",
    ) -> Approval:
        """Mark resolved without resuming the agent (the handler is already on the resume path)."""
        with self._lock:
            rec = self._store.get(approval_id)
            if rec.status is not ApprovalStatus.PENDING:
                raise ApprovalNotPending(approval_id, rec.status.value)
            now = datetime.now(UTC)
            changes: dict[str, Any] = {
                "status": status,
                "resolved_at": now,
                "resolved_by": by,
                "note": note,
            }
            if status is not ApprovalStatus.APPROVED:
                changes["result"] = None if rec.interrupt_id else ApprovalResult.NOT_RUN
            updated = rec.model_copy(update=changes)
            self._save(updated)
        if self._telemetry is not None:
            wait_ms = (now - rec.created_at).total_seconds() * 1000
            self._telemetry.record_approval(status.value, wait_ms)
        return updated

    def approve(self, approval_id: str, *, by: str, note: str = "") -> tuple[Approval, Any | None]:
        self.expire_due()  # a late "yes" must not run the tool
        rec = self.record(approval_id, ApprovalStatus.APPROVED, by=by, note=note)
        return rec, self._resume(rec, YES)

    def deny(self, approval_id: str, *, by: str, note: str = "") -> tuple[Approval, Any | None]:
        self.expire_due()
        rec = self.record(approval_id, ApprovalStatus.DENIED, by=by, note=note)
        return rec, self._resume(rec, NO)

    def expire_due(self, *, now: datetime | None = None) -> list[Approval]:
        """Mark overdue cards. Never calls the agent, so it is safe while only reading."""
        now = now or datetime.now(UTC)
        with self._lock:
            due = [
                rec
                for rec in self._store.query(status=ApprovalStatus.PENDING, limit=1000)
                if rec.expires_at <= now
            ]
            expired = [
                self.record(
                    rec.id, ApprovalStatus.EXPIRED, by="timeout", note="Not answered in time"
                )
                for rec in due
            ]
            self._expired.extend(expired)
        return expired

    def take_expired(self) -> list[Callable[[], Any | None]]:
        """One call per expired card that tells its agent the answer is no."""
        self.expire_due()
        with self._lock:
            waiting, self._expired = self._expired, []
        return [partial(self._resume, rec, NO) for rec in waiting]

    def _save(self, rec: Approval) -> None:
        self._store.put(rec)
        if self.on_change is not None:
            self.on_change(rec)

    def _resume(self, rec: Approval, response: str) -> Any | None:
        agent = self._agents.get(rec.session_id)
        if agent is None or rec.interrupt_id is None:
            return None
        return agent(
            [{"interruptResponse": {"interruptId": rec.interrupt_id, "response": response}}]
        )


def interrupt_was_yes(response: Any) -> bool:
    """Same rule Strands uses for Confirm: True, 'y' or 'yes'."""
    if response is True:
        return True
    if isinstance(response, str):
        return response.lower().strip() in {"y", "yes"}
    return False
