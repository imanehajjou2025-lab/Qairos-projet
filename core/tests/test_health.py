import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import db
from app.config import Settings
from app.tasks import ping


@pytest.mark.parametrize("path", ["/health", "/api/v1/health"])
def test_health_ok(client: TestClient, monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    monkeypatch.setattr(db, "check_database", lambda: True)
    response = client.get(path)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "qairos-core"
    assert body["checks"]["database"] == "ok"


def test_health_degraded_when_database_down(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(db, "check_database", lambda: False)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"]["database"] == "indisponible"


def test_placeholder_jwt_secret_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(jwt_secret="change-me-with-a-long-random-value-0000")


def test_short_jwt_secret_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(jwt_secret="trop-court")


def test_celery_ping_task_runs_locally() -> None:
    assert ping.apply().get() == "pong"
