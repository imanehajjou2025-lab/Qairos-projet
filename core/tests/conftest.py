"""Fixtures de test.

Les tests qui touchent la base utilisent une vraie base PostgreSQL dédiée (`<base>_test`),
créée et migrée par Alembic au début de la session, puis vidée après chaque test.
URL : TEST_DATABASE_URL, sinon dérivée de DATABASE_URL (variable ou fichier ../.env).
"""

import os
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.engine import make_url

CORE_DIR = Path(__file__).resolve().parents[1]


def _read_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
    return values


def _test_database_url() -> str:
    if url := os.environ.get("TEST_DATABASE_URL"):
        return url
    base = os.environ.get("DATABASE_URL") or _read_dotenv(CORE_DIR.parent / ".env").get(
        "DATABASE_URL", "postgresql+psycopg://qairos:qairos@localhost:5433/qairos"
    )
    parsed = make_url(base)
    return parsed.set(database=f"{parsed.database}_test").render_as_string(hide_password=False)


# Valeurs fixées avant tout import de l'application (get_settings est mis en cache).
TEST_DATABASE_URL = _test_database_url()
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("JWT_SECRET", "test-secret-qairos-0123456789abcdef0123")
os.environ["ENVIRONMENT"] = "test"
os.environ["CELERY_EAGER"] = "true"  # tâches Celery exécutées dans le processus de test

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db import get_engine, get_sessionmaker  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base, Organization, Role, User  # noqa: E402
from app.security import hash_password  # noqa: E402

PASSWORD = "MotDePasse-Test-2026!"


def _ensure_database() -> None:
    url = make_url(TEST_DATABASE_URL)
    admin_engine = create_engine(
        url.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 3},
    )
    try:
        with admin_engine.connect() as conn:
            exists = conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}
            )
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    except Exception as exc:  # pragma: no cover - message d'aide
        pytest.exit(
            f"Base de test PostgreSQL injoignable ({url.render_as_string()}). "
            f"Lancez la pile Docker (profil core). Détail : {exc}",
            returncode=2,
        )
    finally:
        admin_engine.dispose()


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[None]:
    _ensure_database()
    cfg = Config(str(CORE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(CORE_DIR / "alembic"))
    command.upgrade(cfg, "head")
    yield
    get_engine().dispose()


@pytest.fixture
def db(migrated_db: None) -> Iterator[Session]:
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()
        tables = ", ".join(f'"{t.schema}"."{t.name}"' for t in Base.metadata.sorted_tables)
        with get_engine().begin() as conn:
            conn.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@dataclass
class OrgFixture:
    org: Organization
    users: dict[Role, User]


def _make_org(db: Session, slug: str) -> OrgFixture:
    org = Organization(name=f"Organisation {slug}", slug=slug)
    db.add(org)
    db.flush()
    users = {}
    for role in Role:
        if role == Role.AI_SERVICE:
            continue
        user = User(
            org_id=org.id,
            email=f"{role.value}@{slug}.ma",
            full_name=f"{role.value.title()} {slug}",
            role=role,
            password_hash=hash_password(PASSWORD),
            is_active=True,
        )
        db.add(user)
        users[role] = user
    db.commit()
    return OrgFixture(org=org, users=users)


@pytest.fixture
def org_a(db: Session) -> OrgFixture:
    return _make_org(db, "org-a")


@pytest.fixture
def org_b(db: Session) -> OrgFixture:
    return _make_org(db, "org-b")


@pytest.fixture
def login(client: TestClient) -> Callable[[User], dict[str, str]]:
    def _login(user: User, password: str = PASSWORD) -> dict[str, str]:
        response = client.post(
            "/api/v1/auth/login", json={"email": user.email, "password": password}
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _login


def random_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture(autouse=True)
def _evidence_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Les preuves des tests vont dans un dossier temporaire, jamais dans ./data."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "evidence_dir", tmp_path / "evidence")
    monkeypatch.setattr(get_settings(), "ledger_key_path", tmp_path / "ledger" / "ml-dsa-65.key")
    return tmp_path / "evidence"
