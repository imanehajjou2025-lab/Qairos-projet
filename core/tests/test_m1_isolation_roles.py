"""P1 — cloisonnement par organisation (404) et respect des rôles (403)."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Role, User
from tests.conftest import OrgFixture, random_id

Login = Callable[[User], dict[str, str]]
NON_ADMIN = [Role.RSSI, Role.ANALYST, Role.AUDITOR, Role.EXECUTIVE]
NEW_USER = {
    "email": "nouvel.analyste@org-a.ma",
    "full_name": "Nouvel Analyste",
    "role": "analyst",
    "password": "Un-Mot-De-Passe-Solide-42",
}


# --- Organisations ---------------------------------------------------------------


def test_organizations_list_only_own(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    response = client.get("/api/v1/organizations", headers=login(org_a.users[Role.EXECUTIVE]))
    assert response.status_code == 200
    assert [o["slug"] for o in response.json()] == ["org-a"]


def test_other_organization_is_404(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.ADMIN])
    other = str(org_b.org.id)
    assert client.get(f"/api/v1/organizations/{other}", headers=headers).status_code == 404
    patch = client.patch(f"/api/v1/organizations/{other}", headers=headers, json={"name": "Pirate"})
    assert patch.status_code == 404
    assert client.get(f"/api/v1/organizations/{random_id()}", headers=headers).status_code == 404


def test_only_admin_renames_organization(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    url = f"/api/v1/organizations/{org_a.org.id}"
    denied = client.patch(url, headers=login(org_a.users[Role.RSSI]), json={"name": "X Y"})
    assert denied.status_code == 403
    ok = client.patch(url, headers=login(org_a.users[Role.ADMIN]), json={"name": "CHU Atlas"})
    assert ok.status_code == 200
    assert ok.json()["name"] == "CHU Atlas"


# --- Utilisateurs ----------------------------------------------------------------


@pytest.mark.parametrize("role", NON_ADMIN)
def test_non_admin_cannot_manage_users(
    client: TestClient, org_a: OrgFixture, login: Login, role: Role
) -> None:
    headers = login(org_a.users[role])
    target = org_a.users[Role.ANALYST].id
    assert client.get("/api/v1/users", headers=headers).status_code == 403
    assert client.post("/api/v1/users", headers=headers, json=NEW_USER).status_code == 403
    assert client.get(f"/api/v1/users/{target}", headers=headers).status_code == 403
    response = client.patch(f"/api/v1/users/{target}", headers=headers, json={"role": "admin"})
    assert response.status_code == 403
    assert response.json()["detail"] == "Action non autorisée pour votre rôle"


def test_admin_lists_only_own_users(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    response = client.get("/api/v1/users", headers=login(org_a.users[Role.ADMIN]))
    assert response.status_code == 200
    emails = {u["email"] for u in response.json()}
    assert emails == {u.email for u in org_a.users.values()}


def test_admin_cannot_reach_user_of_other_org(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login, db: Session
) -> None:
    headers = login(org_a.users[Role.ADMIN])
    victim = org_b.users[Role.RSSI]
    assert client.get(f"/api/v1/users/{victim.id}", headers=headers).status_code == 404
    response = client.patch(
        f"/api/v1/users/{victim.id}", headers=headers, json={"is_active": False}
    )
    assert response.status_code == 404
    db.refresh(victim)
    assert victim.is_active is True


def test_admin_creates_user_in_own_org_and_it_is_audited(
    client: TestClient, org_a: OrgFixture, login: Login, db: Session
) -> None:
    admin = org_a.users[Role.ADMIN]
    response = client.post("/api/v1/users", headers=login(admin), json=NEW_USER)
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["org_id"] == str(org_a.org.id)
    assert "password" not in created and "password_hash" not in created

    entry = db.scalar(select(AuditLog).where(AuditLog.action == "user.create"))
    assert entry is not None
    assert entry.user_id == admin.id
    assert str(entry.entity_id) == created["id"]
    assert "password" not in entry.payload

    # Le nouveau compte peut se connecter.
    login_resp = client.post(
        "/api/v1/auth/login", json={"email": NEW_USER["email"], "password": NEW_USER["password"]}
    )
    assert login_resp.status_code == 200


def test_duplicate_email_rejected_even_across_orgs(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    body = {**NEW_USER, "email": org_b.users[Role.RSSI].email}
    response = client.post("/api/v1/users", headers=login(org_a.users[Role.ADMIN]), json=body)
    assert response.status_code == 409


def test_weak_password_rejected_in_french(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    body = {**NEW_USER, "password": "court"}
    response = client.post("/api/v1/users", headers=login(org_a.users[Role.ADMIN]), json=body)
    assert response.status_code == 422
    assert response.json()["detail"] == "Données invalides"


def test_admin_cannot_lock_himself_out(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    admin = org_a.users[Role.ADMIN]
    headers = login(admin)
    for body in ({"is_active": False}, {"role": "analyst"}):
        response = client.patch(f"/api/v1/users/{admin.id}", headers=headers, json=body)
        assert response.status_code == 400


def test_role_change_applies_immediately(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    """Le rôle est relu en base à chaque requête, pas pris dans le jeton."""
    analyst = org_a.users[Role.ANALYST]
    analyst_headers = login(analyst)
    promote = client.patch(
        f"/api/v1/users/{analyst.id}",
        headers=login(org_a.users[Role.ADMIN]),
        json={"role": "admin"},
    )
    assert promote.status_code == 200
    assert client.get("/api/v1/users", headers=analyst_headers).status_code == 200


# --- Journal d'audit -------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.ANALYST, Role.EXECUTIVE])
def test_audit_log_forbidden_for_role(
    client: TestClient, org_a: OrgFixture, login: Login, role: Role
) -> None:
    assert client.get("/api/v1/audit-log", headers=login(org_a.users[role])).status_code == 403


@pytest.mark.parametrize("role", [Role.ADMIN, Role.RSSI, Role.AUDITOR])
def test_audit_log_is_isolated_per_org(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login, role: Role
) -> None:
    login(org_b.users[Role.RSSI])  # crée une entrée dans le journal de B
    response = client.get("/api/v1/audit-log", headers=login(org_a.users[role]))
    assert response.status_code == 200
    entries = response.json()
    assert entries, "la connexion de l'utilisateur A doit être journalisée"
    b_user_ids = {str(u.id) for u in org_b.users.values()}
    assert not any(e["user_id"] in b_user_ids for e in entries)


def test_audit_log_filters(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ADMIN])
    client.post("/api/v1/users", headers=headers, json=NEW_USER)
    response = client.get("/api/v1/audit-log?action=user.create", headers=headers)
    assert response.status_code == 200
    assert [e["action"] for e in response.json()] == ["user.create"]
