"""One live conversation with Maya: send a message, answer an approval, start again."""

from __future__ import annotations

import asyncio
import contextvars
import logging
import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from backend.activity import ActivityStatus, ActivityStore, MemoryActivityStore
from backend.activity.recorder import ActivityRecorder
from backend.agent.builder import SupportAgent, build_agent
from backend.agent.guard_hook import messages_from_strands
from backend.approvals.desk import ApprovalDesk
from backend.approvals.models import Approval
from backend.audit.store import AuditSink, MemoryAuditLog
from backend.database import Database
from backend.decider.checker import DeciderChecker
from backend.guard.decision import CheckKind, Outcome
from backend.guard.pipeline import CLAIM_TOOL, Verdict
from backend.guard.policy.session import SessionState
from backend.observability import langfuse
from backend.rag import RagAnswer, VectorIndex
from backend.shop.catalogue import SUPERVISOR_NAME
from backend.shop.memory_store import MemoryShopStore, ShopStore

log = logging.getLogger(__name__)

_STRICTNESS = [Outcome.ALLOW, Outcome.CLARIFY, Outcome.REQUIRE_APPROVAL, Outcome.BLOCK]


class ChatService:
    """Pass ``persist`` to keep the shop, activity, approvals and audit log in a database.

    The conversation itself lives in memory, so a restart begins a new one.
    """

    def __init__(
        self,
        model: Any,
        checker: DeciderChecker,
        *,
        approvals: ApprovalDesk,
        on_verdict: Callable[[Verdict], None] | None = None,
        persist: Database | None = None,
        index: VectorIndex | None = None,
    ) -> None:
        self._model = model
        self._checker = checker
        self._persist = persist
        self._outer_on_verdict = on_verdict
        self._lock = threading.Lock()
        self.index = index
        self.approvals = approvals
        self.activity: ActivityStore = persist.activity if persist else MemoryActivityStore()
        self._audit: AuditSink = persist.audit if persist else MemoryAuditLog()
        self._recorder = ActivityRecorder(self.activity, lambda: self.conversation_id)
        self.approvals.on_change = self._recorder.on_approval
        self.busy = False
        self._trace = langfuse.Turn()
        self._begin("The app was restarted")

    # -- actions ---------------------------------------------------------------------------------

    def chat(self, text: str) -> None:
        with self._turn("chat turn", text):
            for tell_agent in self.approvals.take_expired():
                self._ask(tell_agent)
            self._say("user", text)
            if self.approvals.pending(session_id=self.conversation_id):
                self._say(
                    "system",
                    f"Waiting for {SUPERVISOR_NAME}. The request must be approved or declined "
                    "before the conversation continues.",
                )
                return
            self._ask(lambda: self.app.agent(text))

    def resolve(self, approval_id: str, action: str, *, by: str, note: str = "") -> Approval:
        """Approve or decline, then let Maya carry on."""
        with self._turn("approval", {"answer": action, "by": by, "note": note}, id=approval_id):
            answer = self.approvals.approve if action == "approve" else self.approvals.deny
            self.approvals.get(approval_id)
            self._ask(lambda: answer(approval_id, by=by, note=note)[1])
            return self.approvals.get(approval_id)

    def check_claim(self, claim: str) -> None:
        """Demo: check a sentence as if Maya had said it."""
        with self._turn("reply check", claim):
            self._say("assistant", claim)
            self._check_claim(claim, messages_from_strands(self.app.agent.messages))

    def reset(self) -> None:
        """New conversation and fresh shop data. Approvals and activity are kept."""
        with self._turn():  # not traced
            if self._persist is not None:
                self._persist.shop.reseed()
            self._begin("The conversation was reset")

    # -- what the UI reads -----------------------------------------------------------------------

    @property
    def shop(self) -> ShopStore:
        return self.app.store

    def messages(self) -> list[dict[str, Any]]:
        """The conversation, with each action's current status in place."""
        out: list[dict[str, Any]] = []
        for message in list(self._messages):
            if "activity_id" in message:
                row = self.activity.get(message["activity_id"])
                out.append({**message, "activity": row.model_dump(mode="json") if row else None})
            else:
                out.append(dict(message))
        return out

    # -- internals -------------------------------------------------------------------------------

    def _begin(self, why: str) -> None:
        self.approvals.close_pending(why)
        self._recorder.close_open(why)
        self.conversation_id = f"chat-{uuid.uuid4().hex[:12]}"
        self._messages: list[dict[str, Any]] = []
        self.app: SupportAgent = build_agent(
            self._model,
            self._checker,
            store=self._persist.shop if self._persist else MemoryShopStore.seed(),
            session=SessionState(self.conversation_id),
            sinks=[self._audit],
            on_verdict=self._on_verdict,
            on_executed=self._recorder.on_executed,
            index=self.index,
            on_rag=self._on_search,
            approvals=self.approvals,
        )

    @contextmanager
    def _turn(self, name: str = "", input: Any = None, **metadata: str) -> Iterator[None]:
        """One turn at a time, as one trace. ``busy`` lets the UI show that Maya is working."""
        with self._lock:
            self.busy = True
            try:
                if not name:
                    yield
                    return
                with langfuse.turn(name, self.conversation_id, input, metadata) as self._trace:
                    yield
            finally:
                self.busy = False

    def _say(self, role: str, text: str) -> None:
        self._messages.append({"role": role, "text": text})

    def _ask(self, call: Callable[[], Any]) -> None:
        """Run Maya. A model failure becomes a message, not a broken page."""
        from backend.approvals.errors import ApprovalError

        try:
            result = call()
        except ApprovalError:
            raise
        except Exception as exc:
            log.exception("The agent failed")
            self._recorder.close_open(f"The agent stopped: {type(exc).__name__}")
            self._say("system", f"Maya could not answer ({type(exc).__name__}). Please try again.")
            return
        if result is not None:
            self._after_turn(result)

    def _after_turn(self, result: Any) -> None:
        if getattr(result, "stop_reason", None) == "interrupt":
            self._trace.output = f"(waiting for {SUPERVISOR_NAME})"
            return  # the waiting action is already in the conversation
        reply = str(result).strip()
        if not reply:
            return
        self._say("assistant", reply)
        self._trace.output = reply
        if reply.endswith("?"):
            return
        messages = messages_from_strands(self.app.agent.messages)
        if messages and messages[-1].role == "assistant":
            messages = messages[:-1]  # or the claim would support itself
        self._check_claim(reply, messages)

    def _check_claim(self, claim: str, messages: list[Any]) -> None:
        try:
            verdict = _run(
                self.app.shield.evaluate_claim(claim, messages, self.app.handler.session)
            )
        except Exception:
            log.exception("The claim check failed")
            self._say("system", "This reply could not be checked against the evidence.")
            return
        self._on_verdict(verdict)

    def _on_verdict(self, verdict: Verdict) -> None:
        row = self._recorder.on_verdict(verdict)
        self._score(verdict)
        if row.status is not ActivityStatus.SUPPORTED:
            self._messages.append({"role": "action", "activity_id": row.id})
        if self._outer_on_verdict is not None:
            self._outer_on_verdict(verdict)

    def _on_search(self, answer: RagAnswer) -> None:
        self._recorder.on_search(answer)
        if answer.p_relevance is not None and answer.p_sufficient is not None:
            self._trace.lowest("retrieval_relevance", answer.p_relevance)
            self._trace.lowest("retrieval_sufficiency", answer.p_sufficient)

    def _score(self, verdict: Verdict) -> None:
        """Scores of the whole turn: the strictest decision and the weakest evidence."""
        checks = verdict.run.checks if verdict.run else ()
        if verdict.call.name == CLAIM_TOOL:
            for check in checks:
                self._trace.lowest("reply_supported", check.p_ok)
            return
        scores = self._trace.scores
        before = Outcome(str(scores.get("guard_outcome", Outcome.ALLOW.value)))
        strictest = max(before, verdict.decision.outcome, key=_STRICTNESS.index)
        scores["guard_outcome"] = strictest.value
        for check in checks:
            if check.kind in (CheckKind.ARGUMENT_GROUNDING, CheckKind.CONSENT):
                self._trace.lowest(check.kind.value, check.p_ok)


def _run(coro: Any) -> Verdict:
    """Run a coroutine from sync code, on its own thread in case this one has a loop."""
    box: dict[str, Any] = {}

    def worker() -> None:
        try:
            box["value"] = asyncio.run(coro)
        except Exception as exc:
            box["error"] = exc

    context = contextvars.copy_context()  # keeps the check inside the current trace
    thread = threading.Thread(target=context.run, args=(worker,), daemon=True)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    verdict: Verdict = box["value"]
    return verdict
