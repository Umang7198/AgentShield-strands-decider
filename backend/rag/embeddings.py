"""Turn text into vectors. The app uses MiniLM; tests use the hash version."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from typing import Protocol


class Embedder(Protocol):
    name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class HashEmbedder:
    """Deterministic bag-of-words vectors for tests: no download, but poor search quality."""

    name = "hash"

    def __init__(self, dim: int = 64) -> None:
        if dim < 8:
            raise ValueError("dim must be at least 8")
        self.dim = dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [_hash_vector(text, self.dim) for text in texts]


class MiniLmEmbedder:
    """all-MiniLM-L6-v2 on the CPU, bundled with Chroma. No API key.

    The first use downloads the model (about 80 MB) to ``~/.cache/chroma``.
    """

    name = "minilm"

    def __init__(self) -> None:
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        self._model = ONNXMiniLM_L6_V2()

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[float(x) for x in row] for row in self._model(list(texts))]


def _hash_vector(text: str, dim: int) -> list[float]:
    vec = [0.0] * dim
    for token in _tokens(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:2], "little") % dim
        sign = 1.0 if digest[2] % 2 == 0 else -1.0
        vec[idx] += sign
    return _l2(vec)


def _tokens(text: str) -> list[str]:
    return [
        part for part in "".join(ch.lower() if ch.isalnum() else " " for ch in text).split() if part
    ]


def _l2(vec: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0:
        return list(vec)
    return [x / norm for x in vec]
