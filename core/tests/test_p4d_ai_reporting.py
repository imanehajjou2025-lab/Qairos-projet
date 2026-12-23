"""4D — GRC et reporting : rapports adaptés au rôle, sans donnée hors des droits, brouillons de remédiation.

Le service IA réel (fournisseur simulé) tourne en processus ; on vérifie ce que le Core lui transmet.
"""

import json
import re
import sys
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient as ServiceClient

from app.models import Framework, Remediation, Requirement, Role
from app.services import ai_gateway

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai"))
from qairos_ai.app import create_app as create_ai_app  # noqa: E402
from qairos_ai.config import Settings as AiSettings  # noqa: E402
from qairos_ai.providers.mock import MockProvider  # noqa: E402
from qairos_ai.quota import MemoryQuotaStore  # noqa: E402

API = "/api/v1"


def _start_ai(monkeypatch, script=None):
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
    yield _start_ai(monkeypatch)
    ai_gateway.set_transport(None)


def _sent(provider) -> dict:
    text = "\n".join(m.content for m in provider.calls[-1].messages)
    block = re.search(r"<<<DATA-(\w+)\n(.*?)\nDATA-\1>>>", text, re.DOTALL)
    assert block, "bloc de données introuvable"
    return json.loads(block.group(2))


def _h(login, org, role):
    return login(org.users[role])


def _risk(client, h, title="Fuite de données patient"):
    r = client.post(f"{API}/risks", headers=h, json={"title": title, "likelihood": 4, "impact": 5})
    assert r.status_code == 201, r.text
    return r.json()


def _framework(db):
    fw = Framework(code="ISO27002", name="ISO/IEC 27002", version="2022", source="test")
    db.add(fw)
    db.flush()
    db.add_all([
        Requirement(framework_id=fw.id, ref="8.24", title="Utilisation de la cryptographie"),
        Requirement(framework_id=fw.id, ref="8.13", title="Sauvegarde des informations"),
    ])  # fmt: skip
    db.commit()
    return fw


# --- Synthèses : jamais plus que ce que le rôle voit -------------------------------------------


def test_summary_defaults_to_the_callers_own_profile(client, org_a, login, ai):
    r = client.post(f"{API}/ai/summary", headers=_h(login, org_a, Role.ANALYST), json={})
    assert r.status_code == 201, r.text
    names = {e["name"] for e in _sent(ai)["context"]["engine_results"]}
    assert names == {
        "dashboard.inventory",
        "dashboard.findings",
        "dashboard.quantum",
        "dashboard.remediations",
    }


@pytest.mark.parametrize(
    ("role", "profile"),
    [
        (Role.ANALYST, "rssi"),
        (Role.ANALYST, "executive"),
        (Role.EXECUTIVE, "auditor"),
        (Role.AUDITOR, "rssi"),
    ],
)
def test_summary_of_a_richer_profile_is_refused(client, org_a, login, ai, role, profile):
    r = client.post(f"{API}/ai/summary", headers=_h(login, org_a, role), json={"profile": profile})
    assert r.status_code == 403
    assert not ai.calls  # rien n'est parti vers le modèle


def test_a_role_may_request_a_narrower_profile(client, org_a, login, ai):
    r = client.post(
        f"{API}/ai/summary", headers=_h(login, org_a, Role.RSSI), json={"profile": "executive"}
    )
    assert r.status_code == 201


# --- Rapports GRC par rôle ----------------------------------------------------------------------


def test_compliance_gaps_report_uses_engine_figures(client, org_a, login, db, ai):
    _framework(db)
    r = client.post(
        f"{API}/ai/report", headers=_h(login, org_a, Role.RSSI), json={"kind": "compliance_gaps"}
    )
    assert r.status_code == 201, r.text
    assert r.json()["kind"] == "compliance-gaps" and r.json()["status"] == "draft"
    ctx = _sent(ai)["context"]
    summary = next(e for e in ctx["engine_results"] if e["name"] == "compliance_summary")
    assert (
        summary["factors"]["code"] == "ISO27002"
        and summary["factors"]["counts"]["not_covered"] == 2
    )
    refs = {
        e["data"]["ref"]: e["data"]["state"] for e in ctx["entities"] if e["type"] == "requirement"
    }
    assert refs == {"8.24": "not_covered", "8.13": "not_covered"}


def test_compliance_report_needs_a_framework_and_the_right_role(client, org_a, login, db, ai):
    rssi = _h(login, org_a, Role.RSSI)
    assert (
        client.post(f"{API}/ai/report", headers=rssi, json={"kind": "compliance_gaps"}).status_code
        == 422
    )
    _framework(db)
    analyst = _h(login, org_a, Role.ANALYST)  # l'analyste n'a pas la section conformité
    assert (
        client.post(
            f"{API}/ai/report", headers=analyst, json={"kind": "compliance_gaps"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{API}/ai/report",
            headers=_h(login, org_a, Role.AUDITOR),
            json={"kind": "compliance_gaps"},
        ).status_code
        == 201
    )


def test_each_report_is_limited_to_the_roles_sections(client, org_a, login, db, ai):
    _risk(client, _h(login, org_a, Role.RSSI))
    cases = {
        "risk_impact": {
            Role.RSSI: 201,
            Role.EXECUTIVE: 201,
            Role.ADMIN: 201,
            Role.ANALYST: 403,
            Role.AUDITOR: 403,
        },
        "audit_prep": {Role.AUDITOR: 201, Role.RSSI: 403, Role.ANALYST: 403, Role.EXECUTIVE: 403},
    }
    for kind, expected in cases.items():
        for role, code in expected.items():
            r = client.post(f"{API}/ai/report", headers=_h(login, org_a, role), json={"kind": kind})
            assert r.status_code == code, (kind, role, r.text)


def test_risk_report_sends_the_highest_risks_of_the_organisation_only(
    client, org_a, org_b, login, ai
):
    _risk(client, _h(login, org_a, Role.RSSI), "Risque de l'organisation A")
    _risk(client, _h(login, org_b, Role.RSSI), "Risque de l'organisation B")
    r = client.post(
        f"{API}/ai/report", headers=_h(login, org_a, Role.EXECUTIVE), json={"kind": "risk_impact"}
    )
    assert r.status_code == 201
    sent = json.dumps(_sent(ai), ensure_ascii=False)
    assert "organisation A" in sent and "organisation B" not in sent


# --- Un rapport de rôle n'est lisible que par son auteur ---------------------------------------


def test_role_reports_are_private_to_their_author(client, org_a, login, ai):
    rssi, analyst = _h(login, org_a, Role.RSSI), _h(login, org_a, Role.ANALYST)
    created = client.post(f"{API}/ai/summary", headers=rssi, json={}).json()
    assert client.get(f"{API}/ai/analyses/{created['id']}", headers=rssi).status_code == 200
    assert client.get(f"{API}/ai/analyses/{created['id']}", headers=analyst).status_code == 404
    assert created["id"] not in [
        a["id"] for a in client.get(f"{API}/ai/analyses", headers=analyst).json()
    ]
    assert (
        client.post(
            f"{API}/ai/analyses/{created['id']}/review",
            headers=analyst,
            json={"status": "dismissed"},
        ).status_code
        == 404
    )


# --- Recommandation → remédiation (action humaine) ---------------------------------------------


def _scripted_recommendation(asset_id):
    return json.dumps({
        "answer": "Le certificat doit être renouvelé.", "citations": [], "missing_info": [],
        "confidence": "medium",
        "recommendations": [
            {"title": "Renouveler le certificat TLS", "rationale": "Algorithme faible.", "priority": "high",
             "refs": [{"type": "asset", "id": asset_id}], "assumptions": ["Fenêtre de maintenance disponible"]},
            {"title": "Mesure fantôme", "rationale": "x", "priority": "low",
             "refs": [{"type": "asset", "id": "00000000-0000-0000-0000-000000000001"}], "assumptions": []},
        ],
    })  # fmt: skip


def _asset(client, h):
    r = client.post(
        f"{API}/assets",
        headers=h,
        json={"name": "WEB01", "type": "network", "ip": "10.0.0.5", "criticality": 3},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_recommendation_becomes_an_ai_remediation_once(client, org_a, login, db, monkeypatch):
    analyst = _h(login, org_a, Role.ANALYST)
    asset = _asset(client, analyst)
    _start_ai(monkeypatch, script=lambda req, n: _scripted_recommendation(asset))
    analysis = client.post(
        f"{API}/ai/analyze", headers=analyst, json={"type": "asset", "id": asset}
    ).json()
    url = f"{API}/ai/analyses/{analysis['id']}/recommendations"
    r = client.post(f"{url}/0/remediation", headers=analyst)
    assert r.status_code == 201, r.text
    assert r.json()["source"] == "ai" and r.json()["title"] == "Renouveler le certificat TLS"
    assert (
        r.json()["owner_id"] is None and r.json()["status"] == "applicable"
    )  # rien n'est attribué ni validé
    assert "Hypothèse" in r.json()["description"]
    assert client.post(f"{url}/0/remediation", headers=analyst).status_code == 409  # une seule fois
    assert (
        client.post(f"{url}/1/remediation", headers=analyst).status_code == 422
    )  # références inventées
    assert client.post(f"{url}/9/remediation", headers=analyst).status_code == 404
    stored = client.get(f"{API}/ai/analyses/{analysis['id']}", headers=analyst).json()
    assert stored["recommendations"][0]["remediation_id"] == r.json()["id"]
    assert db.query(Remediation).filter_by(source="ai").count() == 1
    ai_gateway.set_transport(None)


def test_remediation_from_a_recommendation_respects_permissions_and_organisations(
    client, org_a, org_b, login, db, monkeypatch
):
    analyst = _h(login, org_a, Role.ANALYST)
    asset = _asset(client, analyst)
    _start_ai(monkeypatch, script=lambda req, n: _scripted_recommendation(asset))
    analysis = client.post(
        f"{API}/ai/analyze", headers=analyst, json={"type": "asset", "id": asset}
    ).json()
    url = f"{API}/ai/analyses/{analysis['id']}/recommendations/0/remediation"
    assert (
        client.post(url, headers=_h(login, org_a, Role.AUDITOR)).status_code == 403
    )  # pas de droit risk.write
    assert client.post(url, headers=_h(login, org_a, Role.EXECUTIVE)).status_code == 403
    assert client.post(url, headers=_h(login, org_b, Role.RSSI)).status_code == 404
    assert client.post(url).status_code == 401
    assert db.query(Remediation).count() == 0
    ai_gateway.set_transport(None)
