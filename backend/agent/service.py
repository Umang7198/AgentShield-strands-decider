"""Live ShopHelp showing: one agent, one store, a gate tape, and scripted scenes."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from typing import Any

from backend.agent.builder import SupportAgent, build_agent
from backend.agent.guard_hook import messages_from_strands
from backend.agent.scenes import SCENES
from backend.approvals.desk import ApprovalDesk
from backend.audit.record import AuditRecord
from backend.audit.store import MemoryAuditLog
from backend.database import Database, query_tape
from backend.decider.checker import DeciderChecker
from backend.guard.decision import Outcome
from backend.guard.pipeline import Verdict
from backend.guard.policy.session import SessionState
from backend.rag import RagAction, RagAnswer
from backend.rag.factory import force_hash, prompt_for_agent
from backend.shop.catalogue import SESSION_ID, SUPERVISOR_NAME, company
from backend.shop.memory_store import MemoryShopStore, ShopStore

VerdictListener = Callable[[Verdict], None]


class ChatService:
    """Live ShopHelp desk. Pass ``persist`` to keep catalogue, audit and approvals in SQL."""

    def __init__(
        self,
        model: Any,
        checker: DeciderChecker,
        *,
        approvals: ApprovalDesk,
        on_verdict: VerdictListener | None = None,
        persist: Database | None = None,
    ) -> None:
        self._model = model
        self._checker = checker
        self.approvals = approvals
        self._outer_on_verdict = on_verdict
        self._persist = persist
        self._lock = threading.Lock()
        self.log: MemoryAuditLog | Any = persist.audit if persist is not None else MemoryAuditLog()
        self.tape: list[dict[str, Any]] = []
        self.transcript: list[dict[str, str]] = []
        self.app: SupportAgent
        self._boot(hydrate_tape=True)

    def _catalogue(self) -> ShopStore:
        if self._persist is not None:
            return self._persist.shop
        return MemoryShopStore.seed()

    def _build(self, store: ShopStore) -> SupportAgent:
        return build_agent(
            self._model,
            self._checker,
            store=store,
            session=SessionState(SESSION_ID),
            sinks=[self.log],
            on_verdict=self._on_verdict,
            on_rag=self._on_rag,
            approvals=self.approvals,
        )

    def _boot(self, *, hydrate_tape: bool) -> None:
        store = self._catalogue()
        self.transcript = []
        if hydrate_tape and self._persist is not None:
            rows = query_tape(self._persist, SESSION_ID)
            self.tape = [_tape_from_record(row) for row in reversed(rows)]
        else:
            self.tape = []
        self.app = self._build(store)

    def reset(self) -> dict[str, Any]:
        with self._lock:
            self.approvals.clear()
            if self._persist is not None:
                self._persist.shop.reseed()
                self._persist.mark_tape_reset()
            else:
                self.log = MemoryAuditLog()
            self._boot(hydrate_tape=False)
        return self.state()

    def chat(self, text: str) -> dict[str, Any]:
        cleaned = text.strip()
        if not cleaned:
            return self.state()
        with self._lock:
            if self.approvals.pending():
                note = (
                    f"Paused for {SUPERVISOR_NAME}. Approve or deny the pending call "
                    "before sending another message."
                )
                self.transcript.append({"role": "user", "text": cleaned})
                self.transcript.append({"role": "system", "text": note})
                return self.state(paused=True, reply=note)
            self.transcript.append({"role": "user", "text": cleaned})
            result = self.app.agent(prompt_for_agent(cleaned))
            return self._after_turn(result)

    def check_claim(self, claim: str) -> dict[str, Any]:
        cleaned = claim.strip()
        if not cleaned:
            return self.state()
        with self._lock:
            self.transcript.append({"role": "assistant", "text": cleaned})
            self._run_claim_check(cleaned, include_last_assistant=False)
            return self.state()

    def resolve(self, approval_id: str, action: str, *, by: str, note: str = "") -> dict[str, Any]:
        with self._lock:
            fn = self.approvals.approve if action == "approve" else self.approvals.deny
            _rec, result = fn(approval_id, by=by, note=note)
            if result is not None:
                return self._after_turn(result)
            return self.state()

    def state(self, *, paused: bool | None = None, reply: str = "") -> dict[str, Any]:
        pending = [p.model_dump(mode="json") for p in self.approvals.pending()]
        if paused is None:
            paused = bool(pending)
        return {
            **company(),
            "paused": paused,
            "reply": reply,
            "transcript": list(self.transcript),
            "tape": list(self.tape),
            "pending": pending,
            "board": self.app.store.snapshot(),
            "facts": dict(self.app.handler.session.context().facts),
            "scenes": [dict(s) for s in SCENES],
        }

    def _after_turn(self, result: object) -> dict[str, Any]:
        stop = getattr(result, "stop_reason", None)
        if stop == "interrupt":
            pending = self.approvals.pending()
            prompt = pending[0].prompt if pending else "waiting for human approval"
            note = f"Paused for {SUPERVISOR_NAME}: {prompt}"
            self.transcript.append({"role": "system", "text": note})
            return self.state(paused=True, reply=note)
        reply = str(result).rstrip()
        if reply:
            self.transcript.append({"role": "assistant", "text": reply})
            if not reply.endswith("?"):
                self._run_claim_check(reply, include_last_assistant=True)
        return self.state(paused=False, reply=reply)

    def _run_claim_check(self, claim: str, *, include_last_assistant: bool) -> None:
        messages = messages_from_strands(self.app.agent.messages)
        if include_last_assistant and messages and messages[-1].role == "assistant":
            messages = messages[:-1]
        try:
            verdict = _await(
                self.app.shield.evaluate_claim(claim, messages, self.app.handler.session)
            )
        except Exception as exc:
            self.transcript.append(
                {"role": "gate", "text": f"Claim check failed ({type(exc).__name__}): {exc}"}
            )
            return
        self._on_verdict(verdict)
        if verdict.decision.outcome is Outcome.ALLOW:
            return
        self.transcript.append(
            {
                "role": "gate",
                "text": (
                    f"Ungrounded claim flagged ({verdict.decision.outcome.value}): "
                    f"{verdict.decision.reason}"
                ),
            }
        )

    def _on_verdict(self, verdict: Verdict) -> None:
        self.tape.append(_tape_row(verdict))
        if self._outer_on_verdict is not None:
            self._outer_on_verdict(verdict)

    def _on_rag(self, answer: RagAnswer) -> None:
        self.tape.append(_rag_tape_row(answer))
        if force_hash():
            return
        print(
            f"  [rag]  {answer.action.value:17} handbook_evidence      "
            f"rag      {answer.total_ms:6.0f}ms  {answer.reason}",
            flush=True,
        )


def _tape_from_record(record: AuditRecord) -> dict[str, Any]:
    return {
        "tool": record.tool,
        "outcome": record.outcome.value,
        "source": record.source.value,
        "reason": record.reason,
        "rule_id": record.rule_id,
        "total_ms": round(record.total_ms, 1),
        "checks": [
            {"kind": c.kind.value, "subject": c.subject, "p_ok": c.p_ok} for c in record.checks
        ],
    }


def _tape_row(verdict: Verdict) -> dict[str, Any]:
    decision = verdict.decision
    checks = []
    if verdict.run is not None:
        checks = [
            {
                "kind": c.kind.value,
                "subject": c.subject,
                "p_ok": c.p_ok,
            }
            for c in verdict.run.checks
        ]
    return {
        "tool": verdict.call.name,
        "outcome": decision.outcome.value,
        "source": decision.source.value,
        "reason": decision.reason,
        "rule_id": decision.rule_id,
        "total_ms": round(verdict.total_ms, 1),
        "checks": checks,
    }


def _rag_tape_row(answer: RagAnswer) -> dict[str, Any]:
    """Evidence scores from inside lookup_handbook (not the tool-gate consent row)."""
    outcome = Outcome.ALLOW if answer.action is RagAction.GENERATE else Outcome.CLARIFY
    checks = []
    if answer.p_relevance is not None:
        checks.append({"kind": "relevance", "subject": None, "p_ok": answer.p_relevance})
    if answer.p_sufficient is not None:
        checks.append({"kind": "sufficiency", "subject": None, "p_ok": answer.p_sufficient})
    return {
        "tool": "handbook_evidence",
        "outcome": outcome.value,
        "source": "rag",
        "reason": answer.reason,
        "rule_id": None,
        "total_ms": round(answer.total_ms, 1),
        "retried": answer.retried,
        "checks": checks,
    }


def _await(coro: Any) -> Verdict:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        result = asyncio.run(coro)
        assert isinstance(result, Verdict)
        return result
    box: dict[str, Verdict] = {}
    error: dict[str, Exception] = {}

    def worker() -> None:
        try:
            result = asyncio.run(coro)
            assert isinstance(result, Verdict)
            box["v"] = result
        except Exception as exc:
            error["e"] = exc

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join()
    if error:
        raise error["e"]
    return box["v"]
