from __future__ import annotations

from collections.abc import Iterator

import ollama

from rag.errors import ProviderError
from rag.providers.base import Messages, Provider


class OllamaProvider(Provider):
    id = "ollama"
    label = "Ollama"
    needs_key = False

    def __init__(self, host: str) -> None:
        self.host = host

    def _list_models(self, key: str | None) -> list[str]:
        response = ollama.Client(host=self.host, timeout=10).list()
        return [m.model for m in response.models if m.model and "embed" not in m.model]

    def _stream(self, model: str, system: str, messages: Messages, key: str | None) -> Iterator[str]:
        client = ollama.Client(host=self.host)
        for part in client.chat(
            model=model, messages=[{"role": "system", "content": system}, *messages], stream=True
        ):
            if part.message.content:
                yield part.message.content

    def _wrap(self, error: Exception, key: str | None) -> ProviderError:
        if isinstance(error, ConnectionError):
            return ProviderError(f"Ollama is not running at {self.host}.")
        return super()._wrap(error, key)
