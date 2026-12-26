"""RAG evals: retrieval, generation and the full flow. ``make eval-rag`` runs all three.

python -m evals.scripts.run_rag --part retrieval      # free, a few seconds
python -m evals.scripts.run_rag --split dev           # only the questions for tuning
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

from backend.config import ROOT, STATE_DIR, Settings, load_env, settings
from backend.decider.client import HttpDeciderClient, NoulQuestion
from backend.decider.errors import DeciderError
from backend.main import build_checker, build_model
from backend.observability import langfuse
from backend.rag import ChromaIndex
from evals.guard.judge import LlmJudgeClient
from evals.rag.cases import load_cases
from evals.rag.experiment import Part, run_part
from evals.rag.generation import Generation
from evals.rag.judge import Judge
from evals.rag.report import save
from evals.rag.retrieval import Retrieval
from evals.rag.workflow import Workflow

PARTS = ("retrieval", "generation", "full")


def build_judge(cfg: Settings) -> Judge:
    model = os.environ.get("JUDGE_MODEL_ID") or cfg.model_id
    return Judge(build_checker(cfg, fake=False), LlmJudgeClient(model=model))


def build_parts(cfg: Settings, wanted: tuple[str, ...]) -> tuple[list[Part], Judge | None]:
    index = ChromaIndex()
    parts: list[Part] = [Retrieval(index)] if "retrieval" in wanted else []
    if wanted == ("retrieval",):
        return parts, None
    model, checker = build_model(cfg), build_checker(cfg, fake=False)
    judge = build_judge(cfg)
    if "generation" in wanted:
        parts.append(Generation(model, build_checker(cfg, fake=True), index, judge))
    if "full" in wanted:
        parts.append(Workflow(model, checker, index, judge))
    return parts, judge


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the knowledge answers")
    parser.add_argument("--part", choices=("all", *PARTS), default="all")
    parser.add_argument("--split", choices=("all", "dev", "test"), default="all")
    parser.add_argument("--limit", type=int, default=0, help="only the first questions")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    load_env()
    cfg = settings()
    logging.getLogger("backend").setLevel(logging.ERROR)
    wanted = PARTS if args.part == "all" else (args.part,)
    if wanted != ("retrieval",):
        require_decider(cfg)

    cases = load_cases(args.split)[: args.limit or None]
    langfuse.start(cfg, environment="evals")
    parts, judge = build_parts(cfg, wanted)
    partial = args.limit or args.split != "all"
    out = args.out or (STATE_DIR if partial else ROOT / "evals" / "reports") / "rag.md"
    run_name = f"{datetime.now(UTC):%Y-%m-%d %H:%M:%S}"
    runs = []
    try:
        for part in parts:
            print(f"Running {part.name}: {len(part.cases(cases))} questions ...", flush=True)
            runs.append(run_part(part, cases, run_name=run_name))
    finally:
        langfuse.stop()
    print("\n" + save(out, runs, {"model": cfg.model_id if judge else "no model"}))
    if judge:
        print("Judged by: " + ", ".join(f"{who} {n}" for who, n in judge.decided_by.items()))
    print(f"Report: {out}")
    return 1 if any(r.error for run in runs for r in run.rows) else 0


def require_decider(cfg: Settings) -> None:
    """Stop early without the Decider. The first question is slow while it loads, so ask one."""
    client = HttpDeciderClient(cfg.decider_url, timeout_s=90.0)
    try:
        asyncio.run(
            client.ask(
                "Customer: hello", {"ready": NoulQuestion(instructions="Is this a greeting?")}
            )
        )
    except DeciderError as exc:
        raise SystemExit(
            f"The Decider does not answer at {cfg.decider_url}. Start it with: make decider"
        ) from exc


if __name__ == "__main__":
    raise SystemExit(main())
