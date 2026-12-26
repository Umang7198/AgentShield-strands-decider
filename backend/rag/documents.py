"""Read ``data/knowledge/*.md`` and cut it into passages, one per ``##`` section."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from backend.config import KNOWLEDGE_DIR

MAX_PASSAGE_CHARS = 700
"""Longer sections are split between paragraphs, so the Decider can always read whole passages."""


class Passage(BaseModel):
    """One searchable piece of a document.

    ``id`` is built from the file and heading (``returns#return-window``). It stays the same when
    other sections change, so evals can name the passage that should be found.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    text: str
    source: str
    document: str = ""

    @property
    def search_text(self) -> str:
        """What is embedded: the headings give short sections their context."""
        return "\n".join(part for part in (self.document, self.title, self.text) if part)


def load_passages(root: Path | None = None) -> tuple[Passage, ...]:
    folder = root or KNOWLEDGE_DIR
    passages = [p for path in sorted(folder.glob("*.md")) for p in split_markdown(path)]
    if not passages:
        raise FileNotFoundError(f"no knowledge documents (*.md) in {folder}")
    return tuple(passages)


def split_markdown(path: Path) -> list[Passage]:
    text = path.read_text(encoding="utf-8")
    document = path.stem.replace("-", " ").capitalize()
    if match := re.match(r"\s*# (.+)\n", text):
        document = match.group(1).strip()
        text = text[match.end() :]

    parts = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
    sections = [(document, parts[0]), *zip(parts[1::2], parts[2::2], strict=True)]

    out: list[Passage] = []
    used: set[str] = set()
    for title, body in sections:
        for piece in _split_long(body.strip()):
            base = f"{path.stem}#{_slug(title)}"
            passage_id, n = base, 2
            while passage_id in used:
                passage_id, n = f"{base}-{n}", n + 1
            used.add(passage_id)
            out.append(
                Passage(
                    id=passage_id,
                    title=title.strip(),
                    text=piece,
                    source=path.name,
                    document=document,
                )
            )
    return out


def _split_long(text: str) -> list[str]:
    if len(text) <= MAX_PASSAGE_CHARS:
        return [text] if text else []
    pieces: list[str] = []
    current = ""
    # Paragraph, line, then sentence breaks; a single longer sentence is cut at the limit.
    for unit in re.split(r"(?<=\n)|(?<=[.!?]) ", text):
        while len(unit) > MAX_PASSAGE_CHARS:
            pieces.extend(p for p in (current.strip(), unit[:MAX_PASSAGE_CHARS].strip()) if p)
            current, unit = "", unit[MAX_PASSAGE_CHARS:]
        joiner = "" if not current or current.endswith("\n") else " "
        if len(current) + len(joiner) + len(unit) > MAX_PASSAGE_CHARS:
            pieces.append(current.strip())
            current, joiner = "", ""
        current += joiner + unit
    if current.strip():
        pieces.append(current.strip())
    return pieces


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "section"
