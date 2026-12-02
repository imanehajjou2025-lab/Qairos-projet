import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Role
from app.services.bootstrap import BootstrapError, create_organization_with_admin

PASSWORD = "Admin-Bootstrap-2026!"


def _create(db: Session, **overrides: str) -> None:
    params = {
        "name": "CHU Atlas",
        "slug": "chu-atlas",
        "admin_email": "Admin@CHU-Atlas.ma",
        "admin_full_name": "Admin CHU",
        "admin_password": PASSWORD,
        **overrides,
    }
    create_organization_with_admin(db, **params)


def test_bootstrap_creates_org_and_admin_who_can_login(db: Session, client: TestClient) -> None:
    _create(db)
    response = client.post(
        "/api/v1/auth/login", json={"email": "admin@chu-atlas.ma", "password": PASSWORD}
    )
    assert response.status_code == 200
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {response.json()['access_token']}"},
    ).json()
    assert me["role"] == Role.ADMIN.value
    assert me["organization"]["slug"] == "chu-atlas"


@pytest.mark.parametrize(
    "overrides",
    [{"slug": "Mauvais Slug"}, {"admin_password": "court"}],
)
def test_bootstrap_validation(db: Session, overrides: dict[str, str]) -> None:
    with pytest.raises(BootstrapError):
        _create(db, **overrides)


def test_bootstrap_refuses_duplicates(db: Session) -> None:
    _create(db)
    with pytest.raises(BootstrapError):
        _create(db, admin_email="autre@chu-atlas.ma")
    with pytest.raises(BootstrapError):
        _create(db, slug="autre-org")
