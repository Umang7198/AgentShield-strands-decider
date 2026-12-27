"""The questions of the RAG evals, read from ``cases.yaml``."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

CASES_PATH = Path(__file__).resolve().parent / "cases.yaml"


class CaseType(StrEnum):
    DIRECT = "direct"
    REWORDED = "reworded"
    INDIRECT = "indirect"
    TYPO = "typo"
    TWO_PASSAGES = "two_passages"
    UNANSWERABLE = "unanswerable"


class Case(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    split: Literal["dev", "test"]
    type: CaseType
    question: str
    passages: tuple[str, ...] = ()
    facts: tuple[str, ...] = ()

    @property
    def answerable(self) -> bool:
        return self.type is not CaseType.UNANSWERABLE

    @model_validator(mode="after")
    def _complete(self) -> Case:
        if self.answerable != bool(self.passages) or self.answerable != bool(self.facts):
            raise ValueError(
                f"{self.id}: answerable questions need passages and facts, others none"
            )
        return self


def load_cases(split: str = "all", path: Path = CASES_PATH) -> tuple[Case, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases = tuple(Case.model_validate(item) for item in raw)
    if len({c.id for c in cases}) != len(cases):
        raise ValueError("two cases have the same id")
    return tuple(c for c in cases if split in ("all", c.split))
