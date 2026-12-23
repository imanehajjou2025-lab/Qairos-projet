"""API HTTP du service IA (contrat contracts/ai-service.md v1.1)."""

import asyncio
import hmac
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse

from qairos_ai import __version__, guardrails
from qairos_ai.config import Settings, get_settings
from qairos_ai.errors import AiError
from qairos_ai.pipeline import TASKS, Pipeline
from qairos_ai.providers import build_provider
from qairos_ai.providers.base import LLMProvider
from qairos_ai.quota import QuotaStore, build_store

HEARTBEAT_SECONDS = 10.0


def create_app(
    settings: Settings | None = None,
    provider: LLMProvider | None = None,
    quota: QuotaStore | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    provider = provider or build_provider(settings)
    quota = quota or build_store(settings)
    pipeline = Pipeline(settings, provider, quota)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await provider.aclose()
        await quota.aclose()

    app = FastAPI(title="QAIROS AI", version=__version__, lifespan=lifespan)
    app.state.pipeline = pipeline

    @app.exception_handler(AiError)
    async def _ai_error(_: Request, exc: AiError) -> JSONResponse:
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        return JSONResponse(exc.body(), status_code=exc.status, headers=headers)

    def auth(authorization: str | None = Header(default=None)) -> None:
        token = settings.ai_service_token
        if not token:
            return  # développement / tests uniquement : la production exige un jeton (config)
        expected = f"Bearer {token}"
        if authorization is None or not hmac.compare_digest(
            authorization.encode(), expected.encode()
        ):
            raise AiError(401, "unauthorized", "Jeton de service invalide.")

    @app.get("/health")
    async def health() -> dict[str, Any]:
        h = await provider.health()
        q = await quota.ping()
        return {
            "ok": h.reachable and h.model_available and q,
            "provider": provider.name,
            "model": h.model,
            "ollama_reachable": h.reachable if provider.name == "ollama" else False,
            "model_available": h.model_available,
            "quota_backend": settings.ai_quota_backend,
            "quota_reachable": q,
            "prompts": pipeline.prompt_versions,
            "version": __version__,
            "detail": h.detail,
            **h.extra,
        }

    @app.get("/v1/stats", dependencies=[Depends(auth)])
    async def stats() -> dict[str, Any]:
        return pipeline.stats.as_dict()

    @app.get("/v1/quota/{org}/{user}", dependencies=[Depends(auth)])
    async def quota_usage(org: str, user: str) -> dict[str, int]:
        u = await quota.usage(org, user)
        return u.__dict__

    embed_slots = asyncio.Semaphore(2)  # calcul CPU : on borne les embeddings simultanés

    @app.post("/v1/embed", dependencies=[Depends(auth)])
    async def embed(request: Request) -> JSONResponse:
        """Vecteurs des textes fournis (base de connaissances). Le service ne stocke rien."""
        body = await _json(request)
        texts = body.get("texts") if isinstance(body, dict) else None
        s = settings
        if (
            not isinstance(texts, list) or not texts
            or not all(isinstance(t, str) and t.strip() for t in texts)
        ):
            raise AiError(400, "invalid_context", "`texts` doit être une liste de textes non vides.")
        if len(texts) > s.ai_embed_max_texts:
            raise AiError(413, "context_too_large",
                          f"Au plus {s.ai_embed_max_texts} textes par appel.")  # fmt: skip
        if any(len(t) > s.ai_embed_max_chars for t in texts):
            raise AiError(413, "context_too_large",
                          f"Texte trop long (maximum {s.ai_embed_max_chars} caractères).")  # fmt: skip
        async with embed_slots:
            vectors = await provider.embed([guardrails.sanitize_text(t, s.ai_embed_max_chars) for t in texts])
        model = s.ai_embed_model if provider.name == "ollama" else f"{provider.name}-hash"
        return JSONResponse({"model": model, "dim": s.ai_embed_dim, "embeddings": vectors})

    @app.post("/v1/{task}", dependencies=[Depends(auth)])
    async def run(task: str, request: Request) -> JSONResponse:
        body = await _json(request)
        return JSONResponse(await pipeline.run_to_result(task, body, request.is_disconnected))

    @app.post("/v1/{task}/stream", dependencies=[Depends(auth)])
    async def run_stream(task: str, request: Request) -> StreamingResponse:
        if task not in TASKS:
            raise AiError(404, "unsupported_task", f"Tâche non prise en charge : {task}")
        body = await _json(request)

        async def pump(queue: asyncio.Queue[Any]) -> None:
            try:
                async for ev in pipeline.run(task, body, request.is_disconnected):
                    await queue.put(("ev", ev))
            except AiError as exc:
                await queue.put(("err", exc))
            finally:
                await queue.put(("end", None))

        async def events() -> AsyncIterator[bytes]:
            # Battement `: ping` toutes les HEARTBEAT_SECONDS : permet au relais de constater le
            # départ du client même pendant un long préremplissage (aucun jeton émis).
            queue: asyncio.Queue[Any] = asyncio.Queue()
            task_ = asyncio.create_task(pump(queue))
            try:
                while True:
                    try:
                        kind, item = await asyncio.wait_for(queue.get(), HEARTBEAT_SECONDS)
                    except TimeoutError:
                        yield b": ping\n\n"
                        continue
                    if kind == "ev":
                        yield _sse(item["event"], item["data"])
                    elif kind == "err":
                        yield _sse("error", {"code": item.code, "message": item.message,
                                             "status": item.status})  # fmt: skip
                    else:
                        return
            finally:  # client parti : on arrête la génération (le pipeline libère slot et flux)
                task_.cancel()
                await asyncio.gather(task_, return_exceptions=True)

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    return app


def _sse(event: str, data: dict[str, Any]) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


async def _json(request: Request) -> Any:
    try:
        return await request.json()
    except ValueError as exc:
        raise AiError(400, "invalid_context", "Corps de requête non JSON.") from exc


def app_factory() -> FastAPI:  # `uvicorn qairos_ai.app:app_factory --factory`
    return create_app()
