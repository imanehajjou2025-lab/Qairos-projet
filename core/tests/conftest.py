import os

# Valeurs de test fixées avant tout import de l'application.
os.environ.setdefault("JWT_SECRET", "test-secret-qairos-0123456789abcdef0123")
os.environ.setdefault("ENVIRONMENT", "test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())
