from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    storage_dir: Path = REPO_ROOT / "storage"
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"
    gemini_api_key: str | None = field(default=None, repr=False)
    embedding_model: str = "gemini-embedding-2"
    embedding_dim: int = 768
    chunk_size: int = 1000
    chunk_overlap: int = 150
    top_k: int = 6
    min_score: float | None = None
    max_upload_bytes: int = 25 * 1024 * 1024
    ollama_host: str = "http://127.0.0.1:11434"

    @classmethod
    def load(cls) -> Settings:
        load_dotenv(REPO_ROOT / ".env")
        env = os.environ
        min_score = env.get("RAG_MIN_SCORE")
        return cls(
            storage_dir=Path(env.get("RAG_STORAGE_DIR", cls.storage_dir)),
            gemini_api_key=env.get("GEMINI_API_KEY") or None,
            top_k=int(env.get("RAG_TOP_K", cls.top_k)),
            min_score=float(min_score) if min_score else None,
            ollama_host=env.get("OLLAMA_HOST") or cls.ollama_host,
        )
