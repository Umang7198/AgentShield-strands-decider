"""Part 1: does the search find the right passages? No LLM and no Decider."""

from __future__ import annotations

from backend.rag import VectorIndex
from evals.rag.cases import Case
from evals.rag.experiment import Result
from evals.rag.metrics import Scores, retrieval_scores


class Retrieval:
    name = "retrieval"

    def __init__(self, index: VectorIndex) -> None:
        self._index = index

    def cases(self, cases: tuple[Case, ...]) -> tuple[Case, ...]:
        return tuple(c for c in cases if c.answerable)

    async def run(self, case: Case) -> Result:
        return Result(passages=[p.id for p, _ in self._index.search(case.question, k=4)])

    async def score(self, case: Case, result: Result) -> Scores:
        return retrieval_scores(case.passages, result.passages)
