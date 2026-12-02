"""P5 — scan en tâche de fond, inventaire, migration, CBOM CycloneDX 1.6, rôles, cloisonnement.

Les scanners sont remplacés par les captures réelles des labs (tests/fixtures) : les tests
n'ont pas besoin des conteneurs. Le scan réel est vérifié séparément dans Docker.
"""

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from cyclonedx.schema import SchemaVersion
from cyclonedx.validation.json import JsonStrictValidator
from fastapi.testclient import TestClient

from app.connectors import ScanError
from app.models import Role, User
from app.services.crypto import scan as scan_module
from app.services.crypto.normalize import ssh_findings, tls_findings
from tests.conftest import OrgFixture

Login = Callable[[User], dict[str, str]]
FIXTURES = Path(__file__).parent / "fixtures"


class FakeLabs:
    """Remplace sslyze / ssh-audit : chaque hôte renvoie la capture du mode choisi."""

    def __init__(self) -> None:
        self.mode = {"lab-legacy": "lab-legacy", "lab-pqc": "lab-pqc", "10.0.2.21": "lab-legacy"}
        self.calls: list[tuple[str, int]] = []

    def _load(self, kind: str, host: str, port: int) -> dict:
        self.calls.append((host, port))
        if host not in self.mode:
            raise ScanError(f"{kind.upper()} {host}:{port} injoignable (connexion refusée)")
        return json.loads((FIXTURES / f"{kind}_{self.mode[host]}.json").read_text("utf-8"))

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(
            scan_module.SCANNERS,
            "tls",
            (lambda h, p: self._load("tls", h, p), tls_findings, "sslyze"),
        )
        monkeypatch.setitem(
            scan_module.SCANNERS,
            "ssh",
            (lambda h, p: self._load("ssh", h, p), ssh_findings, "ssh-audit"),
        )


@pytest.fixture
def labs(monkeypatch: pytest.MonkeyPatch) -> FakeLabs:
    fake = FakeLabs()
    fake.install(monkeypatch)
    return fake


@pytest.fixture
def env(client: TestClient, org_a: OrgFixture, login: Login) -> dict:
    admin = login(org_a.users[Role.ADMIN])
    analyst = login(org_a.users[Role.ANALYST])
    scope = client.post(
        "/api/v1/scopes",
        headers=admin,
        json={
            "name": "Labs",
            "targets": ["lab-legacy", "lab-pqc", "lab-absent", "10.0.2.0/24"],
            "rate_limit": 1000,
        },
    ).json()
    assets = {}
    for body in (
        {"name": "Serveur legacy", "type": "it", "hostname": "lab-legacy", "criticality": 4},
        {"name": "Serveur PQC", "type": "it", "hostname": "lab-pqc"},
        {"name": "Serveur DPI", "type": "it", "ip": "10.0.2.20"},
    ):
        assets[body["name"]] = client.post("/api/v1/assets", headers=analyst, json=body).json()
    return {"admin": admin, "analyst": analyst, "scope": scope, "assets": assets}


def _scan(client: TestClient, env: dict, targets: list[dict] | None, headers=None) -> dict:
    body: dict = {"scope_id": env["scope"]["id"]}
    if targets is not None:
        body["targets"] = targets
    response = client.post("/api/v1/crypto/scan", headers=headers or env["analyst"], json=body)
    assert response.status_code == 202, response.text
    task = client.get(f"/api/v1/tasks/{response.json()['task_id']}", headers=env["analyst"])
    assert task.status_code == 200
    return task.json()


LAB_TARGETS = [
    {"host": "lab-legacy", "protocol": "tls"},
    {"host": "lab-legacy", "protocol": "ssh"},
    {"host": "lab-pqc", "protocol": "tls"},
    {"host": "lab-pqc", "protocol": "ssh"},
]


def _inventory(client: TestClient, env: dict, query: str = "") -> list[dict]:
    return client.get(f"/api/v1/crypto/assets{query}", headers=env["analyst"]).json()


def test_scan_labs_acceptance(client: TestClient, env: dict, labs: FakeLabs) -> None:
    task = _scan(client, env, LAB_TARGETS)
    assert task["status"] == "success", task
    assert [t["status"] for t in task["result"]["targets"]] == ["ok"] * 4
    assert task["params"]["targets"][0] == {"host": "lab-legacy", "protocol": "tls", "port": 443}
    assert ("lab-legacy", 22) in labs.calls

    inventory = _inventory(client, env)
    legacy_id = env["assets"]["Serveur legacy"]["id"]
    pqc_id = env["assets"]["Serveur PQC"]["id"]
    # Critère : sur lab-legacy, RSA-2048 détecté vulnérable (et rattaché à l'actif).
    rsa = [
        c
        for c in inventory
        if c["target"] == "lab-legacy"
        and c["protocol"] == "tls"
        and c["usage"] == "signature"
        and c["algorithm"] == "RSA"
        and c["key_size"] == 2048
    ]
    assert len(rsa) == 1 and rsa[0]["quantum_vulnerable"] is True
    assert rsa[0]["pqc_status"] == "vulnerable" and rsa[0]["asset_id"] == legacy_id
    assert rsa[0]["certificate"]["subject"].endswith("CN=lab-legacy")
    # Critère : sur lab-pqc, échange de clés hybride.
    hybrid = [
        c
        for c in inventory
        if c["target"] == "lab-pqc" and c["usage"] == "key_exchange" and c["protocol"] == "tls"
    ]
    assert [(c["algorithm"], c["pqc_status"]) for c in hybrid] == [("X25519MLKEM768", "hybrid")]
    assert hybrid[0]["asset_id"] == pqc_id and hybrid[0]["nist_quantum_level"] == 3

    by_asset = _inventory(client, env, f"?asset_id={pqc_id}&quantum_vulnerable=true")
    assert {c["algorithm"] for c in by_asset} == {
        "ECDSA",
        "Ed25519",
    }  # signatures encore classiques

    # Les constats sont aussi des observations (provenance) rattachées aux actifs.
    observations = client.get(
        f"/api/v1/observations?type=crypto&asset_id={legacy_id}", headers=env["analyst"]
    ).json()
    assert observations and all(o["source_tool"] in ("sslyze", "ssh-audit") for o in observations)
    assert any(o["severity"] == "high" for o in observations)


def test_rescan_is_idempotent(client: TestClient, env: dict, labs: FakeLabs) -> None:
    _scan(client, env, LAB_TARGETS)
    before = len(_inventory(client, env))
    task = _scan(client, env, LAB_TARGETS)
    assert task["result"]["observations_created"] == 0
    assert task["result"]["inventory"]["created"] == 0
    assert len(_inventory(client, env)) == before


def test_migration_retires_rsa_and_resolves_observations(
    client: TestClient, env: dict, labs: FakeLabs
) -> None:
    targets = [{"host": "lab-legacy", "protocol": "tls"}]
    _scan(client, env, targets)
    labs.mode["lab-legacy"] = "lab-pqc"  # le serveur a migré vers TLS hybride
    task = _scan(client, env, targets)
    assert task["result"]["inventory"]["retired"] > 0

    current = [c for c in _inventory(client, env) if c["target"] == "lab-legacy"]
    assert not any(c["algorithm"] == "RSA" for c in current)
    assert any(c["algorithm"] == "X25519MLKEM768" for c in current)
    retired = [
        c
        for c in _inventory(client, env, "?include_retired=true")
        if c["target"] == "lab-legacy" and c["algorithm"] == "RSA" and c["usage"] == "signature"
    ]
    assert retired and retired[0]["retired_at"] is not None
    obs = client.get(f"/api/v1/observations/{retired[0]['observation_id']}", headers=env["analyst"])
    assert obs.json()["status"] == "resolved"


def test_default_targets_and_unreachable(client: TestClient, env: dict, labs: FakeLabs) -> None:
    client.post(
        "/api/v1/assets",
        headers=env["analyst"],
        json={"name": "Absent", "type": "it", "hostname": "lab-absent"},
    )
    task = _scan(client, env, None)  # tous les actifs du périmètre, TLS 443 et SSH 22
    assert task["status"] == "success"
    hosts = {(t["host"], t["protocol"]) for t in task["result"]["targets"]}
    assert ("lab-absent", "tls") in hosts and ("10.0.2.20", "ssh") in hosts
    errors = [t for t in task["result"]["targets"] if t["status"] == "erreur"]
    assert {t["host"] for t in errors} == {"lab-absent", "10.0.2.20"}
    assert "injoignable" in errors[0]["error"]
    assert any(c["target"] == "lab-pqc" for c in _inventory(client, env))


def test_out_of_scope_target_refused(client: TestClient, env: dict, labs: FakeLabs) -> None:
    body = {"scope_id": env["scope"]["id"], "targets": [{"host": "8.8.8.8", "protocol": "tls"}]}
    response = client.post("/api/v1/crypto/scan", headers=env["analyst"], json=body)
    assert response.status_code == 422
    assert labs.calls == []  # aucun paquet envoyé
    bad = {
        "scope_id": env["scope"]["id"],
        "targets": [{"host": "lab-pqc;rm -rf /", "protocol": "ssh"}],
    }
    assert client.post("/api/v1/crypto/scan", headers=env["analyst"], json=bad).status_code == 422


def test_uncertain_match_then_confirmation_links_inventory(
    client: TestClient, env: dict, labs: FakeLabs
) -> None:
    _scan(client, env, [{"host": "10.0.2.21", "protocol": "tls"}])  # même /24 que Serveur DPI
    items = [c for c in _inventory(client, env) if c["target"] == "10.0.2.21"]
    assert items and all(c["asset_id"] is None for c in items)
    dpi = env["assets"]["Serveur DPI"]["id"]
    obs_id = items[0]["observation_id"]
    client.post(
        f"/api/v1/observations/{obs_id}/match",
        headers=env["analyst"],
        json={"asset_id": dpi, "decision": "confirm"},
    )
    linked = [c for c in _inventory(client, env) if c["observation_id"] == obs_id]
    assert linked[0]["asset_id"] == dpi


def test_cbom_is_valid_cyclonedx_1_6(client: TestClient, env: dict, labs: FakeLabs) -> None:
    _scan(client, env, LAB_TARGETS)
    response = client.get("/api/v1/crypto/cbom", headers=env["analyst"])
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.cyclonedx+json")
    bom = response.json()
    errors = JsonStrictValidator(SchemaVersion.V1_6).validate_str(json.dumps(bom))
    assert errors is None, errors

    assert (bom["bomFormat"], bom["specVersion"]) == ("CycloneDX", "1.6")
    crypto = [c for c in bom["components"] if c["type"] == "cryptographic-asset"]
    kinds = {c["cryptoProperties"]["assetType"] for c in crypto}
    assert kinds == {"algorithm", "protocol", "certificate"}
    hybrid = [c for c in crypto if c["name"] == "X25519MLKEM768"]
    assert hybrid[0]["cryptoProperties"]["algorithmProperties"]["nistQuantumSecurityLevel"] == 3
    assert {"name": "qairos:pqc_status", "value": "hybrid"} in hybrid[0]["properties"]
    legacy_ref = f"asset:{env['assets']['Serveur legacy']['id']}"
    deps = {d["ref"]: d["dependsOn"] for d in bom["dependencies"]}
    assert legacy_ref in deps and len(deps[legacy_ref]) > 5

    pqc_id = env["assets"]["Serveur PQC"]["id"]
    single = client.get(f"/api/v1/crypto/cbom?asset_id={pqc_id}", headers=env["analyst"]).json()
    assert JsonStrictValidator(SchemaVersion.V1_6).validate_str(json.dumps(single)) is None
    assert {c["name"] for c in single["components"] if c["type"] != "cryptographic-asset"} == {
        "Serveur PQC"
    }


def test_code_scan_endpoint(client: TestClient, env: dict) -> None:
    asset = client.post(
        "/api/v1/assets", headers=env["analyst"], json={"name": "Portail patient", "type": "app"}
    ).json()
    source = b"key = rsa.generate_private_key(public_exponent=65537, key_size=2048)\n"
    response = client.post(
        f"/api/v1/crypto/code-scan?asset_id={asset['id']}",
        headers=env["analyst"],
        files={"file": ("crypto.py", source, "text/x-python")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["quantum_vulnerable"] == 1
    items = _inventory(client, env, f"?asset_id={asset['id']}&protocol=code")
    assert [(c["algorithm"], c["key_size"], c["asset_id"]) for c in items] == [
        ("RSA", 2048, asset["id"])
    ]
    assert items[0]["details"]["occurrences"] == [{"file": "crypto.py", "line": 1}]
    bad = client.post(
        f"/api/v1/crypto/code-scan?asset_id={asset['id']}",
        headers=env["analyst"],
        files={"file": ("x.zip", b"pas une archive", "application/zip")},
    )
    assert bad.status_code == 422


def test_flow_crypto_link(client: TestClient, env: dict, labs: FakeLabs, org_b, login) -> None:
    _scan(client, env, [{"host": "lab-pqc", "protocol": "tls"}])
    hybrid = next(c for c in _inventory(client, env) if c["algorithm"] == "X25519MLKEM768")
    a = env["assets"]
    flow = client.post(
        "/api/v1/flows",
        headers=env["analyst"],
        json={
            "source_asset_id": a["Serveur DPI"]["id"],
            "target_asset_id": a["Serveur PQC"]["id"],
            "protocol": "https",
            "port": 443,
            "crypto_asset_id": hybrid["id"],
        },
    )
    assert flow.status_code == 201 and flow.json()["crypto_asset_id"] == hybrid["id"]
    # Un élément cryptographique d'une autre organisation est introuvable.
    headers_b = login(org_b.users[Role.ANALYST])
    b1 = client.post("/api/v1/assets", headers=headers_b, json={"name": "B1", "type": "it"}).json()
    b2 = client.post("/api/v1/assets", headers=headers_b, json={"name": "B2", "type": "it"}).json()
    response = client.post(
        "/api/v1/flows",
        headers=headers_b,
        json={
            "source_asset_id": b1["id"],
            "target_asset_id": b2["id"],
            "protocol": "https",
            "crypto_asset_id": hybrid["id"],
        },
    )
    assert response.status_code == 404


def test_roles_and_isolation(
    client: TestClient,
    env: dict,
    labs: FakeLabs,
    org_a: OrgFixture,
    org_b: OrgFixture,
    login: Login,
) -> None:
    auditor = login(org_a.users[Role.AUDITOR])
    body = {"scope_id": env["scope"]["id"], "targets": LAB_TARGETS}
    assert client.post("/api/v1/crypto/scan", headers=auditor, json=body).status_code == 403
    task = _scan(client, env, LAB_TARGETS)
    assert client.get("/api/v1/crypto/assets", headers=auditor).status_code == 200
    assert client.get("/api/v1/crypto/cbom", headers=auditor).status_code == 200

    headers_b = login(org_b.users[Role.ADMIN])
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=headers_b).status_code == 404
    assert client.get("/api/v1/crypto/assets", headers=headers_b).json() == []
    cbom_b = client.get("/api/v1/crypto/cbom", headers=headers_b).json()
    assert cbom_b["components"] == []
    asset_a = env["assets"]["Serveur legacy"]["id"]
    assert (
        client.get(f"/api/v1/crypto/cbom?asset_id={asset_a}", headers=headers_b).status_code == 404
    )
    other_scope = {"scope_id": env["scope"]["id"], "targets": LAB_TARGETS}
    assert (
        client.post("/api/v1/crypto/scan", headers=headers_b, json=other_scope).status_code == 404
    )
