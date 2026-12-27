"""Runs one part of the evals over the questions, as a Langfuse experiment when keys are set."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any, Protocol

from pydantic import BaseModel

from backend.observability import langfuse
from evals.rag.cases import Case, load_cases
from evals.rag.metrics import Scores, averages

if TYPE_CHECKING:
    from langfuse import Langfuse

log = logging.getLogger(__name__)

DATASET = "agentshield-rag"


class Result(BaseModel):
    """What the app produced for one question."""

    reply: str = ""
    passages: list[str] = []
    unsupported: list[str] = []  # statements the passages do not back up
    searched: bool = True
    gate_opened: bool = True
    seconds: float = 0.0
    tokens: int = 0


class Row(BaseModel):
    """One question with its result and scores. ``error`` means it could not be measured."""

    case: Case
    result: Result = Result()
    scores: Scores = {}
    error: str | None = None
    trace_id: str | None = None
    trace_url: str | None = None


class PartRun(BaseModel):
    part: str
    rows: list[Row]
    url: str | None = None


class Part(Protocol):
    name: str

    def cases(self, cases: tuple[Case, ...]) -> tuple[Case, ...]: ...
    async def run(self, case: Case) -> Result: ...
    async def score(self, case: Case, result: Result) -> Scores: ...


def run_part(part: Part, cases: tuple[Case, ...], *, run_name: str, at_once: int = 4) -> PartRun:
    rows = {c.id: Row(case=c) for c in part.cases(cases)}
    client = langfuse.client()
    if client is None:
        asyncio.run(_run_locally(part, rows, at_once))
        return PartRun(part=part.name, rows=list(rows.values()))
    url = _run_in_langfuse(client, part, rows, run_name, at_once)
    return PartRun(part=part.name, rows=list(rows.values()), url=url)


def tokens_used(agent: Any) -> int:
    return int(agent.event_loop_metrics.accumulated_usage["totalTokens"])


async def _measure(part: Part, row: Row) -> None:
    try:
        row.result = await part.run(row.case)
        row.scores = await part.score(row.case, row.result)
    except Exception as exc:
        row.error = f"{type(exc).__name__}: {exc}"[:300]


async def _run_locally(part: Part, rows: dict[str, Row], at_once: int) -> None:
    limit = asyncio.Semaphore(at_once)

    async def one(row: Row) -> None:
        async with limit:
            await _measure(part, row)

    await asyncio.gather(*(one(r) for r in rows.values()))


def _run_in_langfuse(
    client: Langfuse, part: Part, rows: dict[str, Row], run_name: str, at_once: int
) -> str | None:
    from langfuse import Evaluation

    async def task(*, item: Any, **_: Any) -> Any:
        row = rows[item.metadata["case"]]
        row.trace_id = langfuse.current_trace_id()
        await _measure(part, row)
        if row.error:
            raise RuntimeError(row.error)  # shows the trace as failed
        return row.result.reply or row.result.passages

    def item_scores(*, metadata: Any, **_: Any) -> list[Evaluation]:
        scores = rows[metadata["case"]].scores
        return [Evaluation(name=name, value=value) for name, value in scores.items()]

    def run_scores(**_: Any) -> list[Evaluation]:
        found = averages(r.scores for r in rows.values() if not r.error)
        return [
            Evaluation(name=f"avg_{name}", value=value, comment=f"{n} questions")
            for name, (value, n) in found.items()
        ]

    result = client.run_experiment(
        name=f"RAG {part.name}",
        run_name=f"{part.name} {run_name}",
        data=[i for i in _synced_items(client) if i.metadata["case"] in rows],
        task=task,
        evaluators=[item_scores],
        run_evaluators=[run_scores],
        max_concurrency=at_once,
    )
    for row in rows.values():
        if row.trace_id is None:
            row.error = row.error or "was not run"
        else:
            row.trace_url = langfuse.trace_url(row.trace_id)
    return result.experiment_url


def _synced_items(client: Langfuse) -> list[Any]:
    """Make the Langfuse dataset equal to ``cases.yaml`` and return its items."""
    from langfuse.api import DatasetStatus

    client.create_dataset(name=DATASET, description="Edit evals/rag/cases.yaml, not this copy.")
    wanted = {f"{DATASET}-{c.id}": _item(c) for c in load_cases()}
    current = {i.id: i for i in client.get_dataset(DATASET).items}

    changed = [
        {"id": key, **item, "status": DatasetStatus.ACTIVE}
        for key, item in wanted.items()
        if key not in current or any(getattr(current[key], k) != v for k, v in item.items())
    ]
    gone = [{"id": key, "status": DatasetStatus.ARCHIVED} for key in current.keys() - wanted.keys()]
    if not changed and not gone:
        return list(current.values())
    with ThreadPoolExecutor(5) as pool:
        list(
            pool.map(
                lambda i: client.create_dataset_item(dataset_name=DATASET, **i), changed + gone
            )
        )
    items: Sequence[Any] = client.get_dataset(DATASET).items
    return [i for i in items if i.id in wanted]


def _item(case: Case) -> dict[str, Any]:
    item: dict[str, Any] = langfuse.mask(
        {
            "input": case.question,
            "expected_output": {"passages": list(case.passages), "facts": list(case.facts)},
            "metadata": {"case": case.id, "type": case.type.value, "split": case.split},
        }
    )
    return item
