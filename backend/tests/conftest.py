from __future__ import annotations

import hashlib
import io
import json
import re
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from rag.api import create_app
from rag.config import Settings
from rag.errors import ProviderError
from rag.providers.base import Messages, Provider

DIM = 64


class FakeEmbedder:
    """Deterministic bag-of-words vectors, so similar wording gives similar vectors."""

    def __init__(self) -> None:
        self.document_calls = 0
        self.fail = False
        self.keys: list[str | None] = []

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * DIM
        for word in re.findall(r"\w+", text.lower()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM] += 1.0
        vector[0] += 0.01  # never all zeros
        return vector

    def embed_documents(self, texts: list[str], title: str) -> list[list[float]]:
        if self.fail:
            raise ProviderError("embedding is down")
        self.document_calls += 1
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class FakeProvider(Provider):
    """Answers with the prompt it was given, so tests can see what reached the model."""

    id = "fake"
    label = "Fake"

    def _list_models(self, key):
        return ["b-model", "a-model"]

    def _stream(self, model: str, system: str, messages: Messages, key) -> Iterator[str]:
        if model == "boom":
            raise RuntimeError(f"rejected key {key}")
        yield messages[-1]["content"]


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        storage_dir=tmp_path / "storage", frontend_dist=tmp_path / "none",
        embedding_dim=DIM, chunk_size=200, chunk_overlap=20, max_upload_bytes=100_000,
    )


@pytest.fixture
def client(settings, embedder) -> TestClient:
    def factory(model, dim, key):
        embedder.keys.append(key)
        return embedder

    return TestClient(create_app(settings, factory, {"fake": FakeProvider()}))


def make_box(client: TestClient, name: str) -> str:
    response = client.post("/api/boxes", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def upload(client: TestClient, box_id: str, name: str, content: str | bytes) -> dict:
    data = content.encode() if isinstance(content, str) else content
    response = client.post(
        f"/api/boxes/{box_id}/documents", files={"file": (name, io.BytesIO(data))}
    )
    assert response.status_code == 200, response.text
    return response.json()


def ask(client: TestClient, box_id: str, question: str, model: str = "a-model", **kwargs) -> dict:
    kwargs.setdefault("headers", {"X-Provider-Key": "test-key"})
    response = client.post(
        f"/api/boxes/{box_id}/chat",
        json={"provider": "fake", "model": model, "question": question},
        **kwargs,
    )
    assert response.status_code == 200, response.text
    out = {"sources": [], "answer": "", "errors": [], "raw": response.text}
    for block in response.text.strip().split("\n\n"):
        event, data = block.split("\n", 1)
        kind, value = event.removeprefix("event: "), json.loads(data.removeprefix("data: "))
        if kind == "sources":
            out["sources"] = value
        elif kind == "delta":
            out["answer"] += value
        elif kind == "error":
            out["errors"].append(value)
    return out
