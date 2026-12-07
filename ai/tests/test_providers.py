import json

import httpx
import pytest

from qairos_ai.errors import AiError
from qairos_ai.providers import build_provider
from qairos_ai.providers.base import Delta, Final, GenRequest, Message
from qairos_ai.providers.mock import MockProvider
from qairos_ai.providers.ollama import OllamaProvider
from tests.conftest import make_settings

pytestmark = pytest.mark.anyio
REQ = GenRequest(messages=[Message("system", "s"), Message("user", "u")], json_schema={"type": "object"},
                 max_tokens=50, num_ctx=2048)  # fmt: skip


def ndjson(*objs):
    return "\n".join(json.dumps(o) for o in objs).encode() + b"\n"


def provider(handler, **kw):
    return OllamaProvider(
        make_settings(ai_provider="ollama", **kw), transport=httpx.MockTransport(handler)
    )


async def collect(p, req=REQ):
    return [x async for x in p.stream(req)]


async def test_ollama_stream_and_payload():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, content=ndjson(
            {"message": {"content": "{\"a\":"}, "done": False},
            {"message": {"content": " 1}"}, "done": False},
            {"message": {"content": ""}, "done": True, "done_reason": "stop", "prompt_eval_count": 12,
             "eval_count": 5, "load_duration": 2_000_000, "prompt_eval_duration": 3_000_000,
             "eval_duration": 4_000_000, "total_duration": 9_000_000}))  # fmt: skip

    out = await collect(provider(handler, ai_think="false"))
    assert "".join(x.text for x in out if isinstance(x, Delta)) == '{"a": 1}'
    fin = out[-1]
    assert isinstance(fin, Final) and (fin.done_reason, fin.prompt_tokens, fin.output_tokens) == (
        "stop",
        12,
        5,
    )
    assert fin.timings_ms["eval"] == 4.0
    assert (
        seen["format"] == {"type": "object"} and seen["stream"] is True and seen["think"] is False
    )
    assert seen["options"]["num_predict"] == 50 and seen["options"]["num_ctx"] == 2048
    assert seen["model"] == "qwen2.5:7b"


async def test_ollama_model_missing_is_model_unavailable():
    with pytest.raises(AiError) as e:
        await collect(provider(lambda r: httpx.Response(404, json={"error": "model not found"})))
    assert e.value.code == "model_unavailable" and "ollama pull" in e.value.message


async def test_ollama_error_line_and_connection_failure():
    with pytest.raises(AiError) as e:
        await collect(provider(lambda r: httpx.Response(200, content=ndjson({"error": "boom"}))))
    assert e.value.code == "model_unavailable"

    def down(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(AiError) as e:
        await collect(provider(down))
    assert e.value.code == "model_unavailable"


async def test_ollama_health():
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b"}]})
        return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b", "size": 6_000_000_000}]})

    h = await provider(handler).health()
    assert h.reachable and h.model_available and h.extra["loaded"][0]["size_mb"] == 6000
    h = await provider(lambda r: httpx.Response(200, json={"models": []})).health()
    assert h.reachable and not h.model_available


async def test_model_is_a_setting_not_code():
    p = provider(
        lambda r: httpx.Response(200, content=ndjson({"done": True})),
        ai_model="qwen3:4b",
        ai_think="false",
    )
    assert p.model == "qwen3:4b"
    assert isinstance(build_provider(make_settings(ai_provider="mock")), MockProvider)
    assert isinstance(build_provider(make_settings(ai_provider="ollama")), OllamaProvider)
