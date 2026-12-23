"""4B avec les VRAIS modèles (Ollama : bge-m3 pour les embeddings, Qwen2.5-7B pour la réponse).

Lent et non déterministe : `AI_REAL_TESTS=1 pytest tests/test_p4b_knowledge_real.py -s`.
Mesure la similarité réelle (calibrage du seuil d'abstention) et le comportement de bout en bout ;
les assertions portent sur la sécurité (citations vérifiées, abstention), pas sur le style.
"""

import os
import sys
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient as ServiceClient

from app.models import Framework, Requirement, Role
from app.services import ai_gateway
from app.services import knowledge as kb

pytestmark = pytest.mark.skipif(
    os.environ.get("AI_REAL_TESTS") != "1", reason="AI_REAL_TESTS=1 requis"
)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai"))
from qairos_ai.app import create_app as create_ai_app  # noqa: E402
from qairos_ai.config import Settings as AiSettings  # noqa: E402
from qairos_ai.providers.ollama import OllamaProvider  # noqa: E402
from qairos_ai.quota import MemoryQuotaStore  # noqa: E402

API = "/api/v1/knowledge"
POLICY = (
    "Politique de sécurité de l'information\n\n"
    "Les sauvegardes sont chiffrées avec AES-256 et conservées pendant 90 jours. "
    "Les clés de chiffrement sont renouvelées chaque année et stockées dans un coffre dédié.\n\n"
    "Gestion des accès\n\n"
    "Les comptes administrateurs utilisent une authentification multifacteur et sont revus tous les trimestres."
)
IN_TOPIC = (
    "Combien de temps les sauvegardes sont-elles conservées et comment sont-elles protégées ?"
)
OFF_TOPIC = "Quelle est la capitale du Pérou ?"


@pytest.fixture
def real_ai(monkeypatch):
    s = AiSettings(
        _env_file=None, environment="test", ai_provider="ollama", ai_model="qwen2.5:7b",
        ai_quota_backend="memory", ai_service_token="", ai_request_timeout_seconds=600,
        ai_stream_idle_timeout_seconds=300,
    )  # fmt: skip
    with ServiceClient(create_ai_app(s, OllamaProvider(s), MemoryQuotaStore())) as service:

        def handler(request: httpx.Request) -> httpx.Response:
            r = service.request(
                request.method, request.url.path, content=request.content,
                headers={"content-type": "application/json"}, timeout=900,
            )  # fmt: skip
            return httpx.Response(r.status_code, json=r.json())

        monkeypatch.setattr(ai_gateway, "enabled", lambda: True)
        ai_gateway.set_transport(httpx.MockTransport(handler))
        yield
        ai_gateway.set_transport(None)


def test_real_embeddings_and_answer(client, org_a, login, db, real_ai):
    fw = Framework(code="ISO27002", name="ISO/IEC 27002", version="2022", source="test")
    db.add(fw)
    db.flush()
    db.add_all([
        Requirement(framework_id=fw.id, ref="8.24", title="Utilisation de la cryptographie"),
        Requirement(framework_id=fw.id, ref="8.13", title="Sauvegarde des informations"),
        Requirement(framework_id=fw.id, ref="5.14", title="Transfert des informations"),
    ])  # fmt: skip
    db.commit()
    rssi = login(org_a.users[Role.RSSI])
    up = client.post(
        f"{API}/documents", headers=rssi, data={"rights_confirmed": "true", "title": "Politique SI"},
        files={"file": ("politique.txt", POLICY.encode(), "text/plain")},
    )  # fmt: skip
    assert up.status_code == 201 and up.json()["embed_error"] is None, up.text
    fws = client.post(f"{API}/ingest-frameworks", headers=rssi).json()
    assert fws["embed_error"] is None and fws["embedded"] == 3, fws

    for label, q in (("EN SUJET", IN_TOPIC), ("HORS SUJET", OFF_TOPIC),
                     ("RÉFÉRENTIEL", "Que dit la mesure sur l'utilisation de la cryptographie ?")):  # fmt: skip
        s = client.post(f"{API}/search", headers=rssi, json={"query": q}).json()
        top = s["hits"][0]["text"][:70] if s["hits"] else "-"
        print(f"\n[{label}] cosinus={s['best_cosine']} abstention={s['abstained']} | {top}")

    off = client.post(f"{API}/search", headers=rssi, json={"query": OFF_TOPIC}).json()
    assert off["abstained"] is True, "une question hors sujet doit provoquer une abstention"
    on = client.post(f"{API}/search", headers=rssi, json={"query": IN_TOPIC}).json()
    assert on["abstained"] is False and "sauvegardes" in on["hits"][0]["text"]

    answer = client.post(f"{API}/ask", headers=rssi, json={"question": IN_TOPIC})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    print(
        "\nRÉPONSE :",
        body["answer"],
        "\nCITATIONS :",
        body["citations"],
        "\nVÉRIF. :",
        body["verification"],
    )
    assert body["answer"] and body["model"]
    for cite in body[
        "citations"
    ]:  # toute citation conservée est une sous-chaîne d'un passage récupéré
        assert cite["chunk_id"] in body["verification"]["retrieval"]["chunks"]
    refused = client.post(f"{API}/ask", headers=rssi, json={"question": OFF_TOPIC}).json()
    assert refused["answer"] == kb.ABSTAIN_TEXT and refused["model"] is None
