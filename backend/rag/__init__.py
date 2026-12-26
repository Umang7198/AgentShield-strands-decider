"""Answer policy questions from the shop's documents.

``ingest`` loads the documents, ``index`` searches them, and ``answer`` asks the Decider whether
what was found is relevant and sufficient before Maya may use it.
"""

from backend.rag.answer import KnowledgeSearch, RagAction, RagAnswer
from backend.rag.documents import Passage, load_passages
from backend.rag.embeddings import Embedder, HashEmbedder, MiniLmEmbedder
from backend.rag.index import ChromaIndex, InMemoryIndex, KnowledgeNotLoaded, VectorIndex

__all__ = [
    "ChromaIndex",
    "Embedder",
    "HashEmbedder",
    "InMemoryIndex",
    "KnowledgeNotLoaded",
    "KnowledgeSearch",
    "MiniLmEmbedder",
    "Passage",
    "RagAction",
    "RagAnswer",
    "VectorIndex",
    "load_passages",
]
