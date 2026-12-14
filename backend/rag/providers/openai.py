from __future__ import annotations

from collections.abc import Iterator

from openai import OpenAI

from rag.errors import ProviderError
from rag.providers.base import Messages, Provider


class OpenAIProvider(Provider):
    id = "openai"
    label = "OpenAI"
    CHAT_PREFIXES = ("gpt-", "o1", "o3", "o4", "chatgpt-")
    NOT_CHAT = ("audio", "image", "realtime", "transcribe", "tts", "search", "instruct", "embedding")

    def _list_models(self, key: str | None) -> list[str]:
        return [
            model.id
            for model in OpenAI(api_key=key).models.list()
            if model.id.startswith(self.CHAT_PREFIXES)
            and not any(word in model.id for word in self.NOT_CHAT)
        ]

    def _stream(self, model: str, system: str, messages: Messages, key: str | None) -> Iterator[str]:
        client = OpenAI(api_key=key)
        events = client.responses.create(
            model=model, instructions=system, input=messages, stream=True, store=False
        )
        for event in events:
            if event.type == "response.output_text.delta":
                yield event.delta
            elif event.type in ("response.failed", "error"):
                raise ProviderError("OpenAI could not complete the answer.")
