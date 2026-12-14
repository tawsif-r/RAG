from __future__ import annotations

import re
import time
from collections.abc import Callable
from typing import Protocol

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from rag.errors import ProviderError, RagError, scrub


class Embedder(Protocol):
    def embed_documents(self, texts: list[str], title: str) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


EmbedderFactory = Callable[[str, int, "str | None"], Embedder]  # (model, dimensions, api_key)


def _suggested_delay(message: str) -> float | None:
    """Rate-limit replies end with e.g. "Please retry in 50.4s"."""
    match = re.search(r"retry in (\d+(?:\.\d+)?)s", message or "")
    return float(match.group(1)) if match else None


class GeminiEmbedder:
    """gemini-embedding-2 takes no task_type, so the task is written into the text."""

    BATCH = 50
    ATTEMPTS = 8
    MAX_WAIT = 65.0  # the free tier's limit is per minute

    def __init__(
        self, model: str, dim: int, api_key: str | None, *,
        client: genai.Client | None = None, sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key and client is None:
            raise RagError("A Gemini API key is needed for embeddings.")
        self.model, self.dim = model, dim
        self._key = api_key
        options = types.HttpOptions(timeout=60_000)
        self._client = client or genai.Client(api_key=api_key, http_options=options)
        self._sleep = sleep

    def embed_documents(self, texts: list[str], title: str) -> list[list[float]]:
        prepared = [f"title: {title or 'none'} | text: {text}" for text in texts]
        vectors: list[list[float]] = []
        for start in range(0, len(prepared), self.BATCH):
            vectors.extend(self._embed(prepared[start : start + self.BATCH]))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self._embed([f"task: question answering | query: {text}"])[0]

    def _delay(self, error: genai_errors.APIError, attempt: int) -> float:
        suggested = _suggested_delay(error.message or "")
        return min(suggested + 1 if suggested else 2**attempt, self.MAX_WAIT)

    def _embed(self, texts: list[str]) -> list[list[float]]:
        # One Content per text: a plain list of strings returns a single combined vector.
        contents = [types.Content(parts=[types.Part(text=text)]) for text in texts]
        config = types.EmbedContentConfig(output_dimensionality=self.dim)
        for attempt in range(1, self.ATTEMPTS + 1):
            try:
                response = self._client.models.embed_content(
                    model=self.model, contents=contents, config=config
                )
                break
            except genai_errors.APIError as error:
                retryable = error.code == 429 or (error.code or 0) >= 500
                if not retryable or attempt == self.ATTEMPTS:
                    raise ProviderError(
                        scrub(f"Gemini embedding failed: {error.message}", self._key)
                    ) from None
                self._sleep(self._delay(error, attempt))
            except Exception as error:
                raise ProviderError(f"Gemini embedding failed ({type(error).__name__}).") from None
        vectors = [list(e.values) for e in response.embeddings or []]
        if len(vectors) != len(texts):
            raise ProviderError(f"Gemini returned {len(vectors)} vectors for {len(texts)} texts.")
        return vectors
