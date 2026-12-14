from __future__ import annotations

from collections.abc import Iterator

from anthropic import Anthropic

from rag.providers.base import Messages, Provider


class AnthropicProvider(Provider):
    id = "anthropic"
    label = "Anthropic"
    MAX_TOKENS = 8192

    def _list_models(self, key: str | None) -> list[str]:
        return [model.id for model in Anthropic(api_key=key).models.list(limit=100)]

    def _stream(self, model: str, system: str, messages: Messages, key: str | None) -> Iterator[str]:
        client = Anthropic(api_key=key)
        with client.messages.stream(
            model=model, max_tokens=self.MAX_TOKENS, system=system, messages=messages
        ) as stream:
            yield from stream.text_stream
            stop_reason = stream.get_final_message().stop_reason
        if stop_reason == "max_tokens":
            yield "\n\n*(The answer was cut off at the length limit.)*"
        elif stop_reason == "refusal":
            yield "\n\n*(The model declined to answer this.)*"
