from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditLog, Role, User
from app.security import create_access_token
from tests.conftest import PASSWORD, OrgFixture

Login = Callable[[User], dict[str, str]]


def test_login_returns_token_and_me(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    rssi = org_a.users[Role.RSSI]
    me = client.get("/api/v1/auth/me", headers=login(rssi))
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == rssi.email
    assert body["role"] == "rssi"
    assert body["organization"]["slug"] == "org-a"
    assert "password_hash" not in body


def test_login_is_case_insensitive_on_email(client: TestClient, org_a: OrgFixture) -> None:
    email = org_a.users[Role.ANALYST].email.upper()
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("email", "password"),
    [("rssi@org-a.ma", "mauvais-mot-de-passe"), ("inconnu@org-a.ma", PASSWORD)],
)
def test_login_failures_share_one_message(
    client: TestClient, org_a: OrgFixture, email: str, password: str
) -> None:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 401
    assert response.json()["detail"] == "Identifiants invalides"


def test_inactive_user_cannot_login_nor_use_token(
    client: TestClient, db: Session, org_a: OrgFixture, login: Login
) -> None:
    user = org_a.users[Role.ANALYST]
    headers = login(user)
    user.is_active = False
    db.commit()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    response = client.post("/api/v1/auth/login", json={"email": user.email, "password": PASSWORD})
    assert response.status_code == 401


def test_me_requires_token(client: TestClient, db: Session) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["detail"] == "Authentification requise"


def test_tampered_and_expired_tokens_rejected(client: TestClient, org_a: OrgFixture) -> None:
    user = org_a.users[Role.RSSI]
    token, _ = create_access_token(user.id, user.org_id, user.role.value)
    forged = jwt.encode(
        jwt.decode(token, options={"verify_signature": False}), "autre-secret-" * 4, "HS256"
    )
    expired = jwt.encode(
        {
            "sub": str(user.id),
            "org": str(user.org_id),
            "type": "access",
            "iss": "qairos-core",
            "iat": datetime.now(UTC) - timedelta(hours=2),
            "exp": datetime.now(UTC) - timedelta(hours=1),
        },
        get_settings().jwt_secret,
        "HS256",
    )
    for bad in (forged, expired, "pas-un-jeton"):
        response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad}"})
        assert response.status_code == 401


def test_token_with_wrong_org_claim_rejected(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture
) -> None:
    """Un jeton qui prétend appartenir à une autre organisation est refusé."""
    user = org_a.users[Role.RSSI]
    token, _ = create_access_token(user.id, org_b.org.id, user.role.value)
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_login_success_and_failure_are_audited(
    client: TestClient, db: Session, org_a: OrgFixture
) -> None:
    user = org_a.users[Role.RSSI]
    client.post("/api/v1/auth/login", json={"email": user.email, "password": "faux-mdp"})
    client.post("/api/v1/auth/login", json={"email": user.email, "password": PASSWORD})
    actions = list(
        db.scalars(
            select(AuditLog.action).where(AuditLog.user_id == user.id).order_by("created_at")
        )
    )
    assert actions == ["auth.login_failed", "auth.login"]
