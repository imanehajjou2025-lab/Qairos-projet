"""Interface `LLMProvider` : seule frontière entre les assistants et un moteur de langage.

Changer de modèle ou de moteur (Ollama, mock, prototype tiers…) = changer un réglage, jamais un
assistant ni le Core.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class Message:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass(frozen=True)
class GenRequest:
    messages: list[Message]
    json_schema: dict[str, Any] | None = None  # décodage contraint quand le moteur le permet
    max_tokens: int = 1024
    temperature: float = 0.1
    seed: int | None = 42
    num_ctx: int = 4096


@dataclass(frozen=True)
class Delta:
    text: str


@dataclass(frozen=True)
class Final:
    done_reason: str  # "stop" | "length" | autre
    prompt_tokens: int = 0
    output_tokens: int = 0
    timings_ms: dict[str, float] = field(default_factory=dict)  # load, prompt_eval, eval, total


@dataclass(frozen=True)
class ProviderHealth:
    reachable: bool
    model: str
    model_available: bool
    detail: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class LLMProvider(Protocol):
    name: str
    model: str

    def stream(self, request: GenRequest) -> AsyncIterator[Delta | Final]:
        """Flux de morceaux de texte puis un `Final`. Fermer le flux interrompt la génération."""
        ...

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Un vecteur normalisé par texte (même ordre). Dimension = `ai_embed_dim`."""
        ...

    async def health(self) -> ProviderHealth: ...

    async def aclose(self) -> None: ...
