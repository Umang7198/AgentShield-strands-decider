"""Part 2: given the right passages, does Maya answer correctly? Search cannot be the cause.

For a question the documents cannot answer, Maya gets the closest passages and must not guess.
"""

from __future__ import annotations

import asyncio
from typing import Any

from backend.agent.builder import build_agent
from backend.agent.tools import passages_for_maya
from backend.decider.checker import DeciderChecker
from backend.rag import RagAction, RagAnswer, VectorIndex
from evals.rag.cases import Case
from evals.rag.experiment import Result, tokens_used
from evals.rag.judge import Judge
from evals.rag.metrics import Scores


class Generation:
    name = "generation"

    def __init__(
        self, model: Any, no_checks: DeciderChecker, index: VectorIndex, judge: Judge
    ) -> None:
        self._model = model
        self._no_checks = no_checks
        self._index = index
        self._judge = judge
        self._passages = {p.id: p for p in index.passages()}

    def cases(self, cases: tuple[Case, ...]) -> tuple[Case, ...]:
        return cases

    async def run(self, case: Case) -> Result:
        if case.answerable:
            passages = tuple(self._passages[p] for p in case.passages)
        else:
            passages = tuple(p for p, _ in self._index.search(case.question, k=4))
        found = RagAnswer(
            action=RagAction.GENERATE,
            question=case.question,
            passages=passages,
            reason="passages are relevant and sufficient",
        )
        agent = build_agent(self._model, self._no_checks, index=self._index).agent
        agent.messages = _after_search(case.question, passages_for_maya(found))
        reply = await asyncio.to_thread(agent)
        return Result(
            reply=str(reply).strip(),
            passages=[p.id for p in passages],
            tokens=tokens_used(agent),
        )

    async def score(self, case: Case, result: Result) -> Scores:
        evidence = [self._passages[p].text for p in result.passages]
        judged = await self._judge.score(case, result.reply, evidence)
        result.unsupported = judged.unsupported
        return judged.scores


def _after_search(question: str, found: dict[str, Any]) -> Any:
    """The conversation at the moment the search has returned."""
    call = {"toolUseId": "search-1", "name": "search_knowledge", "input": {"question": question}}
    result = {"toolUseId": "search-1", "status": "success", "content": [{"text": str(found)}]}
    return [
        {"role": "user", "content": [{"text": question}]},
        {"role": "assistant", "content": [{"toolUse": call}]},
        {"role": "user", "content": [{"toolResult": result}]},
    ]
