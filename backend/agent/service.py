"""One live conversation with Maya: send a message, answer an approval, start again."""

from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from collections.abc import Callable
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
from backend.guard.pipeline import Verdict
from backend.guard.policy.session import SessionState
from backend.rag import VectorIndex
from backend.shop.catalogue import SUPERVISOR_NAME
from backend.shop.memory_store import MemoryShopStore, ShopStore

log = logging.getLogger(__name__)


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
        self._begin("The app was restarted")

    # -- actions ---------------------------------------------------------------------------------

    def chat(self, text: str) -> None:
        with self._turn():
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
        with self._turn():
            answer = self.approvals.approve if action == "approve" else self.approvals.deny
            self.approvals.get(approval_id)
            self._ask(lambda: answer(approval_id, by=by, note=note)[1])
            return self.approvals.get(approval_id)

    def check_claim(self, claim: str) -> None:
        """Demo: check a sentence as if Maya had said it."""
        with self._turn():
            self._say("assistant", claim)
            self._check_claim(claim, messages_from_strands(self.app.agent.messages))

    def reset(self) -> None:
        """New conversation and fresh shop data. Approvals and activity are kept."""
        with self._turn():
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
            on_rag=self._recorder.on_search,
            approvals=self.approvals,
        )

    def _turn(self) -> _Turn:
        return _Turn(self)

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
            return  # the waiting action is already in the conversation
        reply = str(result).strip()
        if not reply:
            return
        self._say("assistant", reply)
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
        if row.status is not ActivityStatus.SUPPORTED:
            self._messages.append({"role": "action", "activity_id": row.id})
        if self._outer_on_verdict is not None:
            self._outer_on_verdict(verdict)


class _Turn:
    """One turn at a time; ``busy`` lets the UI show that Maya is working."""

    def __init__(self, service: ChatService) -> None:
        self._service = service

    def __enter__(self) -> None:
        self._service._lock.acquire()
        self._service.busy = True

    def __exit__(self, *_: object) -> None:
        self._service.busy = False
        self._service._lock.release()


def _run(coro: Any) -> Verdict:
    """Run a coroutine from sync code, on its own thread in case this one has a loop."""
    box: dict[str, Any] = {}

    def worker() -> None:
        try:
            box["value"] = asyncio.run(coro)
        except Exception as exc:
            box["error"] = exc

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    verdict: Verdict = box["value"]
    return verdict
