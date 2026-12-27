"""Part 3: the full flow, exactly as in the app: tool choice, search, retry, gate and reply."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from backend.activity.models import ActivityKind, ActivityStatus
from backend.agent.service import ChatService
from backend.approvals import ApprovalDesk
from backend.decider.checker import DeciderChecker
from backend.guard.pipeline import Verdict
from backend.rag import VectorIndex
from evals.rag.cases import Case
from evals.rag.experiment import Result, tokens_used
from evals.rag.judge import Judge
from evals.rag.metrics import Scores, gate_correct


class Workflow:
    name = "full flow"

    def __init__(
        self, model: Any, checker: DeciderChecker, index: VectorIndex, judge: Judge
    ) -> None:
        self._model = model
        self._checker = checker
        self._index = index
        self._judge = judge
        self._passages = {p.id: p for p in index.passages()}

    def cases(self, cases: tuple[Case, ...]) -> tuple[Case, ...]:
        return cases

    async def run(self, case: Case) -> Result:
        return await asyncio.to_thread(self._chat, case)

    def _chat(self, case: Case) -> Result:
        problems: list[str] = []

        def watch(verdict: Verdict) -> None:
            if verdict.decider_error:
                problems.append(verdict.decider_error)

        service = ChatService(
            self._model,
            self._checker,
            approvals=ApprovalDesk(),
            index=self._index,
            on_verdict=watch,
        )
        started = time.perf_counter()
        service.chat(case.question)
        seconds = time.perf_counter() - started

        messages = service.messages()
        problems += [m["text"] for m in messages if m["role"] == "system"]
        searches = [r for r in service.activity.recent() if r.kind is ActivityKind.KNOWLEDGE]
        problems += [r.reason for r in searches if r.reason.startswith("Decider unavailable")]
        if problems:
            raise RuntimeError(problems[0])
        return Result(
            reply=next((m["text"] for m in reversed(messages) if m["role"] == "assistant"), ""),
            passages=list(dict.fromkeys(p for r in searches for p in r.passages)),
            searched=bool(searches),
            gate_opened=any(r.status is ActivityStatus.FOUND for r in searches),
            seconds=seconds,
            tokens=tokens_used(service.app.agent),
        )

    async def score(self, case: Case, result: Result) -> Scores:
        evidence = [self._passages[p].text for p in result.passages]
        judged = await self._judge.score(case, result.reply, evidence)
        result.unsupported = judged.unsupported
        scores = judged.scores
        scores["searched"] = float(result.searched)
        if result.searched:
            scores["gate_correct"] = gate_correct(
                case.passages, result.passages, result.gate_opened
            )
        scores["seconds"] = result.seconds
        return scores
