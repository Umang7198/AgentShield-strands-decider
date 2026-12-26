"""Load ``data/knowledge/*.md`` into the vector database.

    make ingest

Run it after editing the documents. Only new or changed passages are embedded, and passages whose
text is gone are removed, so running it again is quick and safe.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from backend.rag.documents import Passage, load_passages
from backend.rag.embeddings import Embedder, MiniLmEmbedder
from backend.rag.index import open_collection


@dataclass(frozen=True)
class IngestReport:
    documents: int
    added: int
    updated: int
    removed: int
    unchanged: int

    @property
    def total(self) -> int:
        return self.added + self.updated + self.unchanged


def ingest(
    *,
    documents_dir: Path | None = None,
    database_dir: Path | None = None,
    embedder: Embedder | None = None,
) -> IngestReport:
    encoder = embedder or MiniLmEmbedder()
    passages = load_passages(documents_dir)
    collection = open_collection(encoder, database_dir)

    saved_rows = collection.get(include=["metadatas"])
    saved = {
        pid: meta["fingerprint"]
        for pid, meta in zip(saved_rows["ids"], saved_rows["metadatas"], strict=True)
    }
    changed = [p for p in passages if saved.get(p.id) != _fingerprint(p)]
    removed = sorted(set(saved) - {p.id for p in passages})

    if changed:
        collection.upsert(
            ids=[p.id for p in changed],
            embeddings=encoder.embed([p.search_text for p in changed]),
            documents=[p.text for p in changed],
            metadatas=[
                {
                    "title": p.title,
                    "source": p.source,
                    "document": p.document,
                    "fingerprint": _fingerprint(p),
                }
                for p in changed
            ],
        )
    if removed:
        collection.delete(ids=removed)

    added = sum(p.id not in saved for p in changed)
    return IngestReport(
        documents=len({p.source for p in passages}),
        added=added,
        updated=len(changed) - added,
        removed=len(removed),
        unchanged=len(passages) - len(changed),
    )


def _fingerprint(passage: Passage) -> str:
    return hashlib.sha256(passage.model_dump_json().encode("utf-8")).hexdigest()


def main() -> int:
    report = ingest()
    print(
        f"Knowledge base ready: {report.documents} documents, {report.total} passages "
        f"({report.added} added, {report.updated} updated, {report.removed} removed, "
        f"{report.unchanged} unchanged)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
