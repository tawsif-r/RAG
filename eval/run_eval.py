"""How often does the right passage appear in the top results? Calls Gemini.

Usage: python eval/run_eval.py
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from rag import pipeline
from rag.config import REPO_ROOT, Settings
from rag.embeddings import GeminiEmbedder
from rag.ingest import Library
from rag.registry import Registry
from rag.store import VectorStore

BOOK = REPO_ROOT / "data" / "books" / "alice_in_wonderland.md"


def normalise(text: str) -> str:
    return " ".join(text.replace("-", " ").split()).lower()


def main() -> None:
    settings = Settings.load()
    cases = [json.loads(line) for line in (REPO_ROOT / "eval" / "alice.jsonl").read_text().splitlines()]
    book = BOOK.read_bytes()
    for case in cases:  # a typo here would look like a retrieval failure
        assert normalise(case["expect"]) in normalise(book.decode()), case["expect"]

    embedder = GeminiEmbedder(settings.embedding_model, settings.embedding_dim, settings.gemini_api_key)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        registry, store = Registry(root / "registry.sqlite3"), VectorStore(root / "chroma")
        library = Library(registry, store, root / "boxes")
        box = registry.create_box(
            "eval", embedding_model=settings.embedding_model, embedding_dim=settings.embedding_dim,
            chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap,
        )
        document = library.add_document(box.id, BOOK.name, book, embedder)
        if document.status != "ready":
            raise SystemExit(document.error)
        print(f"Indexed {document.chunk_count} chunks.")

        ranks = []
        for case in cases:
            hits = pipeline.retrieve(store, embedder, box.id, case["question"], [], settings.top_k)
            rank = next(
                (n for n, h in enumerate(hits, 1) if normalise(case["expect"]) in normalise(h.text)), None
            )
            ranks.append(rank)
            print(f"  {'hit @' + str(rank) if rank else 'MISS ':7} {case['question']}")

    found = [r for r in ranks if r]
    print(f"\nTop {settings.top_k}: {len(found)}/{len(cases)}   first place: {found.count(1)}/{len(cases)}")


if __name__ == "__main__":
    main()
