"""Phase 3F — tableaux de bord par rôle : sections, cloisonnement, valeurs réelles."""

import pytest

from app.models import Role

API = "/api/v1"


def _h(login, org, role):
    return login(org.users[role])


@pytest.fixture
def seeded(client, org_a, login):
    h = _h(login, org_a, Role.RSSI)
    client.post(
        f"{API}/assets",
        headers=h,
        json={"name": "web-1", "type": "it", "criticality": 4, "internet_exposed": True},
    )
    client.post(f"{API}/risks", headers=h, json={"title": "Fuite", "likelihood": 4, "impact": 5})
    client.post(f"{API}/remediations", headers=h, json={"title": "Corriger"})
    return h


def test_sections_by_role(client, org_a, login, seeded):
    expected = {
        Role.RSSI: "compliance",
        Role.AUDITOR: "audits",
        Role.EXECUTIVE: "risks",
        Role.ANALYST: "findings",
        Role.ADMIN: "ledger",
    }
    for role, section in expected.items():
        r = client.get(f"{API}/dashboard/{role.value}", headers=_h(login, org_a, role))
        assert r.status_code == 200, r.text
        assert section in r.json()["sections"]
    aud = client.get(f"{API}/dashboard/auditor", headers=_h(login, org_a, Role.AUDITOR)).json()
    assert "inventory" not in aud["sections"]


def test_values_are_computed(client, org_a, login, seeded):
    d = client.get(f"{API}/dashboard/rssi", headers=seeded).json()["sections"]
    assert d["inventory"]["assets"] == 1
    assert d["inventory"]["internet_exposed"] == 1
    assert d["inventory"]["critical_assets"] == 1
    assert d["risks"]["open"] == 1 and d["risks"]["max_level"] == 20
    assert d["remediations"]["total"] == 1
    assert d["ledger"]["blocks"] == 0


def test_role_restrictions(client, org_a, login):
    analyst = _h(login, org_a, Role.ANALYST)
    assert client.get(f"{API}/dashboard/rssi", headers=analyst).status_code == 403
    assert client.get(f"{API}/dashboard/inconnu", headers=analyst).status_code == 422
    assert client.get(f"{API}/dashboard/report", headers=analyst).status_code == 403
    admin = _h(login, org_a, Role.ADMIN)
    assert client.get(f"{API}/dashboard/auditor", headers=admin).status_code == 200
    assert client.get(f"{API}/dashboard/report", headers=admin).status_code == 200


def test_isolation(client, org_a, org_b, login, seeded):
    d = client.get(f"{API}/dashboard/rssi", headers=_h(login, org_b, Role.RSSI)).json()
    assert d["sections"]["inventory"]["assets"] == 0
    assert d["sections"]["risks"]["total"] == 0


def test_requires_auth(client):
    assert client.get(f"{API}/dashboard/rssi").status_code in (401, 403)
