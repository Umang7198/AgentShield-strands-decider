"""Turns guard, approval, tool and search events into activity rows."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from backend.activity.models import OPEN, Activity, ActivityKind, ActivityStatus, Score
from backend.activity.store import ActivityStore
from backend.approvals.models import Approval, ApprovalStatus
from backend.guard.decision import Outcome
from backend.guard.pipeline import CLAIM_TOOL, Verdict
from backend.observability import langfuse
from backend.rag import RagAction, RagAnswer

KNOWLEDGE_TOOL = "search_knowledge"

_AFTER_VERDICT = {
    Outcome.ALLOW: ActivityStatus.RUNNING,
    Outcome.CLARIFY: ActivityStatus.NEEDS_ANSWER,
    Outcome.REQUIRE_APPROVAL: ActivityStatus.WAITING,
    Outcome.BLOCK: ActivityStatus.BLOCKED,
}


class ActivityRecorder:
    def __init__(self, store: ActivityStore, conversation_id: Callable[[], str]) -> None:
        self._store = store
        self._conversation_id = conversation_id

    def on_verdict(self, verdict: Verdict) -> Activity:
        call, decision = verdict.call, verdict.decision
        kind = {CLAIM_TOOL: ActivityKind.CLAIM, KNOWLEDGE_TOOL: ActivityKind.KNOWLEDGE}.get(
            call.name, ActivityKind.TOOL
        )
        status = _AFTER_VERDICT[decision.outcome]
        if kind is ActivityKind.CLAIM:
            supported = decision.outcome is Outcome.ALLOW
            status = ActivityStatus.SUPPORTED if supported else ActivityStatus.UNSUPPORTED
        assert verdict.audit_id is not None  # set by the pipeline before listeners run
        row = Activity(
            id=verdict.audit_id,
            conversation_id=self._conversation_id(),
            kind=kind,
            status=status,
            tool=call.name,
            arguments=dict(call.arguments),
            tool_use_id=call.tool_use_id,
            outcome=decision.outcome,
            source=decision.source,
            risk=decision.risk,
            reason=decision.reason,
            rule_id=decision.rule_id,
            scores=tuple(
                Score(kind=c.kind.value, subject=c.subject, p_ok=c.p_ok)
                for c in (verdict.run.checks if verdict.run else ())
            ),
            guard_ms=round(verdict.total_ms, 1),
            trace_id=langfuse.current_trace_id(),
        )
        self._store.put(row)
        return row

    def on_approval(self, approval: Approval) -> None:
        """A card was created or answered."""
        row = self._store.get(approval.audit_id) if approval.audit_id else None
        if row is None or row.status is not ActivityStatus.WAITING:
            return
        status = {
            ApprovalStatus.PENDING: ActivityStatus.WAITING,
            ApprovalStatus.APPROVED: ActivityStatus.RUNNING,
            ApprovalStatus.DENIED: ActivityStatus.DECLINED,
            ApprovalStatus.EXPIRED: ActivityStatus.EXPIRED,
        }[approval.status]
        self._update(
            row,
            status=status,
            approval_id=approval.id,
            resolved_by=approval.resolved_by,
            resolved_at=approval.resolved_at,
            note=approval.note,
        )
        if row.trace_id and approval.status is not ApprovalStatus.PENDING:
            value = "declined" if status is ActivityStatus.DECLINED else approval.status.value
            by = (
                f"{approval.resolved_by}: {approval.note}"
                if approval.resolved_by
                else approval.note
            )
            langfuse.score("human_approval", value, trace_id=row.trace_id, comment=by)

    def on_executed(self, tool_use_id: str | None, error: str | None) -> None:
        """The tool really ran. ``error`` is its message if it failed."""
        for row in self._store.recent(conversation_id=self._conversation_id()):
            if row.tool_use_id == tool_use_id and row.status is ActivityStatus.RUNNING:
                status = ActivityStatus.FAILED if error else ActivityStatus.COMPLETED
                self._update(row, status=status, error=error)
                return

    def on_search(self, answer: RagAnswer) -> None:
        """The Decider judged what a knowledge search found."""
        scores = [("relevance", answer.p_relevance), ("sufficiency", answer.p_sufficient)]
        found = answer.action is RagAction.GENERATE
        for row in self._store.recent(conversation_id=self._conversation_id()):
            if (
                row.kind is ActivityKind.KNOWLEDGE
                and row.status is ActivityStatus.RUNNING
                and row.arguments.get("question") == answer.question
            ):
                self._update(
                    row,
                    status=ActivityStatus.FOUND if found else ActivityStatus.NOT_FOUND,
                    reason=answer.reason,
                    scores=(
                        *row.scores,
                        *(Score(kind=k, p_ok=p) for k, p in scores if p is not None),
                    ),
                    passages=tuple(p.id for p in answer.passages),
                )
                return

    def close_open(self, reason: str) -> None:
        """Nothing is in progress any more, e.g. after a restart or a failed model call."""
        for row in self._store.recent(limit=1000):
            if row.status in OPEN:
                waiting = row.status is ActivityStatus.WAITING
                status = ActivityStatus.EXPIRED if waiting else ActivityStatus.FAILED
                self._update(row, status=status, error=reason, resolved_at=datetime.now(UTC))

    def _update(self, row: Activity, **changes: object) -> None:
        self._store.put(row.model_copy(update=changes))
