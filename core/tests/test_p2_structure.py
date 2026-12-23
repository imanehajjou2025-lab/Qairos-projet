"""Phase 2 — garde-fous structurels : cloisonnement, authentification, moteurs, contrat."""

import ast
import json
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import jsonschema

from app.engines.quantum.temporal_engine import effective_status, is_overdue
from app.main import create_app
from app.models import Base, Role
from app.services import events

APP = Path(__file__).resolve().parents[1] / "app"
CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
API = "/api/v1"

# Tables communes à toutes les organisations (référentiels) ou racine du cloisonnement.
GLOBAL_TABLES = {
    "organizations",
    "reference_imports",
    "cve_records",
    "kev_entries",
    "epss_scores",
    "frameworks",
    "requirements",
    # Base de connaissances : org_id vide = corpus commun (lois, normes, référentiels), jamais une
    # donnée d'organisation ; chaque lecture est filtrée sur « org_id = X OU org_id IS NULL ».
    "kb_documents",
    "kb_chunks",
}


def test_every_table_is_org_scoped_except_declared_global_ones():
    missing = []
    for table in Base.metadata.sorted_tables:
        if table.name in GLOBAL_TABLES:
            continue
        col = table.columns.get("org_id")
        fks = {fk.column.table.name for fk in col.foreign_keys} if col is not None else set()
        if col is None or col.nullable or "organizations" not in fks:
            missing.append(table.name)
    assert not missing, f"tables sans org_id obligatoire : {missing}"


def test_every_route_requires_authentication(client):
    public = {(f"{API}/auth/login", "post"), (f"{API}/health", "get")}
    checked = 0
    for path, methods in create_app().openapi()["paths"].items():
        if not path.startswith(API):
            continue
        for method in methods:
            if (path, method) in public:
                continue
            url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
            r = client.request(method.upper(), url)
            assert r.status_code == 401, f"{method.upper()} {path} -> {r.status_code}"
            checked += 1
    assert checked > 50


def test_ai_service_role_has_no_human_only_permission(client, org_a, login):
    from app.permissions import DEFAULT_ROLE_PERMISSIONS, HUMAN_ONLY

    assert not (set(DEFAULT_ROLE_PERMISSIONS[Role.AI_SERVICE]) & set(HUMAN_ONLY))


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def test_engines_are_pure_and_independent():
    forbidden = (
        "sqlalchemy",
        "fastapi",
        "app.models",
        "app.db",
        "app.services",
        "app.api",
        "httpx",
    )
    for py in (APP / "engines").rglob("*.py"):
        for mod in _imports(py):
            assert not mod.startswith(forbidden), f"{py.name} importe {mod}"
    for py in (APP / "engines/quantum/risk_engine").rglob("*.py"):
        assert not any("temporal_engine" in m for m in _imports(py))
    for py in (APP / "engines/quantum/temporal_engine").rglob("*.py"):
        assert not any("risk_engine" in m for m in _imports(py))


def test_overdue_rule_is_single_and_consistent():
    today = date(2026, 12, 10)
    assert is_overdue(date(2026, 12, 9), "open", today)
    assert not is_overdue(date(2026, 12, 10), "open", today)  # le jour J n'est pas un retard
    assert not is_overdue(date(2026, 12, 1), "done", today)
    assert not is_overdue(None, "open", today)
    assert effective_status(date(2026, 12, 1), "in_progress", today) == "overdue"
    assert effective_status(date(2027, 1, 1), "in_progress", today) == "in_progress"
    aware = datetime(2026, 12, 9, 23, 0, tzinfo=UTC)
    assert is_overdue(aware, "open", datetime(2026, 12, 10, 1, 0, tzinfo=UTC))
    assert is_overdue(datetime.now(UTC) - timedelta(days=2), "open")


def test_contract_v11_accepts_new_types_and_still_validates_v10_example():
    schema = json.loads((CONTRACTS / "observation.schema.json").read_text(encoding="utf-8"))
    example = json.loads(
        (CONTRACTS / "examples" / "observations.openvas.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(example, schema, format_checker=jsonschema.FormatChecker())
    for kind in ("configuration", "software", "secret"):
        body = json.loads(json.dumps(example))
        body["observations"][0]["type"] = kind
        jsonschema.validate(body, schema, format_checker=jsonschema.FormatChecker())
    body = json.loads(json.dumps(example))
    body["observations"][0]["type"] = "inconnu"
    try:
        jsonschema.validate(body, schema)
        raise AssertionError("type inconnu accepté")
    except jsonschema.ValidationError:
        pass


def test_new_observation_types_are_accepted_by_the_api(client, org_a, login):
    admin, analyst = login(org_a.users[Role.ADMIN]), login(org_a.users[Role.ANALYST])
    scope = client.post(
        f"{API}/scopes", headers=admin, json={"name": "S1", "targets": ["10.0.0.0/24"]}
    ).json()
    for kind in ("configuration", "software", "secret"):
        r = client.post(
            f"{API}/observations",
            headers=analyst,
            json={
                "scope_id": scope["id"],
                "observations": [
                    {
                        "source_tool": "t",
                        "connector_version": "1",
                        "type": kind,
                        "target": "10.0.0.5",
                        "identifier": f"id-{kind}",
                        "severity": "low",
                    }
                ],
            },
        )
        assert r.status_code == 200, r.text


# --- Événements -----------------------------------------------------------------------


def test_events_are_processed_isolated_and_failures_are_kept(client, org_a, org_b, login, db):
    seen = []

    @events.on("test.ok")
    def ok(_db, event):
        seen.append(event.org_id)

    @events.on("test.boom")
    def boom(_db, event):
        raise RuntimeError("abonné défaillant")

    try:
        events.emit(db, org_a.org.id, "test.ok")
        events.emit(db, org_a.org.id, "test.boom")
        events.emit(db, org_b.org.id, "test.ok")
        db.commit()
        admin = login(org_a.users[Role.ADMIN])
        assert client.get(f"{API}/events/stats", headers=admin).json()["pending"] == 2
        res = client.post(f"{API}/events/process", headers=admin).json()
        assert res == {"processed": 1, "failed": 1}
        assert seen == [org_a.org.id]  # l'organisation B n'a pas été traitée par A
        stats = client.get(f"{API}/events/stats", headers=admin).json()
        assert stats["processed"] == 1 and stats["pending"] == 1  # l'échec est retentable
        failed = [
            e
            for e in client.get(f"{API}/events", headers=admin, params={"kind": "test.boom"}).json()
        ]
        assert failed[0]["attempts"] == 1 and "abonné défaillant" in failed[0]["error"]
        assert (
            client.get(f"{API}/events/stats", headers=login(org_a.users[Role.ANALYST])).status_code
            == 403
        )
    finally:
        events._handlers.pop("test.ok", None)
        events._handlers.pop("test.boom", None)


def test_reference_imports_are_global_and_deduplicated(client, org_a, org_b, login, db):
    from app.services.reference import record_import

    row, created = record_import(
        db, kind="kev", source="CISA", content=b"{}", record_count=0, version="2026-12-01"
    )
    again, created2 = record_import(db, kind="kev", source="CISA", content=b"{}", record_count=0)
    db.commit()
    assert created and not created2 and row.id == again.id
    for org in (org_a, org_b):
        got = client.get(f"{API}/reference-imports", headers=login(org.users[Role.ANALYST])).json()
        assert [g["kind"] for g in got] == ["kev"]
