from __future__ import annotations

from collections.abc import Iterator

from rag.errors import ProviderError, RagError, scrub

Messages = list[dict[str, str]]  # {"role": "user" | "assistant", "content": str}


class Provider:
    """A chat model vendor. Subclasses implement _list_models and _stream."""

    id: str
    label: str
    needs_key = True
    preferred_model: str | None = None

    def list_models(self, key: str | None) -> list[str]:
        self._require(key)
        try:
            return sorted(self._list_models(key))
        except RagError:
            raise
        except Exception as error:
            raise self._wrap(error, key) from None

    def stream(self, model: str, system: str, messages: Messages, key: str | None) -> Iterator[str]:
        self._require(key)
        try:
            yield from self._stream(model, system, messages, key)
        except RagError:
            raise
        except Exception as error:
            raise self._wrap(error, key) from None

    def _require(self, key: str | None) -> None:
        if self.needs_key and not key:
            raise RagError(f"Enter your {self.label} API key.")

    def _wrap(self, error: Exception, key: str | None) -> ProviderError:
        detail = getattr(error, "message", None) or str(error) or type(error).__name__
        return ProviderError(scrub(f"{self.label}: {detail}", key))

    def _list_models(self, key: str | None) -> list[str]:
        raise NotImplementedError

    def _stream(self, model: str, system: str, messages: Messages, key: str | None) -> Iterator[str]:
        raise NotImplementedError
