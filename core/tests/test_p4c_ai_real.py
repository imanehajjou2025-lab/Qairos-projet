"""4C avec le VRAI modèle (Qwen2.5-7B) : explication d'un « et si » Q-CLOCK à partir des faits du moteur.

Lent et non déterministe : `AI_REAL_TESTS=1 pytest tests/test_p4c_ai_real.py -s`. On vérifie la sécurité
(brouillon, références existantes, nombres contrôlés) ; la qualité rédactionnelle est jugée à la main (-s).
"""

import os
import sys
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient as ServiceClient

from app.services import ai_gateway
from tests.test_p3c_qclock import _env

pytestmark = pytest.mark.skipif(
    os.environ.get("AI_REAL_TESTS") != "1", reason="AI_REAL_TESTS=1 requis"
)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai"))
from qairos_ai.app import create_app as create_ai_app  # noqa: E402
from qairos_ai.config import Settings as AiSettings  # noqa: E402
from qairos_ai.providers.ollama import OllamaProvider  # noqa: E402
from qairos_ai.quota import MemoryQuotaStore  # noqa: E402

API = "/api/v1"


@pytest.fixture
def real_ai(monkeypatch):
    s = AiSettings(
        _env_file=None, environment="test", ai_provider="ollama", ai_model="qwen2.5:7b",
        ai_quota_backend="memory", ai_service_token="", ai_request_timeout_seconds=900,
        ai_stream_idle_timeout_seconds=600,
    )  # fmt: skip
    with ServiceClient(create_ai_app(s, OllamaProvider(s), MemoryQuotaStore())) as service:

        def handler(request: httpx.Request) -> httpx.Response:
            r = service.request(
                request.method, request.url.path, content=request.content,
                headers={"content-type": "application/json"},
            )  # fmt: skip
            return httpx.Response(r.status_code, json=r.json())

        monkeypatch.setattr(ai_gateway, "enabled", lambda: True)
        ai_gateway.set_transport(httpx.MockTransport(handler))
        yield
        ai_gateway.set_transport(None)


def test_real_scenario_explanation(client, org_a, login, db, real_ai):
    rssi, analyst, asset = _env(client, org_a, login, db, years=10)
    scenarios = [
        {"name": "hybride d'abord", "y_factor": 0.5},
        {"name": "début différé", "start_delay_years": 3},
    ]
    r = client.post(f"{API}/ai/explain-scenarios", headers=analyst, json={"scenarios": scenarios,
        "question": "Quel scénario réduit le plus l'exposition du VPN et pourquoi ?"})  # fmt: skip
    assert r.status_code == 201, r.text
    body = r.json()
    print("\nRÉPONSE :", body["answer"])
    print("RECOMMANDATIONS :", [x["title"] for x in body["recommendations"]])
    print(
        "CONFIANCE :",
        body["confidence"],
        "| VÉRIFICATION :",
        body["verification"],
        "| LIMITES :",
        body["limits"],
    )
    assert body["status"] == "draft" and body["source"] == "ai" and body["answer"]
    assert (
        body["verification"]["rejected_refs"] == [] or "rejected_refs" not in body["verification"]
    )
