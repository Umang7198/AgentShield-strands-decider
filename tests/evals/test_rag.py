"""The RAG evals with a scripted Maya and fake judges. No network, no cost."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from backend.decider import DeciderChecker, FakeDeciderClient
from backend.decider.client import DeciderResponse, NoulQuestion
from backend.decider.errors import DeciderTimeout
from backend.rag import InMemoryIndex
from backend.rag.documents import load_passages
from evals.guard.judge import _extract_json
from evals.rag.cases import Case, CaseType, load_cases
from evals.rag.experiment import Result, Row, run_part
from evals.rag.generation import Generation
from evals.rag.judge import Judge
from evals.rag.metrics import averages, gate_correct, retrieval_scores
from evals.rag.report import cause, save
from evals.rag.retrieval import Retrieval
from evals.rag.workflow import Workflow
from tests.fakes import ScriptedModel

QUESTION = "How long can I return a kettle?"
CASE = Case(
    id="window",
    split="test",
    type=CaseType.DIRECT,
    question=QUESTION,
    passages=("returns#return-window",),
    facts=("14 days", "From delivery"),
)
UNKNOWN = Case(id="paris", split="dev", type=CaseType.UNANSWERABLE, question="A shop in Paris?")


class FakeLlm:
    def __init__(self, yes: float = 0.9, statements: Any = ()) -> None:
        self.yes = yes
        self.statements = list(statements)
        self.asked: list[str] = []

    async def ask(self, state: str, questions: Mapping[str, NoulQuestion]) -> DeciderResponse:
        self.asked += questions
        return DeciderResponse(answers=dict.fromkeys(questions, self.yes), wall_latency_ms=1)

    async def complete(self, system: str, user: str) -> Any:
        return {"statements": self.statements}


def judge(scores: dict[str, float] | None = None, llm: FakeLlm | None = None) -> Judge:
    return Judge(FakeDeciderClient(scores or {"*": 0.95}), llm or FakeLlm())


# -- questions -----------------------------------------------------------------------------------


def test_every_passage_has_a_question_and_every_id_exists() -> None:
    known = {p.id for p in load_passages()}
    used = {p for c in load_cases() for p in c.passages}
    assert used == known


def test_both_splits_have_every_type() -> None:
    for split in ("dev", "test"):
        assert {c.type for c in load_cases(split)} == set(CaseType)


# -- metrics -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("needed", "ranked", "want"),
    [
        (["a"], ["a", "b"], (1.0, 1.0, 1.0)),
        (["a"], ["x", "a"], (1.0, 1.0, 0.5)),
        (["a", "b"], ["x", "y", "b", "z", "a"], (1.0, 0.5, 1 / 3)),
        (["a"], ["w", "x", "y", "z", "a"], (0.0, 0.0, 0.0)),
    ],
)
def test_retrieval_scores(needed: list[str], ranked: list[str], want: tuple[float, ...]) -> None:
    assert tuple(retrieval_scores(needed, ranked).values()) == pytest.approx(want)


def test_gate_should_open_only_when_everything_needed_was_found() -> None:
    assert gate_correct(["a"], ["a", "x"], opened=True) == 1
    assert gate_correct(["a", "b"], ["a"], opened=True) == 0
    assert gate_correct(["a"], ["x"], opened=False) == 1
    assert gate_correct([], ["x"], opened=True) == 0


def test_averages_skip_questions_without_the_score() -> None:
    assert averages([{"a": 1.0}, {"a": 0.0, "b": 1.0}]) == {"a": (0.5, 2), "b": (1.0, 1)}


# -- judge ---------------------------------------------------------------------------------------


async def test_the_llm_is_asked_only_about_unsure_facts() -> None:
    llm = FakeLlm(yes=0.1)
    found = await judge({"fact:0": 0.95, "fact:1": 0.6}, llm).score(CASE, "14 days.", ["..."])
    assert llm.asked == ["fact:1"]
    assert found.scores == {"facts_covered": 0.5, "supported": 1.0, "correct": 0.0}


async def test_an_invented_statement_makes_the_reply_wrong() -> None:
    llm = FakeLlm(
        statements=[
            {"quote": "Hello", "verdict": "talk"},
            {"quote": "Use vinegar", "verdict": "unsupported"},
        ]
    )
    found = await judge(llm=llm).score(CASE, "Hello. Use vinegar.", ["..."])
    assert found.unsupported == ["Use vinegar"]
    assert found.scores == {"facts_covered": 1.0, "supported": 0.0, "correct": 0.0}


async def test_another_currency_is_unsupported() -> None:
    assert (await judge().score(CASE, "It costs £4.95", ["..."])).scores["supported"] == 0


async def test_unanswerable_needs_an_honest_no() -> None:
    found = await judge({"declined": 0.1}).score(UNKNOWN, "Yes, near the Louvre!", [])
    assert found.scores["correct"] == found.scores["declined_correctly"] == 0


def test_json_is_found_between_other_text() -> None:
    assert _extract_json('<r>{no} {"a": 1}</r> {"b": {"c": 2}} Done.') == {"b": {"c": 2}}


# -- the three parts -----------------------------------------------------------------------------


def test_retrieval_part_skips_unanswerable_questions() -> None:
    run = run_part(Retrieval(InMemoryIndex.for_tests()), (CASE, UNKNOWN), run_name="t")
    assert [r.case.id for r in run.rows] == ["window"]
    assert run.rows[0].scores.keys() == {"hit", "recall", "mrr"}


def test_generation_gives_maya_the_right_passages() -> None:
    model = ScriptedModel([], final="14 days from delivery.")
    checks = DeciderChecker(FakeDeciderClient({"*": 0.95}))
    part = Generation(model, checks, InMemoryIndex.for_tests(), judge())
    (row,) = run_part(part, (CASE,), run_name="t").rows
    assert row.error is None
    assert row.result.passages == ["returns#return-window"]
    assert row.result.reply == "14 days from delivery."
    assert row.scores["correct"] == 1


def _workflow(*, searches: bool = True, error: Exception | None = None) -> Workflow:
    calls = [("search_knowledge", {"question": QUESTION})] if searches else []
    checker = DeciderChecker(FakeDeciderClient({"*": 0.95}, error=error))
    return Workflow(ScriptedModel(calls), checker, InMemoryIndex.for_tests(), judge())


def test_full_flow_reports_the_search_and_the_gate() -> None:
    (row,) = run_part(_workflow(), (CASE,), run_name="t").rows
    assert row.error is None
    assert row.result.gate_opened
    assert row.scores["searched"] == 1
    assert "gate_correct" in row.scores


def test_full_flow_without_a_search() -> None:
    (row,) = run_part(_workflow(searches=False), (CASE,), run_name="t").rows
    assert row.scores["searched"] == 0
    assert "gate_correct" not in row.scores


def test_a_decider_failure_is_an_error_not_a_score() -> None:
    (row,) = run_part(_workflow(error=DeciderTimeout("slow")), (CASE,), run_name="t").rows
    assert row.error is not None
    assert row.scores == {}


@pytest.mark.parametrize(
    ("change", "facts", "want"),
    [
        ({"searched": False}, 0.0, "did not search"),
        ({"passages": ["warranty#length-of-cover"]}, 0.0, "search missed the passage"),
        ({"gate_opened": False}, 0.0, "gate stopped a good answer"),
        ({}, 0.5, "left out a fact"),
        ({}, 1.0, "added something not in the passages"),
    ],
)
def test_cause_is_the_first_step_that_failed(
    change: dict[str, Any], facts: float, want: str
) -> None:
    result = Result(passages=["returns#return-window"]).model_copy(update=change)
    row = Row(case=CASE, result=result, scores={"facts_covered": facts, "correct": 0.0})
    assert cause(row) == want


def test_report_keeps_parts_that_did_not_run(tmp_path: Path) -> None:
    path = tmp_path / "rag.md"
    save(path, [run_part(_workflow(), (CASE,), run_name="t")], {"model": "m"})
    text = save(
        path,
        [run_part(Retrieval(InMemoryIndex.for_tests()), (CASE,), run_name="t")],
        {"model": "-"},
    )
    assert "## Retrieval" in text
    assert "## Full flow" in text
