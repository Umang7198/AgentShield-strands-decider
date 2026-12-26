"""Search the passages by meaning. The app uses Chroma; tests use the in-memory version."""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

from backend.config import CHROMA_DIR
from backend.rag.documents import Passage, load_passages
from backend.rag.embeddings import Embedder, HashEmbedder, MiniLmEmbedder

Ranked = tuple[tuple[Passage, float], ...]


class KnowledgeNotLoaded(RuntimeError):
    """The vector database is empty."""

    def __init__(self) -> None:
        super().__init__("The knowledge base is empty. Run: make ingest")


class VectorIndex(Protocol):
    def search(self, query: str, k: int = 4) -> Ranked: ...
    def passages(self) -> tuple[Passage, ...]: ...


class InMemoryIndex:
    def __init__(self, passages: Sequence[Passage], embedder: Embedder) -> None:
        self._passages = tuple(passages)
        self._embedder = embedder
        self._vectors = embedder.embed([p.search_text for p in self._passages])

    @classmethod
    def for_tests(cls) -> InMemoryIndex:
        """The real documents with the offline embedder."""
        return cls(load_passages(), HashEmbedder())

    def passages(self) -> tuple[Passage, ...]:
        return self._passages

    def search(self, query: str, k: int = 4) -> Ranked:
        q = self._embedder.embed([query])[0]
        scored = [
            (passage, _cosine(q, vec))
            for passage, vec in zip(self._passages, self._vectors, strict=True)
        ]
        scored.sort(key=lambda item: item[1], reverse=True)
        return tuple(scored[: max(1, k)])


class ChromaIndex:
    """Reads what ``backend.rag.ingest`` saved. Raises :class:`KnowledgeNotLoaded` if empty."""

    def __init__(self, embedder: Embedder | None = None, path: Path | None = None) -> None:
        self._embedder = embedder or MiniLmEmbedder()
        self._collection = open_collection(self._embedder, path)
        if self._collection.count() == 0:
            raise KnowledgeNotLoaded

    def passages(self) -> tuple[Passage, ...]:
        rows = self._collection.get(include=["documents", "metadatas"])
        found = [
            _passage(pid, text, meta)
            for pid, text, meta in zip(
                rows["ids"], rows["documents"], rows["metadatas"], strict=True
            )
        ]
        return tuple(sorted(found, key=lambda p: (p.source, p.id)))

    def search(self, query: str, k: int = 4) -> Ranked:
        rows = self._collection.query(
            query_embeddings=self._embedder.embed([query]),
            n_results=max(1, k),
            include=["documents", "metadatas", "distances"],
        )
        return tuple(
            (_passage(pid, text, meta), 1.0 - float(distance))
            for pid, text, meta, distance in zip(
                rows["ids"][0],
                rows["documents"][0],
                rows["metadatas"][0],
                rows["distances"][0],
                strict=True,
            )
        )


def open_collection(embedder: Embedder, path: Path | None = None) -> Any:
    """The saved Chroma collection. Each embedder has its own, so vectors never mix."""
    import chromadb
    from chromadb.config import Settings as ChromaSettings

    folder = path or CHROMA_DIR
    folder.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(
        path=str(folder), settings=ChromaSettings(anonymized_telemetry=False)
    )
    return client.get_or_create_collection(
        f"knowledge_{embedder.name}",
        metadata={"hnsw:space": "cosine"},
        embedding_function=None,
    )


def _passage(passage_id: str, text: str, meta: Any) -> Passage:
    return Passage(
        id=passage_id,
        title=meta["title"],
        text=text,
        source=meta["source"],
        document=meta["document"],
    )


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na and nb else 0.0
