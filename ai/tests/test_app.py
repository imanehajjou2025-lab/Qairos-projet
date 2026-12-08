import asyncio
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from qairos_ai.app import create_app
from qairos_ai.providers.mock import MockProvider
from qairos_ai.quota import MemoryQuotaStore
from tests.conftest import make_bundle, make_settings

pytestmark = pytest.mark.anyio


def client(app, **kw):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", **kw)


def sse(text: str):
    out = []
    for block in text.strip().split("\n\n"):
        ev, data = block.split("\n", 1)
        out.append((ev.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


async def test_health_and_auth():
    app = create_app(make_settings(ai_service_token="s3cret"), MockProvider(), MemoryQuotaStore())
    async with client(app) as c:
        h = (await c.get("/health")).json()
        assert h["ok"] and h["provider"] == "mock" and h["prompts"]["analyst"] == "analyst.v1"
        r = await c.post("/v1/analyze", json=make_bundle())
        assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"
        r = await c.post(
            "/v1/analyze", json=make_bundle(), headers={"Authorization": "Bearer faux"}
        )
        assert r.status_code == 401
        r = await c.post(
            "/v1/analyze", json=make_bundle(), headers={"Authorization": "Bearer s3cret"}
        )
        assert r.status_code == 200 and r.json()["answer"]


async def test_error_contract_and_headers():
    app = create_app(
        make_settings(ai_quota_requests_per_hour_user=1), MockProvider(), MemoryQuotaStore()
    )
    async with client(app) as c:
        b = make_bundle()
        assert (await c.post("/v1/analyze", json=b)).status_code == 200
        r = await c.post("/v1/analyze", json=b)
        assert r.status_code == 429 and r.json() == {
            "error": {"code": "quota_exceeded", "message": r.json()["error"]["message"]}
        }
        assert int(r.headers["Retry-After"]) > 0
        assert (await c.post("/v1/inconnue", json=b)).json()["error"]["code"] == "unsupported_task"
        assert (await c.post("/v1/analyze", content=b"pas json")).json()["error"][
            "code"
        ] == "invalid_context"
        assert (await c.post("/v1/analyze", json={"x": 1})).status_code == 400
        s = (await c.get("/v1/stats")).json()
        assert s["completed"] == 1 and s["rejected_quota"] == 1


async def test_sse_stream_ends_with_validated_result():
    app = create_app(make_settings(), MockProvider(), MemoryQuotaStore())
    async with client(app) as c:
        r = await c.post("/v1/analyze/stream", json=make_bundle())
        assert r.headers["content-type"].startswith("text/event-stream")
        evs = sse(r.text)
        assert (
            evs[0][0] == "start"
            and evs[-1][0] == "result"
            and evs[-1][1]["meta"]["prompt"] == "analyst.v1"
        )


async def test_sse_error_event_on_truncation_has_no_result():
    app = create_app(make_settings(), MockProvider(mode="truncated"), MemoryQuotaStore())
    async with client(app) as c:
        evs = sse((await c.post("/v1/analyze/stream", json=make_bundle())).text)
    assert evs[-1][0] == "error" and evs[-1][1]["code"] == "output_truncated"
    assert all(e[0] != "result" for e in evs)


async def test_sse_quota_error_event():
    app = create_app(
        make_settings(ai_quota_requests_per_hour_user=1), MockProvider(), MemoryQuotaStore()
    )
    b = make_bundle()
    async with client(app) as c:
        await c.post("/v1/analyze/stream", json=b)
        evs = sse((await c.post("/v1/analyze/stream", json=b)).text)
    assert evs == [
        ("error", {"code": "quota_exceeded", "message": evs[0][1]["message"], "status": 429})
    ]


# ---- vraie déconnexion TCP (serveur uvicorn réel) ---------------------------------------------
class Server:
    def __init__(self, app):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        self.server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error")
        )
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        for _ in range(100):
            if self.server.started:
                return self
            time.sleep(0.05)
        raise RuntimeError("uvicorn n'a pas démarré")

    def __exit__(self, *a):
        self.server.should_exit = True
        self.thread.join(5)


@pytest.mark.parametrize("endpoint", ["/v1/analyze/stream", "/v1/analyze"])
async def test_real_tcp_disconnect_cancels_generation(endpoint):
    prov, store = MockProvider(delay=0.1, chunk_size=3), MemoryQuotaStore()
    app = create_app(make_settings(), prov, store)
    with Server(app) as srv:
        base = f"http://127.0.0.1:{srv.port}"
        async with httpx.AsyncClient(base_url=base, timeout=10) as c:
            if endpoint.endswith("stream"):
                async with c.stream("POST", endpoint, json=make_bundle()) as r:
                    async for line in r.aiter_lines():
                        if line.startswith("data:"):
                            break  # le client part après le premier jeton
            else:
                task = asyncio.create_task(c.post(endpoint, json=make_bundle()))
                await asyncio.sleep(0.6)
                task.cancel()  # ferme la connexion pendant la génération
                with pytest.raises(asyncio.CancelledError):
                    await task
        for _ in range(60):  # le service doit constater le départ et nettoyer
            async with httpx.AsyncClient(base_url=base) as c2:
                stats = (await c2.get("/v1/stats")).json()
            if stats["active"] == 0 and prov.active == 0 and (stats["cancelled"] >= 1):
                break
            await asyncio.sleep(0.1)
        assert stats["cancelled"] >= 1 and stats["active"] == 0 and stats["completed"] == 0
        assert prov.active == 0 and prov.closed_streams >= 1
        assert (await store.usage("x", "y")).active_slots == 0


async def test_sse_heartbeat_during_silence(monkeypatch):
    """Pendant un silence du modèle, le service émet des commentaires `: ping` (et le résultat suit)."""
    import qairos_ai.app as appmod

    monkeypatch.setattr(appmod, "HEARTBEAT_SECONDS", 0.05)
    prov = MockProvider(mode="slow", delay=0.2, chunk_size=400)
    app = create_app(make_settings(), prov, MemoryQuotaStore())
    async with client(app) as c:
        text = (await c.post("/v1/analyze/stream", json=make_bundle())).text
    assert text.count(": ping") >= 2
    evs = sse("\n\n".join(b for b in text.strip().split("\n\n") if not b.startswith(":")))
    assert evs[0][0] == "start" and evs[-1][0] == "result"
    assert prov.active == 0
