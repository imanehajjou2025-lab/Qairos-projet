"""Fabrique de fournisseurs : le réglage `AI_PROVIDER` choisit le moteur, `AI_MODEL` le modèle."""

from qairos_ai.config import Settings
from qairos_ai.providers.base import LLMProvider
from qairos_ai.providers.mock import MockProvider
from qairos_ai.providers.ollama import OllamaProvider


def build_provider(settings: Settings) -> LLMProvider:
    if settings.ai_provider == "mock":
        return MockProvider(
            model=settings.ai_model if settings.ai_model != "qwen2.5:7b" else "mock-1",
            mode=settings.ai_mock_mode,
        )
    return OllamaProvider(settings)
