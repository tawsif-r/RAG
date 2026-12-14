"""Calls the real Gemini API. Run with: pytest -m live"""

import pytest

from rag.config import Settings
from rag.embeddings import GeminiEmbedder
from rag.providers.gemini import GeminiProvider

pytestmark = pytest.mark.live

SETTINGS = Settings.load()


@pytest.fixture(autouse=True)
def need_key():
    if not SETTINGS.gemini_api_key:
        pytest.skip("GEMINI_API_KEY is not set")


def test_embeddings_return_one_vector_per_text():
    embedder = GeminiEmbedder(SETTINGS.embedding_model, SETTINGS.embedding_dim, SETTINGS.gemini_api_key)
    vectors = embedder.embed_documents(["a cat sat", "tax law", "a kitten rested"], "t.md")
    assert [len(v) for v in vectors] == [SETTINGS.embedding_dim] * 3
    similarity = lambda a, b: sum(x * y for x, y in zip(a, b))
    assert similarity(vectors[0], vectors[2]) > similarity(vectors[0], vectors[1])


def test_chat_streams_an_answer():
    provider = GeminiProvider()
    assert provider.preferred_model in provider.list_models(SETTINGS.gemini_api_key)
    answer = "".join(
        provider.stream(
            provider.preferred_model, "Answer in one word.",
            [{"role": "user", "content": "Capital of France?"}], SETTINGS.gemini_api_key,
        )
    )
    assert "Paris" in answer
