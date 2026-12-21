"""Add, update and delete documents inside one box."""

from __future__ import annotations

import hashlib
import shutil
import threading
from collections import defaultdict
from pathlib import Path

from rag import loaders
from rag.chunking import chunk
from rag.embeddings import Embedder
from rag.errors import RagError
from rag.registry import Box, Document, Registry, new_id
from rag.store import VectorStore


def clean_filename(name: str) -> str:
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if c.isprintable()).strip()
    if not name or name.startswith(".") or len(name.encode()) > 200:
        raise RagError("Invalid file name.")
    if Path(name).suffix.lower() not in loaders.LOADERS:
        raise RagError(f"Unsupported file type. Use one of: {', '.join(loaders.LOADERS)}.")
    return name


class Library:
    def __init__(self, registry: Registry, store: VectorStore, boxes_dir: Path) -> None:
        self.registry, self.store, self.boxes_dir = registry, store, boxes_dir
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)

    def add_document(self, box_id: str, filename: str, data: bytes, embedder: Embedder) -> Document:
        """Index a file. On failure, any earlier version of it stays searchable."""
        filename = clean_filename(filename)
        with self._locks[box_id]:
            box = self.registry.get_box(box_id)
            digest = hashlib.sha256(data).hexdigest()
            existing = self.registry.find_document(box_id, filename)
            if existing and existing.sha256 == digest and existing.status == "ready":
                return existing
            doc_id = existing.id if existing else new_id()
            try:
                count = self._index(box, doc_id, filename, digest, data, embedder)
            except RagError as error:
                return self._record_failure(box_id, doc_id, filename, digest, existing, str(error))
            return self.registry.save_document(
                doc_id=doc_id, box_id=box_id, filename=filename, sha256=digest,
                chunk_count=count, status="ready",
            )

    def _index(
        self, box: Box, doc_id: str, filename: str, digest: str, data: bytes, embedder: Embedder
    ) -> int:
        chunks = chunk(loaders.load(filename, data), box.chunk_size, box.chunk_overlap)
        if not chunks:
            raise RagError("No text found.")
        vectors = embedder.embed_documents([c.text for c in chunks], filename)

        # Everything that can fail remotely is done; only now touch stored data.
        ids = [f"{doc_id}:{digest[:16]}:{i}" for i in range(len(chunks))]
        metadatas = [
            {
                "doc_id": doc_id,
                "filename": filename,
                **({"page": c.page} if c.page is not None else {}),
                **({"sheet": c.sheet} if c.sheet else {}),
            }
            for c in chunks
        ]
        old_ids = set(self.store.document_ids(box.id, doc_id)) - set(ids)
        self.store.add(box.id, ids, [c.text for c in chunks], vectors, metadatas)
        self.store.delete(box.id, list(old_ids))

        folder = self.boxes_dir / box.id / "files"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / filename).write_bytes(data)
        return len(chunks)

    def _record_failure(
        self, box_id: str, doc_id: str, filename: str, digest: str,
        existing: Document | None, message: str,
    ) -> Document:
        keeps_old = existing is not None and existing.chunk_count > 0
        return self.registry.save_document(
            doc_id=doc_id, box_id=box_id, filename=filename,
            sha256=existing.sha256 if keeps_old else digest,
            chunk_count=existing.chunk_count if keeps_old else 0,
            status="error",
            error=f"{message} The previous version is still searchable." if keeps_old else message,
        )

    def delete_document(self, box_id: str, doc_id: str) -> None:
        with self._locks[box_id]:
            document = self.registry.get_document(box_id, doc_id)
            self.store.delete(box_id, self.store.document_ids(box_id, doc_id))
            (self.boxes_dir / box_id / "files" / document.filename).unlink(missing_ok=True)
            self.registry.delete_document(box_id, doc_id)

    def delete_box(self, box_id: str) -> None:
        with self._locks[box_id]:
            self.registry.get_box(box_id)
            self.store.delete_box(box_id)
            shutil.rmtree(self.boxes_dir / box_id, ignore_errors=True)
            self.registry.delete_box(box_id)
