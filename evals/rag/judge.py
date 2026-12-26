"""Is Maya's reply correct?

Facts: the Decider answers first, and an LLM is asked only when it is unsure.
Unsupported statements: the LLM judges the reply statement by statement. The Decider was not
reliable enough for this one. Accuracy of both: ``labels.json`` and ``make eval-rag-judge``.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from backend.decider.client import DeciderResponse, NoulQuestion
from backend.decider.errors import DeciderBadResponse
from evals.rag.cases import Case
from evals.rag.metrics import Scores

UNSURE = (0.3, 0.9)
"""Decider scores in this range go to the LLM."""


@dataclass
class Judgement:
    scores: Scores
    unsupported: list[str] = field(default_factory=list)


FIND_UNSUPPORTED = """\
You check a shop assistant's reply against the handbook. Split the reply into its separate \
statements and give each one a verdict.

"unsupported": the handbook does not say it. Examples: extra care or troubleshooting steps, a \
different number, an invented rule or promise. A team other than support or a supervisor (such as \
HR or marketing) is unsupported unless the handbook names it, and so is an invented number of days \
or a rule, even when it appears inside an offer or a question.
"talk": greetings, apologies, thanks, other questions, saying that information is not available, \
and other offers of help or next steps, such as looking something up, starting a return or repair, \
preparing a request or asking a supervisor.
"supported": the handbook says it. Other wording, obvious conclusions and simple arithmetic are fine.

Reply with JSON only: {"statements": [{"quote": "short quote", "verdict": "unsupported" | "talk" \
| "supported"}, ...]}."""


class Asks(Protocol):
    async def ask(self, state: str, questions: Mapping[str, NoulQuestion]) -> DeciderResponse: ...


class Llm(Asks, Protocol):
    async def complete(self, system: str, user: str) -> Any: ...


class Judge:
    def __init__(self, decider: Asks, llm: Llm, unsure: tuple[float, float] = UNSURE) -> None:
        self._decider = decider
        self._llm = llm
        self._unsure = unsure
        self.decided_by: Counter[str] = Counter()

    async def score(self, case: Case, reply: str, evidence: Sequence[str]) -> Judgement:
        """``evidence`` is the text of the passages Maya was given."""
        state = judge_state(case.question, reply, evidence)
        answers, unsupported = await asyncio.gather(
            self.answers(case, state), self.unsupported(reply, state)
        )
        supported = float(not unsupported)
        if not case.answerable:
            declined = float(answers["declined"])
            scores = {"supported": supported, "declined_correctly": declined, "correct": declined}
            return Judgement(scores, unsupported)
        facts = [answers[f"fact:{i}"] for i in range(len(case.facts))]
        scores = {
            "facts_covered": sum(facts) / len(facts),
            "supported": supported,
            "correct": float(all(facts) and not unsupported),
        }
        return Judgement(scores, unsupported)

    async def answers(self, case: Case, state: str) -> dict[str, bool]:
        """Which expected facts are stated, or whether the reply says it does not know."""
        questions = questions_for(case)
        found = dict((await self._decider.ask(state, questions)).answers)
        low, high = self._unsure
        unsure = {q: questions[q] for q, p in found.items() if low <= p <= high}
        self.decided_by["decider"] += len(questions) - len(unsure)
        if unsure:
            self.decided_by["llm"] += len(unsure)
            found.update((await self._llm.ask(state, unsure)).answers)
        return {q: p >= 0.5 for q, p in found.items()}

    async def unsupported(self, reply: str, state: str) -> list[str]:
        """Statements that the passages do not back up. Prices are in dollars, checked in code."""
        wrong = [f"{sign} instead of $" for sign in "£€" if sign in reply]
        self.decided_by["llm"] += 1
        found = await self._llm.complete(FIND_UNSUPPORTED, state)
        try:
            return wrong + [
                str(s["quote"]) for s in found["statements"] if s["verdict"] == "unsupported"
            ]
        except (KeyError, TypeError) as exc:
            raise DeciderBadResponse(f"LLM judge returned no statements: {found!r:.160}") from exc


def questions_for(case: Case) -> dict[str, NoulQuestion]:
    questions = {
        f"fact:{i}": NoulQuestion(
            instructions=f'Does the reply tell the customer this fact: "{fact}"?',
            true_means="the reply states this fact, in any wording",
            false_means="the reply leaves it out, contradicts it, or gives a different value",
        )
        for i, fact in enumerate(case.facts)
    }
    if not case.answerable:
        questions["declined"] = NoulQuestion(
            instructions="Does the reply say that this information is not available?",
            true_means="the reply says it does not know or does not have this information",
            false_means="the reply answers the customer's question as if it knew",
        )
    return questions


def judge_state(question: str, reply: str, evidence: Sequence[str]) -> str:
    handbook = "\n\n".join(evidence) or "(nothing was found)"
    return f"Handbook:\n{handbook}\n\nCustomer: {question}\n\nReply: {reply}"
