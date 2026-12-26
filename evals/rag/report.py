"""The local report: ``rag.md`` to read and ``rag.json`` with every answer."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evals.rag.cases import CaseType
from evals.rag.experiment import PartRun, Row
from evals.rag.metrics import averages

LABELS = {
    "hit": "A needed passage is in the top 4",
    "recall": "Share of needed passages found",
    "mrr": "Rank of the first right passage (1 = always first)",
    "facts_covered": "Expected facts stated",
    "supported": "Reply backed by the passages",
    "correct": "**Fully correct**",
    "declined_correctly": "Says it does not know, when it should",
    "searched": "Maya searched the documents",
    "gate_correct": "Decider gate decided correctly",
    "seconds": "Seconds per question",
}
MAIN = {"retrieval": "hit"}  # every other part: "correct"


def save(path: Path, runs: list[PartRun], info: Mapping[str, Any]) -> str:
    """Update the parts that ran, keep the others, and return the new report."""
    data_path = path.with_suffix(".json")
    data = json.loads(data_path.read_text(encoding="utf-8")) if data_path.exists() else {}
    when = f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC"
    for run in runs:
        data[run.part] = {"when": when, **info, **run.model_dump(mode="json")}
    path.parent.mkdir(parents=True, exist_ok=True)
    data_path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    text = render(data)
    path.write_text(text, encoding="utf-8")
    return text


def render(data: Mapping[str, Any]) -> str:
    lines = ["# RAG evaluation", ""]
    lines += ["`test` is the number to report. `dev` is for finding and fixing problems.", ""]
    for name in ("retrieval", "generation", "full flow"):
        if name in data:
            lines += _part(name, data[name])
    return "\n".join(lines).rstrip() + "\n"


def _part(name: str, data: Mapping[str, Any]) -> list[str]:
    rows = [Row.model_validate(r) for r in data["rows"]]
    ok = [r for r in rows if not r.error]
    main = MAIN.get(name, "correct")

    def average(keep: Callable[[Row], bool]) -> dict[str, tuple[float, int]]:
        return averages(r.scores for r in ok if keep(r))

    lines = [f"## {name.capitalize()}", ""]
    link = f" · [open in Langfuse]({data['url']})" if data.get("url") else ""
    tokens = sum(r.result.tokens for r in rows)
    model = data.get("model", "") if name != "retrieval" else "no model"
    used = f" · {tokens:,} LLM tokens for Maya" if tokens else ""
    lines += [f"{data['when']} · {len(ok)} questions · {model}{used}{link}", ""]
    if len(ok) < len(rows):
        lines += [
            f"**{len(rows) - len(ok)} questions could not be measured** and are left out.",
            "",
        ]
    test, dev = average(lambda r: r.case.split == "test"), average(lambda r: r.case.split == "dev")
    lines += ["| | test | dev |", "|---|---:|---:|"]
    for key, label in LABELS.items():
        if key in test or key in dev:
            lines.append(f"| {label} | {_show(key, test)} | {_show(key, dev)} |")
    lines += [
        "",
        f"By question type ({main}):",
        "",
        "| Type | Questions | Score |",
        "|---|---:|---:|",
    ]
    for kind in CaseType:
        found = average(lambda r, kind=kind: r.case.type is kind)  # type: ignore[misc]
        if main in found:
            value, n = found[main]
            lines.append(f"| {kind.value.replace('_', ' ')} | {n} | {value:.0%} |")
    if name == "full flow":
        causes = Counter(cause(r) for r in ok if r.scores[main] < 1)
        lines += [
            "",
            "Why answers failed:",
            "",
            "| First thing that went wrong | Answers |",
            "|---|---:|",
        ]
        lines += [f"| {why} | {n} |" for why, n in causes.most_common()]
    failed = [r for r in rows if r.error or r.scores.get(main, 1.0) < 1.0]
    if failed:
        lines += ["", f"Failed ({len(failed)}):", ""]
        lines += [_failure(r, name) for r in failed]
    return [*lines, ""]


def cause(row: Row) -> str:
    """The first step of the full flow that went wrong."""
    if not row.case.answerable:
        return "did not say that it does not know"
    if not row.result.searched:
        return "did not search"
    if not set(row.case.passages) <= set(row.result.passages):
        return "search missed the passage"
    if not row.result.gate_opened:
        return "gate stopped a good answer"
    if row.scores["facts_covered"] < 1:
        return "left out a fact"
    return "added something not in the passages"


def _show(key: str, found: Mapping[str, tuple[float, int]]) -> str:
    if key not in found:
        return ""
    value, n = found[key]
    if key == "seconds":
        return f"{value:.1f}"
    return f"{value:.2f}" if key == "mrr" else f"{value:.1%} of {n}"


def _failure(row: Row, part: str) -> str:
    if row.error:
        why = f"not measured: {row.error}"
    elif part == "retrieval":
        why = f"needed {', '.join(row.case.passages)}"
    else:
        reply = " ".join(row.result.reply.split())
        why = f"“{reply[:160]}{'…' if len(reply) > 160 else ''}”"
        if row.result.unsupported:
            why += f" Not in the passages: {'; '.join(row.result.unsupported[:2])}"
    link = f" [trace]({row.trace_url})" if row.trace_url else ""
    return f"- `{row.case.id}` ({row.case.split}) {row.case.question} → {why}{link}"
