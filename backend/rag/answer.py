"""Find passages, ask the Decider, generate or retry once or abstain."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from backend.decider.checker import DeciderChecker
from backend.decider.client import NoulQuestion
from backend.decider.errors import DeciderError
from backend.observability import langfuse
from backend.rag.checks import RAG_QUESTION_SET, relevance_question, sufficiency_question
from backend.rag.documents import Passage
from backend.rag.index import VectorIndex

RELEVANCE_ID = "relevance"
SUFFICIENCY_ID = "sufficiency"


class RagAction(StrEnum):
    GENERATE = "generate"
    ABSTAIN = "abstain"


class RagAnswer(BaseModel):
    model_config = ConfigDict(frozen=True)

    action: RagAction
    question: str
    passages: tuple[Passage, ...]
    scores: tuple[float, ...] = ()
    p_relevance: float | None = None
    p_sufficient: float | None = None
    retried: bool = False
    reason: str
    context: str = ""
    question_set: str = RAG_QUESTION_SET
    total_ms: float = 0.0


class KnowledgeSearch:
    def __init__(
        self,
        index: VectorIndex,
        checker: DeciderChecker,
        *,
        k: int = 4,
        min_relevance: float = 0.55,
        min_sufficient: float = 0.55,
        on_answer: Callable[[RagAnswer], None] | None = None,
    ) -> None:
        self._index = index
        self._checker = checker
        self._k = k
        self._min_relevance = min_relevance
        self._min_sufficient = min_sufficient
        self._on_answer = on_answer

    async def answer(self, question: str) -> RagAnswer:
        started = time.perf_counter()
        first = self._search(question, self._k)
        judged = await self._judge(question, first)
        if judged.action is RagAction.GENERATE:
            return self._finish(judged, started)
        retry_query = f"{question} Hearth & Cable customer policy"
        second = self._search(retry_query, self._k * 2)
        retried = await self._judge(question, second)
        result = retried.model_copy(
            update={
                "retried": True,
                "reason": retried.reason
                if retried.action is RagAction.GENERATE
                else f"retry still insufficient ({retried.reason})",
            }
        )
        return self._finish(result, started)

    def _search(self, query: str, k: int) -> Sequence[tuple[Passage, float]]:
        with langfuse.span("retrieval", "retriever", input=query) as step:
            found = self._index.search(query, k=k)
            step.update(
                output=[{"id": p.id, "score": round(s, 3), "text": p.text} for p, s in found]
            )
        return found

    def _finish(self, answer: RagAnswer, started: float) -> RagAnswer:
        result = answer.model_copy(update={"total_ms": (time.perf_counter() - started) * 1000})
        if self._on_answer is not None:
            self._on_answer(result)
        return result

    async def _judge(self, question: str, ranked: Sequence[tuple[Passage, float]]) -> RagAnswer:
        passages = tuple(p for p, _ in ranked)
        scores = tuple(s for _, s in ranked)
        context = _context(passages)
        if not passages:
            return RagAnswer(
                action=RagAction.ABSTAIN,
                question=question,
                passages=(),
                reason="no passages found",
            )
        try:
            p_rel, p_suf = await self._ask(question, passages)
        except DeciderError as exc:
            return RagAnswer(
                action=RagAction.ABSTAIN,
                question=question,
                passages=passages,
                scores=scores,
                reason=f"Decider unavailable ({exc}); abstaining",
                context=context,
            )
        ok = p_rel >= self._min_relevance and p_suf >= self._min_sufficient
        return RagAnswer(
            action=RagAction.GENERATE if ok else RagAction.ABSTAIN,
            question=question,
            passages=passages,
            scores=scores,
            p_relevance=p_rel,
            p_sufficient=p_suf,
            reason=(
                "passages are relevant and sufficient"
                if ok
                else (
                    f"relevance {p_rel:.2f} / sufficiency {p_suf:.2f} "
                    f"(need {self._min_relevance:.2f} / {self._min_sufficient:.2f})"
                )
            ),
            context=context,
        )

    async def _ask(self, question: str, passages: Sequence[Passage]) -> tuple[float, float]:
        questions: dict[str, NoulQuestion] = {
            RELEVANCE_ID: relevance_question(question, passages),
            SUFFICIENCY_ID: sufficiency_question(question, passages),
        }
        state = _state(question, passages)
        with langfuse.span("decider", "evaluator", input=state) as step:
            response = await self._checker.ask(state, questions)
            step.update(output=dict(response.answers))
        try:
            return float(response.answers[RELEVANCE_ID]), float(response.answers[SUFFICIENCY_ID])
        except KeyError as exc:
            raise DeciderError(f"missing RAG answer {exc}") from exc


def _state(question: str, passages: Sequence[Passage]) -> str:
    body = "\n\n".join(f"[{p.id} {p.title}]\n{p.text}" for p in passages)
    return f"Customer: {question}\n\nHandbook:\n{body}"


def _context(passages: Sequence[Passage]) -> str:
    return "\n\n".join(f"### {p.title}\n{p.text}" for p in passages)
