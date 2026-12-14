from __future__ import annotations

from collections.abc import Iterator

import httpx
from google import genai
from google.genai import types

from rag.errors import ProviderError
from rag.providers.base import Messages, Provider


class GeminiProvider(Provider):
    id = "gemini"
    label = "Gemini"
    preferred_model = "gemini-3.5-flash-lite"
    TIMEOUT_MS = 60_000  # longest silence allowed before giving up
    NOT_CHAT = ("image", "tts", "audio", "embedding", "live", "robotics", "computer-use")

    def _list_models(self, key: str | None) -> list[str]:
        client = genai.Client(api_key=key)
        names = []
        for model in client.models.list():
            name = (model.name or "").removeprefix("models/")
            if "generateContent" in (model.supported_actions or []) and name.startswith("gemini"):
                if not any(word in name for word in self.NOT_CHAT):
                    names.append(name)
        return names

    def _stream(self, model: str, system: str, messages: Messages, key: str | None) -> Iterator[str]:
        # Retries "high demand" and rate-limit replies. The client must stay referenced while streaming.
        retry = types.HttpRetryOptions(attempts=2)
        options = types.HttpOptions(timeout=self.TIMEOUT_MS, retry_options=retry)
        client = genai.Client(api_key=key, http_options=options)
        contents = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part(text=m["content"])],
            )
            for m in messages
        ]
        config = types.GenerateContentConfig(system_instruction=system)
        for part in client.models.generate_content_stream(
            model=model, contents=contents, config=config
        ):
            if part.text:
                yield part.text

    def _wrap(self, error: Exception, key: str | None) -> ProviderError:
        if isinstance(error, httpx.TimeoutException):
            return ProviderError("Gemini did not respond in time. Try again, or pick another model.")
        return super()._wrap(error, key)
