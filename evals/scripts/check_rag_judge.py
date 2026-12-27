"""How often does the judge agree with a person? Compares it with the hand labels.

``labels.json`` holds real replies from Maya. The judge was tuned on the ``tuning`` set, so only
the ``check`` set shows how good it is. ``null`` means the person was not sure; it is left out.
"""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from backend.config import load_env, settings
from backend.rag import ChromaIndex
from evals.rag.cases import load_cases
from evals.rag.judge import Judge, judge_state
from evals.scripts.run_rag import build_judge, require_decider

LABELS_PATH = Path(__file__).resolve().parents[1] / "rag" / "labels.json"


async def compare(judge: Judge, labels: list[dict[str, Any]], texts: dict[str, str]) -> list[str]:
    """One line per set and question, such as ``check facts: 40 of 40``."""
    cases = {c.id: c for c in load_cases()}
    limit = asyncio.Semaphore(4)
    agreed: dict[str, list[bool]] = defaultdict(list)

    async def one(label: dict[str, Any]) -> None:
        case = cases[label["case"]]
        state = judge_state(case.question, label["reply"], [texts[p] for p in label["passages"]])
        async with limit:
            answers = await judge.answers(case, state)
            unsupported = await judge.unsupported(label["reply"], state)
        pairs = [
            ("facts", want, answers[f"fact:{i}"]) for i, want in enumerate(label.get("facts", []))
        ]
        pairs.append(("supported", label["supported"], not unsupported))
        if "declined" in label:
            pairs.append(("says it does not know", label["declined"], answers["declined"]))
        for kind, want, got in pairs:
            if want is not None:
                agreed[f"{label['set']} {kind}"].append(want == got)

    await asyncio.gather(*(one(label) for label in labels))
    return [
        f"{name}: {sum(v)} of {len(v)} ({sum(v) / len(v):.0%})"
        for name, v in sorted(agreed.items())
    ]


def main() -> int:
    load_env()
    cfg = settings()
    require_decider(cfg)
    labels = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
    texts = {p.id: p.text for p in ChromaIndex().passages()}
    print("Judge agrees with the hand labels:")
    print("\n".join(asyncio.run(compare(build_judge(cfg), labels, texts))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
