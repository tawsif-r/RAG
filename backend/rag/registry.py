from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from rag.errors import ConflictError, NotFoundError

COLORS = ("#f59e0b", "#2dd4bf", "#a78bfa", "#fb7185", "#38bdf8", "#a3e635", "#f472b6", "#fb923c")

SCHEMA = """
CREATE TABLE IF NOT EXISTS boxes (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    color TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    embedding_dim INTEGER NOT NULL,
    chunk_size INTEGER NOT NULL,
    chunk_overlap INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    box_id TEXT NOT NULL REFERENCES boxes(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    chunk_count INTEGER NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    updated_at TEXT NOT NULL,
    UNIQUE (box_id, filename)
);
"""


@dataclass(frozen=True)
class Box:
    id: str
    name: str
    color: str
    embedding_model: str
    embedding_dim: int
    chunk_size: int
    chunk_overlap: int
    created_at: str
    document_count: int = 0
    chunk_count: int = 0


@dataclass(frozen=True)
class Document:
    id: str
    box_id: str
    filename: str
    sha256: str
    chunk_count: int
    status: str  # "ready" or "error"
    error: str | None
    updated_at: str


def new_id() -> str:
    return uuid.uuid4().hex


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Registry:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    _BOX_QUERY = """
        SELECT b.*, COUNT(d.id) AS document_count, COALESCE(SUM(d.chunk_count), 0) AS chunk_count
        FROM boxes b LEFT JOIN documents d ON d.box_id = b.id
    """

    def list_boxes(self) -> list[Box]:
        with self._connect() as db:
            rows = db.execute(f"{self._BOX_QUERY} GROUP BY b.id ORDER BY b.created_at").fetchall()
        return [Box(**row) for row in rows]

    def get_box(self, box_id: str) -> Box:
        with self._connect() as db:
            row = db.execute(f"{self._BOX_QUERY} WHERE b.id = ? GROUP BY b.id", (box_id,)).fetchone()
        if row is None:
            raise NotFoundError("Bottle not found.")
        return Box(**row)

    def create_box(
        self, name: str, *, embedding_model: str, embedding_dim: int, chunk_size: int, chunk_overlap: int
    ) -> Box:
        box_id = new_id()
        try:
            with self._connect() as db:
                used = db.execute("SELECT COUNT(*) FROM boxes").fetchone()[0]
                db.execute(
                    "INSERT INTO boxes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (box_id, name, COLORS[used % len(COLORS)], embedding_model, embedding_dim,
                     chunk_size, chunk_overlap, _now()),
                )
        except sqlite3.IntegrityError:
            raise ConflictError(f"A bottle called '{name}' already exists.") from None
        return self.get_box(box_id)

    def rename_box(self, box_id: str, name: str) -> Box:
        self.get_box(box_id)
        try:
            with self._connect() as db:
                db.execute("UPDATE boxes SET name = ? WHERE id = ?", (name, box_id))
        except sqlite3.IntegrityError:
            raise ConflictError(f"A bottle called '{name}' already exists.") from None
        return self.get_box(box_id)

    def delete_box(self, box_id: str) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM boxes WHERE id = ?", (box_id,))

    def list_documents(self, box_id: str) -> list[Document]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM documents WHERE box_id = ? ORDER BY filename", (box_id,)
            ).fetchall()
        return [Document(**row) for row in rows]

    def find_document(self, box_id: str, filename: str) -> Document | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM documents WHERE box_id = ? AND filename = ?", (box_id, filename)
            ).fetchone()
        return Document(**row) if row else None

    def get_document(self, box_id: str, doc_id: str) -> Document:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM documents WHERE box_id = ? AND id = ?", (box_id, doc_id)
            ).fetchone()
        if row is None:
            raise NotFoundError("Document not found.")
        return Document(**row)

    def save_document(
        self, *, doc_id: str, box_id: str, filename: str, sha256: str, chunk_count: int,
        status: str, error: str | None = None,
    ) -> Document:
        with self._connect() as db:
            db.execute(
                """INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET sha256 = excluded.sha256,
                       chunk_count = excluded.chunk_count, status = excluded.status,
                       error = excluded.error, updated_at = excluded.updated_at""",
                (doc_id, box_id, filename, sha256, chunk_count, status, error, _now()),
            )
        return self.get_document(box_id, doc_id)

    def delete_document(self, box_id: str, doc_id: str) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM documents WHERE box_id = ? AND id = ?", (box_id, doc_id))
