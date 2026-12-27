"""Scores of one question, and averages over many. No model is involved here."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

Scores = dict[str, float]


def retrieval_scores(needed: Sequence[str], ranked: Sequence[str], k: int = 4) -> Scores:
    """``ranked`` holds passage ids, best first."""
    top = ranked[:k]
    found = [p for p in needed if p in top]
    first = next((i for i, p in enumerate(top, start=1) if p in needed), None)
    return {
        "hit": float(bool(found)),
        "recall": len(found) / len(needed),
        "mrr": 1 / first if first else 0.0,
    }


def gate_correct(needed: Sequence[str], found: Iterable[str], opened: bool) -> float:
    """The gate should let Maya answer exactly when everything needed was found."""
    return float(opened == (bool(needed) and set(needed) <= set(found)))


def averages(rows: Iterable[Mapping[str, float]]) -> dict[str, tuple[float, int]]:
    """name -> (average, number of questions it applies to)"""
    values: dict[str, list[float]] = {}
    for row in rows:
        for name, value in row.items():
            values.setdefault(name, []).append(value)
    return {name: (sum(v) / len(v), len(v)) for name, v in values.items()}
