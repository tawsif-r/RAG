"""Vector storage. Every box is a separate Chroma collection, so a query can only see one box."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings


@dataclass(frozen=True)
class Hit:
    text: str
    filename: str
    page: int | None
    score: float  # cosine similarity
    sheet: str | None = None


class VectorStore:
    def __init__(self, path: Path) -> None:
        self.client = chromadb.PersistentClient(
            path=str(path), settings=ChromaSettings(anonymized_telemetry=False)
        )

    def _collection(self, box_id: str):
        return self.client.get_or_create_collection(
            f"box-{box_id}", configuration={"hnsw": {"space": "cosine"}}, embedding_function=None
        )

    def add(
        self, box_id: str, ids: list[str], texts: list[str], vectors: list[list[float]],
        metadatas: list[dict],
    ) -> None:
        collection = self._collection(box_id)
        limit = self.client.get_max_batch_size()
        for start in range(0, len(ids), limit):
            end = start + limit
            collection.upsert(
                ids=ids[start:end], documents=texts[start:end],
                embeddings=vectors[start:end], metadatas=metadatas[start:end],
            )

    def document_ids(self, box_id: str, doc_id: str) -> list[str]:
        return self._collection(box_id).get(where={"doc_id": doc_id}, include=[])["ids"]

    def delete(self, box_id: str, ids: list[str]) -> None:
        if ids:
            self._collection(box_id).delete(ids=ids)

    def query(self, box_id: str, vector: list[float], k: int) -> list[Hit]:
        collection = self._collection(box_id)
        count = collection.count()
        if count == 0:
            return []
        result = collection.query(
            query_embeddings=[vector], n_results=min(k, count),
            include=["documents", "metadatas", "distances"],
        )
        return [
            Hit(
                text=text,
                filename=meta["filename"],
                page=meta.get("page"),
                score=1.0 - distance,
                sheet=meta.get("sheet"),
            )
            for text, meta, distance in zip(
                result["documents"][0], result["metadatas"][0], result["distances"][0]
            )
        ]

    def delete_box(self, box_id: str) -> None:
        self._collection(box_id)  # so deleting a box that never held a file is not an error
        self.client.delete_collection(f"box-{box_id}")
