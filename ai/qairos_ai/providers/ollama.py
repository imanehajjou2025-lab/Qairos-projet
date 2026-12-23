"""Fournisseur Ollama (LLM local, API /api/chat en flux NDJSON)."""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from qairos_ai.config import Settings
from qairos_ai.errors import AiError, model_unavailable
from qairos_ai.providers.base import Delta, Final, GenRequest, ProviderHealth

_NS = 1_000_000.0


class OllamaProvider:
    name = "ollama"

    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.model = settings.ai_model
        self._settings = settings
        # Pas de délai de lecture : le pipeline impose le délai global et le délai d'inactivité.
        self._client = httpx.AsyncClient(
            base_url=settings.ollama_url,
            transport=transport,
            timeout=httpx.Timeout(connect=5.0, read=None, write=10.0, pool=5.0),
        )

    def _payload(self, request: GenRequest) -> dict[str, Any]:
        s = self._settings
        payload: dict[str, Any] = {
            "model": self.model, "stream": True, "keep_alive": s.ai_keep_alive,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "options": {"num_predict": request.max_tokens, "temperature": request.temperature,
                        "num_ctx": request.num_ctx, **({"seed": request.seed} if request.seed is not None else {})},
        }  # fmt: skip
        if s.ai_num_thread:
            payload["options"]["num_thread"] = s.ai_num_thread
        if request.json_schema is not None:
            payload["format"] = request.json_schema
        if s.ai_think != "unset":
            payload["think"] = s.ai_think == "true"
        return payload

    async def stream(self, request: GenRequest) -> AsyncIterator[Delta | Final]:
        try:
            async with self._client.stream("POST", "/api/chat", json=self._payload(request)) as r:
                if r.status_code == 404:
                    raise model_unavailable(
                        f"Le modèle « {self.model} » n'est pas installé (ollama pull {self.model})."
                    )
                if r.status_code >= 400:
                    await r.aread()
                    raise model_unavailable(f"Ollama a répondu HTTP {r.status_code}.")
                async for line in r.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except ValueError as exc:
                        raise AiError(502, "internal_error", "Flux Ollama illisible.") from exc
                    if "error" in obj:
                        raise model_unavailable(f"Ollama : {str(obj['error'])[:200]}")
                    text = (obj.get("message") or {}).get("content", "")
                    if text:
                        yield Delta(text)
                    if obj.get("done"):
                        yield Final(
                            done_reason=str(obj.get("done_reason", "stop")),
                            prompt_tokens=int(obj.get("prompt_eval_count", 0)),
                            output_tokens=int(obj.get("eval_count", 0)),
                            timings_ms={
                                "load": obj.get("load_duration", 0) / _NS,
                                "prompt_eval": obj.get("prompt_eval_duration", 0) / _NS,
                                "eval": obj.get("eval_duration", 0) / _NS,
                                "total": obj.get("total_duration", 0) / _NS,
                            },
                        )
                        return
        except httpx.ConnectError as exc:
            raise model_unavailable() from exc
        except httpx.HTTPError as exc:
            raise model_unavailable(
                f"Liaison avec Ollama interrompue ({exc.__class__.__name__})."
            ) from exc

    async def embed(self, texts: list[str]) -> list[list[float]]:
        s = self._settings
        try:
            r = await self._client.post(
                "/api/embed",
                json={"model": s.ai_embed_model, "input": texts, "truncate": True,
                      "keep_alive": s.ai_embed_keep_alive},
                timeout=float(s.ai_embed_timeout_seconds),
            )  # fmt: skip
        except httpx.ConnectError as exc:
            raise model_unavailable() from exc
        except httpx.TimeoutException as exc:
            raise AiError(504, "timeout", "Le calcul des embeddings a dépassé le délai.") from exc
        except httpx.HTTPError as exc:
            raise model_unavailable(
                f"Liaison avec Ollama interrompue ({exc.__class__.__name__})."
            ) from exc
        if r.status_code == 404:
            raise model_unavailable(
                f"Le modèle d'embeddings « {s.ai_embed_model} » n'est pas installé "
                f"(ollama pull {s.ai_embed_model})."
            )
        if r.status_code >= 400:
            raise model_unavailable(f"Ollama a répondu HTTP {r.status_code}.")
        try:
            vectors = r.json()["embeddings"]
        except (ValueError, KeyError) as exc:
            raise AiError(502, "internal_error", "Réponse d'embeddings illisible.") from exc
        if len(vectors) != len(texts) or any(len(v) != s.ai_embed_dim for v in vectors):
            raise AiError(
                502, "internal_error",
                f"Embeddings inattendus (dimension attendue {s.ai_embed_dim}).",
            )  # fmt: skip
        return [[float(x) for x in v] for v in vectors]

    async def health(self) -> ProviderHealth:
        try:
            r = await self._client.get("/api/tags", timeout=3.0)
            names = {m.get("name") for m in r.json().get("models", [])}
            available = self.model in names or f"{self.model}:latest" in names
            extra: dict[str, Any] = {}
            try:
                ps = (await self._client.get("/api/ps", timeout=3.0)).json().get("models", [])
                extra["loaded"] = [
                    {
                        "name": m.get("name"),
                        "size_mb": round(m.get("size", 0) / 1e6),
                        "expires_at": m.get("expires_at"),
                    }
                    for m in ps
                ]
            except (httpx.HTTPError, ValueError):
                pass
            return ProviderHealth(
                True, self.model, available, "" if available else "modèle non installé", extra
            )
        except (httpx.HTTPError, ValueError):
            return ProviderHealth(False, self.model, False, "Ollama injoignable")

    async def aclose(self) -> None:
        await self._client.aclose()
