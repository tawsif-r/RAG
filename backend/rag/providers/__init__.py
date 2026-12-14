from rag.config import Settings
from rag.providers.anthropic import AnthropicProvider
from rag.providers.base import Provider
from rag.providers.gemini import GeminiProvider
from rag.providers.ollama import OllamaProvider
from rag.providers.openai import OpenAIProvider


def default_providers(settings: Settings) -> dict[str, Provider]:
    providers = (
        GeminiProvider(),
        OpenAIProvider(),
        AnthropicProvider(),
        OllamaProvider(settings.ollama_host),
    )
    return {p.id: p for p in providers}
