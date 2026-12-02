"""P2 — actifs : CRUD, archivage, historique, rôles, cloisonnement."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Role, User
from tests.conftest import OrgFixture, random_id

Login = Callable[[User], dict[str, str]]
WRITERS = [Role.ADMIN, Role.RSSI, Role.ANALYST]
READERS = [Role.AUDITOR, Role.EXECUTIVE]

VPN = {
    "name": "VPN siège",
    "type": "network",
    "hostname": "VPN.CHU-Atlas.ma",
    "ip": "10.0.1.10",
    "criticality": 4,
    "dgssi_level": 4,
    "internet_exposed": True,
}


def _create(client: TestClient, headers: dict[str, str], **overrides: object) -> dict:
    response = client.post("/api/v1/assets", headers=headers, json={**VPN, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize("role", WRITERS)
def test_writers_create_asset(
    client: TestClient, org_a: OrgFixture, login: Login, role: Role
) -> None:
    asset = _create(client, login(org_a.users[role]))
    assert asset["hostname"] == "vpn.chu-atlas.ma"  # normalisé
    assert asset["ip"] == "10.0.1.10"
    assert asset["archived"] is False


@pytest.mark.parametrize("role", READERS)
def test_readers_are_read_only(
    client: TestClient, org_a: OrgFixture, login: Login, role: Role
) -> None:
    asset = _create(client, login(org_a.users[Role.ANALYST]))
    headers = login(org_a.users[role])
    assert client.get("/api/v1/assets", headers=headers).status_code == 200
    assert client.get(f"/api/v1/assets/{asset['id']}", headers=headers).status_code == 200
    assert client.post("/api/v1/assets", headers=headers, json=VPN).status_code == 403
    url = f"/api/v1/assets/{asset['id']}"
    assert client.patch(url, headers=headers, json={"owner": "X"}).status_code == 403
    assert client.delete(url, headers=headers).status_code == 403


def test_validation_errors_are_french(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    bad = {**VPN, "ip": "999.1.1.1", "criticality": 7, "type": "serveur"}
    response = client.post("/api/v1/assets", headers=headers, json=bad)
    assert response.status_code == 422
    messages = {e["champ"]: e["message"] for e in response.json()["erreurs"]}
    assert messages["body.ip"] == "adresse IP invalide"
    assert messages["body.criticality"] == "doit être ≤ 4"
    assert messages["body.type"].startswith("valeur non autorisée")


def test_duplicate_name_is_409(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    _create(client, headers)
    response = client.post("/api/v1/assets", headers=headers, json=VPN)
    assert response.status_code == 409
    assert response.json()["detail"] == "Un actif porte déjà ce nom"


def test_same_name_allowed_in_other_org(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    _create(client, login(org_a.users[Role.ANALYST]))
    _create(client, login(org_b.users[Role.ANALYST]))


def test_update_history_and_audit(
    client: TestClient, org_a: OrgFixture, login: Login, db: Session
) -> None:
    analyst = org_a.users[Role.ANALYST]
    headers = login(analyst)
    asset = _create(client, headers)
    url = f"/api/v1/assets/{asset['id']}"

    response = client.patch(url, headers=headers, json={"owner": "DSI", "criticality": 3})
    assert response.status_code == 200
    assert response.json()["owner"] == "DSI"
    # Aucun changement réel → pas de nouvelle entrée d'historique.
    client.patch(url, headers=headers, json={"owner": "DSI"})

    history = client.get(f"{url}/history", headers=headers).json()
    assert len(history) == 2
    assert "created" in history[0]["diff"]
    assert history[1]["diff"] == {
        "owner": {"before": None, "after": "DSI"},
        "criticality": {"before": 4, "after": 3},
    }
    assert history[1]["changed_by"] == str(analyst.id)

    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.entity_id == asset["id"])))
    assert {"asset.create", "asset.update"} <= actions


def test_null_on_required_field_rejected(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.ANALYST])
    asset = _create(client, headers)
    response = client.patch(f"/api/v1/assets/{asset['id']}", headers=headers, json={"name": None})
    assert response.status_code == 422


def test_clear_optional_field(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    asset = _create(client, headers)
    response = client.patch(f"/api/v1/assets/{asset['id']}", headers=headers, json={"ip": None})
    assert response.status_code == 200
    assert response.json()["ip"] is None


def test_archive_and_restore(
    client: TestClient, org_a: OrgFixture, login: Login, db: Session
) -> None:
    headers = login(org_a.users[Role.RSSI])
    asset = _create(client, headers)
    url = f"/api/v1/assets/{asset['id']}"
    assert client.delete(url, headers=headers).status_code == 204

    listed = [a["id"] for a in client.get("/api/v1/assets", headers=headers).json()]
    assert asset["id"] not in listed
    all_assets = client.get("/api/v1/assets?include_archived=true", headers=headers).json()
    assert asset["id"] in [a["id"] for a in all_assets]
    assert client.get(url, headers=headers).json()["archived"] is True

    restored = client.patch(url, headers=headers, json={"archived": False})
    assert restored.json()["archived"] is False
    actions = list(
        db.scalars(
            select(AuditLog.action)
            .where(AuditLog.entity_id == asset["id"])
            .order_by(AuditLog.created_at)
        )
    )
    assert actions[-2:] == ["asset.archive", "asset.restore"]


def test_filters(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    _create(client, headers)
    _create(
        client, headers, name="Serveur DPI", type="it", hostname="dpi01", internet_exposed=False
    )
    by_type = client.get("/api/v1/assets?type=it", headers=headers).json()
    assert [a["name"] for a in by_type] == ["Serveur DPI"]
    exposed = client.get("/api/v1/assets?internet_exposed=true", headers=headers).json()
    assert [a["name"] for a in exposed] == ["VPN siège"]
    search = client.get("/api/v1/assets?q=dpi", headers=headers).json()
    assert [a["name"] for a in search] == ["Serveur DPI"]


def test_isolation_between_orgs(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    asset_b = _create(client, login(org_b.users[Role.ANALYST]), name="Secret B")
    headers_a = login(org_a.users[Role.ADMIN])
    url = f"/api/v1/assets/{asset_b['id']}"
    assert client.get(url, headers=headers_a).status_code == 404
    assert client.patch(url, headers=headers_a, json={"owner": "A"}).status_code == 404
    assert client.delete(url, headers=headers_a).status_code == 404
    assert client.get(f"{url}/history", headers=headers_a).status_code == 404
    assert client.get("/api/v1/assets?include_archived=true", headers=headers_a).json() == []
    assert client.get(f"/api/v1/assets/{random_id()}", headers=headers_a).status_code == 404


def test_zone_of_other_org_is_404(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    zone_b = client.post(
        "/api/v1/zones",
        headers=login(org_b.users[Role.ADMIN]),
        json={"name": "DMZ", "trust_level": 1},
    ).json()
    response = client.post(
        "/api/v1/assets",
        headers=login(org_a.users[Role.ANALYST]),
        json={**VPN, "zone_id": zone_b["id"]},
    )
    assert response.status_code == 404
