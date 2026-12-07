"""Phase 2 — RBAC en données, sessions, comptes de service, séparation des tâches."""

from datetime import timedelta

from app.models import Role, User, UserSession
from app.services.sessions import now
from tests.conftest import PASSWORD

API = "/api/v1"


def _h(login, org, role):
    return login(org.users[role])


def _role_id(client, headers, code):
    roles = client.get(f"{API}/roles", headers=headers).json()
    return next(r["id"] for r in roles if r["code"] == code)


def test_default_matrix_matches_legacy_roles(client, org_a, login):
    h = _h(login, org_a, Role.ADMIN)
    me = client.get(f"{API}/auth/me", headers=h).json()
    assert "users.manage" in me["permissions"]
    assert "risk.accept" not in me["permissions"]
    rssi = client.get(f"{API}/auth/me", headers=_h(login, org_a, Role.RSSI)).json()
    assert "risk.accept" in rssi["permissions"] and "users.manage" not in rssi["permissions"]


def test_analyst_cannot_manage_users_or_roles(client, org_a, login):
    h = _h(login, org_a, Role.ANALYST)
    assert client.get(f"{API}/users", headers=h).status_code == 403
    r = client.post(f"{API}/roles", headers=h, json={"code": "x1", "name": "Xx"})
    assert r.status_code == 403


def test_custom_role_and_additional_role_grant_permission(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    created = client.post(
        f"{API}/roles",
        headers=admin,
        json={"code": "scope_keeper", "name": "Gardien", "permissions": ["scopes.manage"]},
    )
    assert created.status_code == 201, created.text
    exe = org_a.users[Role.EXECUTIVE]
    h = login(exe)
    assert (
        client.post(
            f"{API}/scopes", headers=h, json={"name": "s", "targets": ["10.0.0.0/24"]}
        ).status_code
        == 403
    )
    r = client.put(
        f"{API}/users/{exe.id}/roles", headers=admin, json={"role_ids": [created.json()["id"]]}
    )
    assert r.status_code == 200, r.text
    assert "scopes.manage" in r.json()["permissions"]
    # Effet immédiat : même jeton, nouvelle permission.
    assert (
        client.post(
            f"{API}/scopes", headers=h, json={"name": "s", "targets": ["10.0.0.0/24"]}
        ).status_code
        == 201
    )


def test_unknown_permission_and_ai_human_only_rejected(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    bad = client.post(
        f"{API}/roles", headers=admin, json={"code": "bad", "name": "Bad", "permissions": ["nope"]}
    )
    assert bad.status_code in (400, 422)
    ai = _role_id(client, admin, "ai_service")
    r = client.put(
        f"{API}/roles/{ai}/permissions", headers=admin, json={"permissions": ["plan.approve"]}
    )
    assert r.status_code in (400, 403, 422)


def test_lockout_guard_keeps_admin_able_to_manage(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    rid = _role_id(client, admin, "admin")
    r = client.put(
        f"{API}/roles/{rid}/permissions", headers=admin, json={"permissions": ["auditlog.read"]}
    )
    assert r.status_code in (400, 409, 422)


def test_system_role_cannot_be_deleted(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    rid = _role_id(client, admin, "analyst")
    assert client.delete(f"{API}/roles/{rid}", headers=admin).status_code in (400, 409)


def test_roles_are_isolated_between_orgs(client, org_a, org_b, login):
    admin_a, admin_b = _h(login, org_a, Role.ADMIN), _h(login, org_b, Role.ADMIN)
    rid_b = _role_id(client, admin_b, "analyst")
    assert client.get(f"{API}/roles/{rid_b}", headers=admin_a).status_code == 404
    assert (
        client.put(
            f"{API}/roles/{rid_b}/permissions", headers=admin_a, json={"permissions": []}
        ).status_code
        == 404
    )
    user_b = org_b.users[Role.ANALYST]
    assert client.get(f"{API}/users/{user_b.id}/permissions", headers=admin_a).status_code == 404


def test_logout_revokes_session(client, org_a, login):
    h = _h(login, org_a, Role.ANALYST)
    assert client.get(f"{API}/auth/me", headers=h).status_code == 200
    assert client.post(f"{API}/auth/logout", headers=h).status_code == 204
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401


def test_revoke_sessions_and_deactivation_cut_access(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    target = org_a.users[Role.ANALYST]
    h = login(target)
    assert (
        client.post(f"{API}/users/{target.id}/revoke-sessions", headers=admin).json()["revoked"]
        >= 1
    )
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401
    h2 = login(target)
    assert (
        client.patch(
            f"{API}/users/{target.id}", headers=admin, json={"is_active": False}
        ).status_code
        == 200
    )
    assert client.get(f"{API}/auth/me", headers=h2).status_code == 401


def test_expired_session_rejected(client, org_a, login, db):
    h = _h(login, org_a, Role.ANALYST)
    session = db.query(UserSession).filter_by(user_id=org_a.users[Role.ANALYST].id).one()
    session.expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401


def test_service_account_token_flow(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    created = client.post(
        f"{API}/users",
        headers=admin,
        json={"email": "ai@org-a.ma", "full_name": "Service IA", "role": "ai_service"},
    )
    assert created.status_code == 201, created.text
    uid = created.json()["id"]
    # Pas de connexion par mot de passe pour un compte de service.
    assert (
        client.post(
            f"{API}/auth/login", json={"email": "ai@org-a.ma", "password": PASSWORD}
        ).status_code
        == 401
    )
    token = client.post(f"{API}/users/{uid}/service-token", headers=admin, json={"days": 7})
    assert token.status_code == 200, token.text
    h = {"Authorization": f"Bearer {token.json()['access_token']}"}
    me = client.get(f"{API}/auth/me", headers=h).json()
    assert set(me["permissions"]) == {"ai.context.read", "ai.draft.write"}
    # Le compte de service ne peut rien administrer.
    assert client.get(f"{API}/users", headers=h).status_code == 403
    assert client.post(f"{API}/users/{uid}/revoke-sessions", headers=admin).status_code == 200
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401
    # Un utilisateur humain n'a pas de jeton de service.
    human = org_a.users[Role.ANALYST]
    assert (
        client.post(f"{API}/users/{human.id}/service-token", headers=admin, json={}).status_code
        == 400
    )


def test_static_sod_conflict_detected_on_cumulation(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    analyst = org_a.users[Role.ANALYST]  # remediation.submit
    auditor_role = _role_id(client, admin, "auditor")  # remediation.verify
    r = client.put(
        f"{API}/users/{analyst.id}/roles", headers=admin, json={"role_ids": [auditor_role]}
    )
    assert r.status_code == 200
    assert "submit-verify" in r.json()["sod_conflicts"]


def test_org_profile_update_is_partial_and_audited(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    r = client.patch(
        f"{API}/organizations/{org_a.org.id}",
        headers=admin,
        json={"sector": "Commerce", "country": "MA", "size_band": "small"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["sector"] == "Commerce" and r.json()["name"] == org_a.org.name
    log = client.get(f"{API}/audit-log", headers=admin).json()
    assert any(e["action"] == "organization.update" for e in log)


def test_user_cannot_become_service_account(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    uid = org_a.users[Role.ANALYST].id
    assert (
        client.patch(f"{API}/users/{uid}", headers=admin, json={"role": "ai_service"}).status_code
        == 400
    )


def test_user_activity_history(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    uid = org_a.users[Role.ANALYST].id
    client.patch(f"{API}/users/{uid}", headers=admin, json={"full_name": "Nouveau Nom"})
    acts = client.get(f"{API}/users/{uid}/activity", headers=admin).json()
    assert any(a["action"] == "user.update" for a in acts)


_ = User
