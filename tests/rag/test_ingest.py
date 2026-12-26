from pathlib import Path

import pytest

from backend.rag import ChromaIndex, HashEmbedder, KnowledgeNotLoaded, load_passages
from backend.rag.checks import MAX_CONTEXT_CHARS
from backend.rag.documents import MAX_PASSAGE_CHARS, split_markdown
from backend.rag.ingest import IngestReport, ingest


@pytest.fixture
def docs(tmp_path: Path) -> Path:
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "a.md").write_text("# Returns\n\n## Window\n\nFourteen days.\n\n## Label\n\nFree.\n")
    (folder / "b.md").write_text("# Shipping\n\n## Speed\n\nThree days.\n")
    return folder


def run(docs: Path) -> IngestReport:
    return ingest(documents_dir=docs, database_dir=docs.parent / "chroma", embedder=HashEmbedder())


def open_index(docs: Path) -> ChromaIndex:
    return ChromaIndex(HashEmbedder(), docs.parent / "chroma")


def test_loads_everything_then_changes_nothing(docs: Path) -> None:
    assert run(docs) == IngestReport(documents=2, added=3, updated=0, removed=0, unchanged=0)
    assert run(docs) == IngestReport(documents=2, added=0, updated=0, removed=0, unchanged=3)


def test_picks_up_edits_and_deletions(docs: Path) -> None:
    run(docs)
    (docs / "a.md").write_text("# Returns\n\n## Window\n\nThirty days.\n")
    (docs / "b.md").unlink()
    assert run(docs) == IngestReport(documents=1, added=0, updated=1, removed=2, unchanged=0)
    (only,) = open_index(docs).passages()
    assert (only.id, only.text, only.document) == ("a#window", "Thirty days.", "Returns")


def test_saved_passages_can_be_searched(docs: Path) -> None:
    run(docs)
    (best, score), *_ = open_index(docs).search("shipping speed three days")
    assert best.id == "b#speed"
    assert score > 0.5


def test_empty_database_says_what_to_do(docs: Path) -> None:
    with pytest.raises(KnowledgeNotLoaded, match="make ingest"):
        open_index(docs)


def test_long_sections_are_split_without_losing_text(tmp_path: Path) -> None:
    sentences = [f"Sentence number {i} says something useful." for i in range(60)]
    path = tmp_path / "long.md"
    path.write_text("# Long\n\n## Part\n\n" + " ".join(sentences) + "\n\n" + "x" * 1500)
    pieces = split_markdown(path)
    assert len({p.id for p in pieces}) == len(pieces) > 1
    assert all(len(p.text) <= MAX_PASSAGE_CHARS for p in pieces)
    joined = " ".join(p.text for p in pieces)
    assert all(s in joined for s in sentences)
    assert joined.count("x") == 1500


def test_real_documents_have_unique_ids_and_fit_the_decider() -> None:
    passages = load_passages()
    assert len({p.id for p in passages}) == len(passages)
    longest = max(len(f"[{p.title}] {p.text}\n\n") for p in passages)
    assert longest * 8 <= MAX_CONTEXT_CHARS
