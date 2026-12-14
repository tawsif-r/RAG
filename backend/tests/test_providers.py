from types import SimpleNamespace as NS

import httpx
import pytest
from google.genai import errors as genai_errors

from rag import pipeline
from rag.embeddings import GeminiEmbedder
from rag.errors import ProviderError, RagError
from rag.providers import anthropic, gemini, ollama, openai
from rag.store import Hit

MESSAGES = [
    {"role": "user", "content": "q1"},
    {"role": "assistant", "content": "a1"},
    {"role": "user", "content": "q2"},
]


class FakeModels:
    def __init__(self, failures: int = 0, code: int = 429) -> None:
        self.failures, self.code, self.calls = failures, code, []

    def embed_content(self, *, model, contents, config):
        if self.failures:
            self.failures -= 1
            raise genai_errors.APIError(self.code, {"error": {"message": "slow down KEY"}})
        self.calls.append(contents)
        return NS(embeddings=[NS(values=[1.0, 0.0]) for _ in contents])


def embedder(models: FakeModels) -> GeminiEmbedder:
    return GeminiEmbedder("m", 2, "KEY", client=NS(models=models), sleep=lambda s: None)


def test_gemini_embeds_one_content_per_text_in_batches():
    models = FakeModels()
    vectors = embedder(models).embed_documents([f"t{i}" for i in range(120)], "a.md")
    assert len(vectors) == 120
    assert [len(c) for c in models.calls] == [50, 50, 20]
    assert models.calls[0][0].parts[0].text == "title: a.md | text: t0"


def test_gemini_query_prefix():
    models = FakeModels()
    embedder(models).embed_query("why?")
    assert models.calls[0][0].parts[0].text == "task: question answering | query: why?"


def test_gemini_retries_rate_limits_then_gives_up_without_leaking_the_key():
    assert embedder(FakeModels(failures=2)).embed_query("x")
    with pytest.raises(ProviderError) as error:
        embedder(FakeModels(failures=20)).embed_query("x")
    assert "KEY" not in str(error.value) and "slow down" in str(error.value)


def test_gemini_waits_as_long_as_the_rate_limit_asks():
    class Limited(FakeModels):
        def embed_content(self, **kwargs):
            if self.failures:
                self.failures -= 1
                raise genai_errors.APIError(429, {"error": {"message": "Please retry in 50.4s."}})
            return super().embed_content(**kwargs)

    waits: list[float] = []
    GeminiEmbedder("m", 2, "k", client=NS(models=Limited(failures=2)), sleep=waits.append).embed_query("x")
    assert waits == [pytest.approx(51.4)] * 2


def test_gemini_does_not_retry_a_bad_request():
    models = FakeModels(failures=2, code=400)
    with pytest.raises(ProviderError):
        embedder(models).embed_query("x")
    assert models.failures == 1


def test_missing_key():
    with pytest.raises(RagError):
        GeminiEmbedder("m", 2, None)
    for provider in (gemini.GeminiProvider(), openai.OpenAIProvider(), anthropic.AnthropicProvider()):
        with pytest.raises(RagError):
            list(provider.stream("m", "s", MESSAGES, None))


def test_gemini_chat(monkeypatch):
    seen = {}

    def stream(**kwargs):
        seen.update(kwargs)
        return iter([NS(text="Hel"), NS(text=None), NS(text="lo")])

    models = NS(
        generate_content_stream=stream,
        list=lambda: [
            NS(name="models/gemini-x-flash", supported_actions=["generateContent"]),
            NS(name="models/gemini-x-flash-image", supported_actions=["generateContent"]),
            NS(name="models/gemini-embedding-2", supported_actions=["embedContent"]),
        ],
    )
    monkeypatch.setattr(gemini.genai, "Client", lambda **kwargs: NS(models=models))
    provider = gemini.GeminiProvider()
    assert provider.list_models("k") == ["gemini-x-flash"]
    assert "".join(provider.stream("m", "sys", MESSAGES, "k")) == "Hello"
    assert [c.role for c in seen["contents"]] == ["user", "model", "user"]
    assert seen["config"].system_instruction == "sys"


def test_gemini_timeout_is_explained(monkeypatch):
    def stream(**kwargs):
        raise httpx.ReadTimeout("The read operation timed out")

    client = NS(models=NS(generate_content_stream=stream))
    monkeypatch.setattr(gemini.genai, "Client", lambda **kwargs: client)
    with pytest.raises(ProviderError, match="did not respond in time"):
        list(gemini.GeminiProvider().stream("m", "s", MESSAGES, "k"))


def test_openai_chat(monkeypatch):
    seen = {}

    def create(**kwargs):
        seen.update(kwargs)
        return iter([NS(type="response.created"), NS(type="response.output_text.delta", delta="Hi")])

    models = NS(list=lambda: [NS(id="gpt-x"), NS(id="gpt-x-audio"), NS(id="text-embedding-3")])
    monkeypatch.setattr(openai, "OpenAI", lambda api_key: NS(models=models, responses=NS(create=create)))
    provider = openai.OpenAIProvider()
    assert provider.list_models("k") == ["gpt-x"]
    assert list(provider.stream("m", "sys", MESSAGES, "k")) == ["Hi"]
    assert seen["instructions"] == "sys" and seen["input"] == MESSAGES and seen["store"] is False


@pytest.mark.parametrize("reason,note", [("end_turn", None), ("max_tokens", "cut off"), ("refusal", "declined")])
def test_anthropic_chat(monkeypatch, reason, note):
    class Stream:
        text_stream = ["Hi"]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get_final_message(self):
            return NS(stop_reason=reason)

    messages = NS(stream=lambda **kwargs: Stream())
    monkeypatch.setattr(anthropic, "Anthropic", lambda api_key: NS(messages=messages))
    answer = "".join(anthropic.AnthropicProvider().stream("m", "s", MESSAGES, "k"))
    assert answer == "Hi" if note is None else note in answer


def test_ollama(monkeypatch):
    client = NS(
        list=lambda: NS(models=[NS(model="llama"), NS(model="nomic-embed-text")]),
        chat=lambda **kwargs: iter([NS(message=NS(content="Yo"))]),
    )
    monkeypatch.setattr(ollama.ollama, "Client", lambda **kwargs: client)
    provider = ollama.OllamaProvider("http://h")
    assert provider.list_models(None) == ["llama"]
    assert list(provider.stream("llama", "s", MESSAGES, None)) == ["Yo"]


def test_ollama_not_running():
    with pytest.raises(ProviderError, match="not running"):
        ollama.OllamaProvider("http://127.0.0.1:1").list_models(None)


def test_history_starts_with_a_user_turn_and_is_trimmed():
    history = [{"role": "assistant", "content": "stray"}] + MESSAGES[:2] * 5
    messages = pipeline.build_messages("q", [Hit("text", "f.pdf", 3, 0.9)], history)
    assert messages[0]["role"] == "user" and len(messages) <= pipeline.MAX_HISTORY + 1
    assert "[1] (f.pdf, page 3)" in messages[-1]["content"]
