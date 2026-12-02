"""P2 — services métier, liens service ↔ actif, zones."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from app.models import Role, User
from tests.conftest import OrgFixture

Login = Callable[[User], dict[str, str]]

PATIENT = {
    "name": "Dossier patient",
    "description": "Dossier médical informatisé",
    "dgssi_level": 4,
    "confidentiality_years": 25,
    "justification": "Données de santé (loi 09-08, art. 24)",
}


def _post(client: TestClient, url: str, headers: dict[str, str], body: dict) -> dict:
    response = client.post(url, headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _asset(client: TestClient, headers: dict[str, str], name: str) -> dict:
    return _post(client, "/api/v1/assets", headers, {"name": name, "type": "it"})


def test_service_crud(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.RSSI])
    service = _post(client, "/api/v1/services", headers, PATIENT)
    assert service["confidentiality_years"] == 25
    url = f"/api/v1/services/{service['id']}"
    patched = client.patch(url, headers=headers, json={"confidentiality_years": 30})
    assert patched.json()["confidentiality_years"] == 30
    assert client.get("/api/v1/services", headers=headers).json()[0]["name"] == "Dossier patient"
    assert client.post("/api/v1/services", headers=headers, json=PATIENT).status_code == 409
    assert client.delete(url, headers=headers).status_code == 204
    assert client.get(url, headers=headers).status_code == 404


def test_service_validation(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.RSSI])
    for bad in ({"confidentiality_years": -1}, {"confidentiality_years": 101}, {"dgssi_level": 5}):
        response = client.post("/api/v1/services", headers=headers, json={**PATIENT, **bad})
        assert response.status_code == 422


def test_service_readers(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    _post(client, "/api/v1/services", login(org_a.users[Role.RSSI]), PATIENT)
    auditor = login(org_a.users[Role.AUDITOR])
    assert len(client.get("/api/v1/services", headers=auditor).json()) == 1
    assert client.post("/api/v1/services", headers=auditor, json=PATIENT).status_code == 403


def test_link_and_unlink_assets(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    service = _post(client, "/api/v1/services", headers, PATIENT)
    asset = _asset(client, headers, "Serveur DPI")
    url = f"/api/v1/services/{service['id']}/assets"

    linked = client.post(url, headers=headers, json={"asset_id": asset["id"]})
    assert linked.status_code == 201
    assert [a["name"] for a in linked.json()] == ["Serveur DPI"]
    assert client.post(url, headers=headers, json={"asset_id": asset["id"]}).status_code == 409

    assert client.delete(f"{url}/{asset['id']}", headers=headers).status_code == 204
    assert client.get(url, headers=headers).json() == []
    assert client.delete(f"{url}/{asset['id']}", headers=headers).status_code == 404


def test_cannot_link_archived_or_foreign_asset(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.ANALYST])
    service = _post(client, "/api/v1/services", headers, PATIENT)
    url = f"/api/v1/services/{service['id']}/assets"

    archived = _asset(client, headers, "Ancien serveur")
    client.delete(f"/api/v1/assets/{archived['id']}", headers=headers)
    assert client.post(url, headers=headers, json={"asset_id": archived["id"]}).status_code == 422

    foreign = _asset(client, login(org_b.users[Role.ANALYST]), "Serveur B")
    assert client.post(url, headers=headers, json={"asset_id": foreign["id"]}).status_code == 404


def test_service_of_other_org_is_404(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    service_b = _post(client, "/api/v1/services", login(org_b.users[Role.RSSI]), PATIENT)
    headers_a = login(org_a.users[Role.RSSI])
    url = f"/api/v1/services/{service_b['id']}"
    assert client.get(url, headers=headers_a).status_code == 404
    assert client.patch(url, headers=headers_a, json={"name": "X"}).status_code == 404
    assert client.delete(url, headers=headers_a).status_code == 404
    assert client.get(f"{url}/assets", headers=headers_a).status_code == 404
    assert client.get("/api/v1/services", headers=headers_a).json() == []


def test_zones_crud_and_delete_keeps_assets(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.ADMIN])
    zone = _post(client, "/api/v1/zones", headers, {"name": "DMZ", "trust_level": 1})
    asset = _post(
        client, "/api/v1/assets", headers, {"name": "Portail", "type": "app", "zone_id": zone["id"]}
    )
    url = f"/api/v1/zones/{zone['id']}"
    assert client.patch(url, headers=headers, json={"trust_level": 2}).json()["trust_level"] == 2
    assert (
        client.post(
            "/api/v1/zones", headers=headers, json={"name": "DMZ", "trust_level": 1}
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/zones", headers=headers, json={"name": "LAN", "trust_level": 9}
        ).status_code
        == 422
    )

    # Isolation
    headers_b = login(org_b.users[Role.ADMIN])
    assert client.get(url, headers=headers_b).status_code == 404
    assert client.delete(url, headers=headers_b).status_code == 404

    assert client.delete(url, headers=headers).status_code == 204
    assert client.get(f"/api/v1/assets/{asset['id']}", headers=headers).json()["zone_id"] is None
