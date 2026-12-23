"""4C — analyste cybersécurité et quantique : l'IA explique des résultats que le Core a calculés.

Le service IA réel (`ai/qairos_ai`, fournisseur simulé) est appelé en processus : on vérifie ce que le
Core lui envoie (faits des moteurs), ce qu'il accepte en retour (contrôle des nombres) et le cloisonnement.
"""

import json
import re
import sys
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient as ServiceClient

from app.models import AiAnalysis, Role
from app.services import ai_gateway
from app.services import ai_numbers as numbers
from tests.test_p3a_exposure import _env as graph_env
from tests.test_p3c_qclock import _env as quantum_env

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai"))
from qairos_ai.app import create_app as create_ai_app  # noqa: E402
from qairos_ai.config import Settings as AiSettings  # noqa: E402
from qairos_ai.providers.mock import MockProvider  # noqa: E402
from qairos_ai.quota import MemoryQuotaStore  # noqa: E402

API = "/api/v1"


def _ai(monkeypatch, script=None):
    provider = MockProvider(script=script)
    service = ServiceClient(
        create_ai_app(
            AiSettings(
                _env_file=None,
                environment="test",
                ai_provider="mock",
                ai_quota_backend="memory",
                ai_service_token="",
            ),
            provider,
            MemoryQuotaStore(),
        )  # fmt: skip
    )

    def handler(request: httpx.Request) -> httpx.Response:
        r = service.request(
            request.method, request.url.path, content=request.content,
            headers={"content-type": "application/json"},
        )  # fmt: skip
        return httpx.Response(r.status_code, json=r.json())

    monkeypatch.setattr(ai_gateway, "enabled", lambda: True)
    ai_gateway.set_transport(httpx.MockTransport(handler))
    return provider


@pytest.fixture
def ai(monkeypatch):
    yield _ai(monkeypatch)
    ai_gateway.set_transport(None)


def _answer(text: str) -> str:
    return json.dumps({"answer": text, "recommendations": [], "citations": [], "missing_info": [],
                       "confidence": "high"})  # fmt: skip


def _sent_data(provider) -> str:
    """Les données (JSON) que le Core a transmises au modèle, en clair (sans échappement Unicode)."""
    text = "\n".join(m.content for m in provider.calls[-1].messages)
    block = re.search(r"<<<DATA-(\w+)\n(.*?)\nDATA-\1>>>", text, re.DOTALL)
    assert block, "bloc de données introuvable"
    return json.dumps(json.loads(block.group(2)), ensure_ascii=False)


SCENARIOS = {"scenarios": [{"name": "hybride d'abord", "y_factor": 0.5},
                           {"name": "début différé", "start_delay_years": 3}]}  # fmt: skip


def _what_if(client, headers):
    r = client.post(f"{API}/quantum/what-if", headers=headers, json={"scenarios": [
        {"name": "Référence"}, *SCENARIOS["scenarios"]]})  # fmt: skip
    assert r.status_code == 200, r.text
    return {s["name"]: s["assets"][0] for s in r.json()["scenarios"]}


# --- Contrôle des nombres (sans base) ----------------------------------------------------------


def test_numbers_tolerate_conversions_and_flag_inventions():
    data = {"p_exposure": 0.82, "deadline_date": "2029-06-01", "y_years": 2.5, "score": 91}
    assert (
        numbers.unsupported(
            ["Probabilité de 82 % (0,82), échéance en 2029, 2,5 ans, score 91."], data
        )
        == []
    )
    assert (
        numbers.unsupported(["Il reste 3 actifs et 2 options."], data) == []
    )  # nombres d'un seul chiffre
    assert numbers.unsupported(["Probabilité de 97 % et 14 mois."], data) == ["97", "14"]
    assert numbers.unsupported(["Environ 0.8 de probabilité."], data) == []  # arrondi au dixième


# --- Scénarios « et si » -----------------------------------------------------------------------


def test_explain_scenarios_sends_engine_facts_and_stores_a_draft(client, org_a, login, db, ai):
    rssi, analyst, asset = quantum_env(client, org_a, login, db, years=10)
    expected = _what_if(client, analyst)
    r = client.post(f"{API}/ai/explain-scenarios", headers=analyst, json=SCENARIOS)
    assert r.status_code == 201, r.text
    body = r.json()
    assert (
        body["status"] == "draft" and body["source"] == "ai" and body["kind"] == "explain-scenarios"
    )
    sent = _sent_data(ai)
    for name in ("Référence", "hybride d'abord", "début différé", "quantum_what_if"):
        assert name in sent
    for sc in expected.values():  # les probabilités envoyées sont celles du moteur
        assert str(sc["p_exposure"]) in sent
    assert db.query(AiAnalysis).filter_by(kind="explain-scenarios").count() == 1


def test_invented_numbers_in_an_answer_are_flagged(client, org_a, login, db, monkeypatch):
    rssi, analyst, asset = quantum_env(client, org_a, login, db, years=10)
    ai_gateway.set_transport(None)
    _ai(
        monkeypatch,
        script=lambda req, n: _answer(
            "Avec ce scénario, la probabilité d'exposition passe à 97 % en 14 mois."
        ),
    )
    r = client.post(f"{API}/ai/explain-scenarios", headers=analyst, json=SCENARIOS)
    assert r.status_code == 201
    v = r.json()["verification"]
    assert v["unsupported_numbers"] == ["97", "14"]
    assert r.json()["confidence"] == "low" and any("97" in m for m in r.json()["missing_info"])
    ai_gateway.set_transport(None)


def test_numbers_taken_from_the_engine_pass_the_check(client, org_a, login, db, monkeypatch):
    rssi, analyst, asset = quantum_env(client, org_a, login, db, years=10)
    p = _what_if(client, analyst)["Référence"]["p_exposure"]
    _ai(
        monkeypatch,
        script=lambda req, n: _answer(
            f"Dans la situation de référence, la probabilité d'exposition est de {round(p * 100)} %."
        ),
    )
    r = client.post(f"{API}/ai/explain-scenarios", headers=analyst, json=SCENARIOS)
    assert r.status_code == 201 and r.json()["verification"]["unsupported_numbers"] == []
    assert r.json()["confidence"] == "high"
    ai_gateway.set_transport(None)


def test_explain_scenarios_needs_a_vulnerable_asset_and_valid_input(client, org_a, login, ai):
    analyst = login(org_a.users[Role.ANALYST])
    assert (
        client.post(f"{API}/ai/explain-scenarios", headers=analyst, json=SCENARIOS).status_code
        == 422
    )
    assert (
        client.post(
            f"{API}/ai/explain-scenarios", headers=analyst, json={"scenarios": []}
        ).status_code
        == 422
    )
    assert client.post(f"{API}/ai/explain-scenarios", json=SCENARIOS).status_code == 401


def test_explain_scenarios_does_not_leak_across_organisations(client, org_a, org_b, login, db, ai):
    quantum_env(client, org_a, login, db, years=10)
    other = login(org_b.users[Role.RSSI])
    assert (
        client.post(f"{API}/ai/explain-scenarios", headers=other, json=SCENARIOS).status_code == 422
    )
    assert not ai.calls  # rien n'est envoyé au modèle : l'organisation B n'a aucun actif à simuler


# --- Chemins d'attaque -------------------------------------------------------------------------


def _graph(client, org):
    h, _, mk = graph_env(client, org, lambda u: None)  # noqa: ARG005
    return h, mk


def test_explain_paths_sends_paths_and_isolation_impact(client, org_a, login, ai):
    h, _, mk = graph_env(client, org_a, login)
    web, app, db_, dc = (mk(name=n, type="it") for n in ("WEB", "APP", "DB", "DC"))
    for s, t in ((web, app), (app, db_), (web, db_), (db_, dc)):
        client.post(
            f"{API}/dependencies",
            headers=h,
            json={"source_asset_id": s["id"], "target_asset_id": t["id"]},
        )
    svc = client.post(
        f"{API}/services",
        headers=h,
        json={"name": "Vente", "dgssi_level": 3, "confidentiality_years": 5},
    ).json()
    client.post(f"{API}/services/{svc['id']}/assets", headers=h, json={"asset_id": db_["id"]})
    r = client.post(
        f"{API}/ai/explain-paths",
        headers=h,
        json={"source_id": web["id"], "target_id": dc["id"], "isolate_asset_ids": [db_["id"]]},
    )
    assert r.status_code == 201, r.text
    sent = _sent_data(ai)
    assert "graph_paths" in sent and "graph_isolate" in sent
    assert '["WEB", "DB", "DC"]' in sent and "Vente" in sent
    assert r.json()["kind"] == "explain-paths" and r.json()["status"] == "draft"


def test_explain_paths_rejects_other_organisation_and_same_asset(client, org_a, org_b, login, ai):
    h, _, mk = graph_env(client, org_a, login)
    a, b = mk(name="A", type="it"), mk(name="B", type="it")
    other = login(org_b.users[Role.RSSI])
    r = client.post(
        f"{API}/ai/explain-paths", headers=other, json={"source_id": a["id"], "target_id": b["id"]}
    )
    assert r.status_code == 404
    same = client.post(
        f"{API}/ai/explain-paths", headers=h, json={"source_id": a["id"], "target_id": a["id"]}
    )
    assert same.status_code == 422
    assert not ai.calls


def test_explanations_report_a_clear_error_when_the_ai_is_off(client, org_a, login, db):
    rssi, analyst, asset = quantum_env(client, org_a, login, db, years=10)
    r = client.post(f"{API}/ai/explain-scenarios", headers=analyst, json=SCENARIOS)
    assert r.status_code == 503 and "IA" in r.json()["detail"]
