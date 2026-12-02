"""P4 — périmètres, ingestion, déduplication, provenance, rattachement, file incertaine."""

import copy
import json
from collections.abc import Callable
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from app.models import Role, User
from app.schemas.collect import ObservationIn
from tests.conftest import OrgFixture

Login = Callable[[User], dict[str, str]]
CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"

SCOPE = {
    "name": "Périmètre CHU",
    "targets": ["10.0.0.0/16", "*.chu-atlas.ma", "196.200.1.10"],
    "exclusions": ["10.0.9.0/24"],
}


def _obs(target: str, identifier: str = "CVE-2024-6387", **extra: object) -> dict:
    return {
        "source_tool": "openvas",
        "connector_version": "test 1.0",
        "type": "vulnerability",
        "target": target,
        "port": 22,
        "identifier": identifier,
        "title": "OpenSSH regreSSHion",
        "severity": "critical",
        **extra,
    }


@pytest.fixture
def env(client: TestClient, org_a: OrgFixture, login: Login) -> dict:
    admin = login(org_a.users[Role.ADMIN])
    analyst = login(org_a.users[Role.ANALYST])
    scope = client.post("/api/v1/scopes", headers=admin, json=SCOPE).json()
    assets = {}
    for body in (
        {
            "name": "Serveur DPI",
            "type": "it",
            "ip": "10.0.2.20",
            "hostname": "dpi01",
            "fqdn": "dpi01.chu-atlas.ma",
        },
        {"name": "VPN", "type": "network", "ip": "196.200.1.10", "fqdn": "vpn.chu-atlas.ma"},
        {"name": "Poste", "type": "it", "ip": "10.0.3.5"},
    ):
        assets[body["name"]] = client.post("/api/v1/assets", headers=analyst, json=body).json()
    return {"admin": admin, "analyst": analyst, "scope": scope, "assets": assets}


def _ingest(client: TestClient, env: dict, *items: dict, headers: dict | None = None):
    return client.post(
        "/api/v1/observations",
        headers=headers or env["analyst"],
        json={"scope_id": env["scope"]["id"], "observations": list(items)},
    )


# --- Contrat ---------------------------------------------------------------------


def test_contract_example_is_valid_and_accepted(client: TestClient, env: dict) -> None:
    schema = json.loads((CONTRACTS / "observation.schema.json").read_text(encoding="utf-8"))
    example = json.loads(
        (CONTRACTS / "examples" / "observations.openvas.json").read_text(encoding="utf-8")
    )
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(example, schema, format_checker=jsonschema.FormatChecker())

    body = copy.deepcopy(example)
    body["scope_id"] = env["scope"]["id"]
    response = client.post("/api/v1/observations", headers=env["analyst"], json=body)
    assert response.status_code == 200, response.text
    assert response.json()["created"] == 2


def test_contract_and_model_have_same_fields() -> None:
    schema = json.loads((CONTRACTS / "observation.schema.json").read_text(encoding="utf-8"))
    item = schema["$defs"]["observation"]
    assert set(item["properties"]) == set(ObservationIn.model_fields)
    required = {name for name, f in ObservationIn.model_fields.items() if f.is_required()}
    assert set(item["required"]) == required


# --- Déduplication et provenance -------------------------------------------------


def test_duplicate_is_not_created_and_provenance_is_kept(client: TestClient, env: dict) -> None:
    first = _ingest(
        client, env, _obs("10.0.2.20", observed_at="2026-12-01T10:00:00Z", raw_ref="scan-1.xml")
    ).json()
    assert (first["created"], first["updated"]) == (1, 0)
    second = _ingest(
        client,
        env,
        _obs(
            "10.0.2.20",
            observed_at="2026-12-02T10:00:00Z",
            raw_ref="scan-2.xml",
            severity="high",
            sha256="a" * 64,
        ),
    ).json()
    assert (second["created"], second["updated"]) == (0, 1)
    assert second["items"][0]["id"] == first["items"][0]["id"]
    assert second["items"][0]["dedup_key"] == first["items"][0]["dedup_key"]

    listed = client.get("/api/v1/observations", headers=env["analyst"]).json()
    assert len(listed) == 1
    detail = client.get(f"/api/v1/observations/{listed[0]['id']}", headers=env["analyst"]).json()
    assert detail["first_seen"].startswith("2026-12-01T10:00")
    assert detail["last_seen"].startswith("2026-12-02T10:00")
    assert detail["severity"] == "high" and detail["raw_ref"] == "scan-2.xml"
    assert [s["raw_ref"] for s in detail["sightings"]] == ["scan-1.xml", "scan-2.xml"]
    assert detail["sightings"][1]["sha256"] == "a" * 64


def test_older_observation_does_not_overwrite_current_state(client: TestClient, env: dict) -> None:
    _ingest(client, env, _obs("10.0.2.20", observed_at="2026-12-02T10:00:00Z", severity="high"))
    _ingest(client, env, _obs("10.0.2.20", observed_at="2026-11-20T10:00:00Z", severity="low"))
    detail = client.get("/api/v1/observations", headers=env["analyst"]).json()[0]
    assert detail["severity"] == "high"
    assert detail["first_seen"].startswith("2026-11-20")
    assert detail["last_seen"].startswith("2026-12-02")


def test_duplicates_inside_one_batch_and_distinct_keys(client: TestClient, env: dict) -> None:
    result = _ingest(
        client,
        env,
        _obs("10.0.2.20"),
        _obs("10.0.2.20"),
        _obs("10.0.2.20", port=443),  # autre port → autre constatation
        _obs("10.0.2.20", identifier="cve-2024-6387"),  # casse de l'identifiant ignorée
    ).json()
    assert (result["created"], result["updated"]) == (2, 2)


def test_resolved_observation_reopens_when_seen_again(client: TestClient, env: dict) -> None:
    obs_id = _ingest(client, env, _obs("10.0.2.20")).json()["items"][0]["id"]
    client.patch(
        f"/api/v1/observations/{obs_id}", headers=env["analyst"], json={"status": "resolved"}
    )
    _ingest(client, env, _obs("10.0.2.20"))
    detail = client.get(f"/api/v1/observations/{obs_id}", headers=env["analyst"]).json()
    assert detail["status"] == "open"


# --- Rattachement ---------------------------------------------------------------


def _matches(result: dict, index: int) -> list[tuple[str, str]]:
    return [(m["asset_name"], m["match_type"]) for m in result["items"][index]["matches"]]


def test_matching_confirmed_uncertain_none(client: TestClient, env: dict) -> None:
    result = _ingest(
        client,
        env,
        _obs("10.0.2.20"),
        _obs("dpi01.chu-atlas.ma", identifier="X1"),
        _obs("10.0.2.99", identifier="X2"),
        _obs("www.vpn.chu-atlas.ma", identifier="X3", type="exposure"),
        _obs("10.0.5.5", identifier="X4"),
    ).json()
    assert _matches(result, 0) == [("Serveur DPI", "confirmed")]
    assert _matches(result, 1) == [("Serveur DPI", "confirmed")]
    assert _matches(result, 2) == [("Serveur DPI", "uncertain")]
    assert _matches(result, 3) == [("VPN", "uncertain")]
    assert _matches(result, 4) == []
    assert "même réseau /24" in result["items"][2]["matches"][0]["reason"]

    headers = env["analyst"]
    unmatched = client.get("/api/v1/observations?unmatched=true", headers=headers).json()
    assert {o["target"] for o in unmatched} == {"10.0.2.99", "www.vpn.chu-atlas.ma", "10.0.5.5"}
    dpi = env["assets"]["Serveur DPI"]["id"]
    on_dpi = client.get(f"/api/v1/observations?asset_id={dpi}", headers=headers).json()
    assert {o["target"] for o in on_dpi} == {"10.0.2.20", "dpi01.chu-atlas.ma"}


def test_uncertain_queue_and_decisions(client: TestClient, env: dict, org_a: OrgFixture) -> None:
    result = _ingest(
        client,
        env,
        _obs("10.0.2.99", identifier="X2"),
        _obs("www.vpn.chu-atlas.ma", identifier="X3", severity="low"),
    ).json()
    headers = env["analyst"]
    queue = client.get("/api/v1/observations/uncertain", headers=headers).json()
    assert [o["target"] for o in queue] == ["10.0.2.99", "www.vpn.chu-atlas.ma"]  # gravité

    first, second = (item["id"] for item in result["items"])
    dpi = env["assets"]["Serveur DPI"]["id"]
    confirmed = client.post(
        f"/api/v1/observations/{first}/match",
        headers=headers,
        json={"asset_id": dpi, "decision": "confirm"},
    ).json()
    assert confirmed["matches"][0]["match_type"] == "confirmed"
    assert confirmed["matches"][0]["decided_by"] == str(org_a.users[Role.ANALYST].id)

    vpn = env["assets"]["VPN"]["id"]
    rejected = client.post(
        f"/api/v1/observations/{second}/match",
        headers=headers,
        json={"asset_id": vpn, "decision": "reject", "reason": "Autre serveur"},
    ).json()
    assert rejected["matches"][0]["match_type"] == "rejected"
    assert client.get("/api/v1/observations/uncertain", headers=headers).json() == []

    # Nouvelle réception : la décision humaine n'est pas écrasée.
    again = _ingest(
        client, env, _obs("www.vpn.chu-atlas.ma", identifier="X3", severity="low")
    ).json()
    assert _matches(again, 0) == [("VPN", "rejected")]


def test_new_asset_gets_matched_on_next_ingestion(client: TestClient, env: dict) -> None:
    _ingest(client, env, _obs("10.0.5.5", identifier="X4"))
    client.post(
        "/api/v1/assets",
        headers=env["analyst"],
        json={"name": "Imprimante", "type": "iot", "ip": "10.0.5.5"},
    )
    result = _ingest(client, env, _obs("10.0.5.5", identifier="X4")).json()
    assert _matches(result, 0) == [("Imprimante", "confirmed")]


# --- Périmètre -------------------------------------------------------------------


def test_out_of_scope_batch_is_rejected_entirely(client: TestClient, env: dict) -> None:
    response = _ingest(
        client, env, _obs("10.0.2.20"), _obs("8.8.8.8"), _obs("10.0.9.4", identifier="Y")
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["message"].startswith("Lot refusé : 2 cible(s) hors du périmètre")
    assert [(r["index"], r["reason"][:5]) for r in detail["rejected"]] == [
        (1, "hors "),
        (2, "exclu"),
    ]
    assert client.get("/api/v1/observations", headers=env["analyst"]).json() == []


def test_inactive_scope_and_check_endpoint(client: TestClient, env: dict) -> None:
    url = f"/api/v1/scopes/{env['scope']['id']}"
    check = client.post(f"{url}/check", headers=env["analyst"], json={"target": "VPN.chu-atlas.ma"})
    assert check.json() == {
        "target": "vpn.chu-atlas.ma",
        "allowed": True,
        "reason": "incluse par « *.chu-atlas.ma »",
    }
    client.patch(url, headers=env["admin"], json={"active": False})
    assert _ingest(client, env, _obs("10.0.2.20")).status_code == 422
    check = client.post(f"{url}/check", headers=env["analyst"], json={"target": "10.0.2.20"})
    assert check.json()["allowed"] is False


def test_scope_validation_and_admin_only(client: TestClient, env: dict, org_a, login) -> None:
    bad = {**SCOPE, "name": "Mauvais", "targets": ["10.0.0.0/99"]}
    response = client.post("/api/v1/scopes", headers=env["admin"], json=bad)
    assert response.status_code == 422
    assert "réseau CIDR invalide" in response.json()["erreurs"][0]["message"]
    rssi = login(org_a.users[Role.RSSI])
    assert client.post("/api/v1/scopes", headers=rssi, json=SCOPE).status_code == 403
    assert client.get("/api/v1/scopes", headers=rssi).status_code == 200
    assert client.post("/api/v1/scopes", headers=env["admin"], json=SCOPE).status_code == 409


# --- Validation, rôles, cloisonnement --------------------------------------------


@pytest.mark.parametrize(
    "override",
    [
        {"target": "https://vpn.chu-atlas.ma"},
        {"sha256": "pas-une-empreinte"},
        {"severity": "grave"},
        {"champ_inconnu": 1},
    ],
)
def test_invalid_items_rejected(client: TestClient, env: dict, override: dict) -> None:
    assert _ingest(client, env, {**_obs("10.0.2.20"), **override}).status_code == 422


def test_roles(client: TestClient, env: dict, org_a: OrgFixture, login: Login) -> None:
    for role in (Role.AUDITOR, Role.EXECUTIVE):
        assert (
            _ingest(client, env, _obs("10.0.2.20"), headers=login(org_a.users[role])).status_code
            == 403
        )
    result = _ingest(client, env, _obs("10.0.2.99"), headers=env["admin"])
    assert result.status_code == 200  # l'admin peut lancer un import…
    obs_id = result.json()["items"][0]["id"]
    decision = {"asset_id": env["assets"]["Serveur DPI"]["id"], "decision": "confirm"}
    url = f"/api/v1/observations/{obs_id}/match"
    assert client.post(url, headers=env["admin"], json=decision).status_code == 403  # …pas décider
    assert client.post(url, headers=login(org_a.users[Role.RSSI]), json=decision).status_code == 200
    auditor = login(org_a.users[Role.AUDITOR])
    assert client.get("/api/v1/observations/uncertain", headers=auditor).status_code == 200


def test_isolation(client: TestClient, env: dict, org_b: OrgFixture, login: Login) -> None:
    obs_id = _ingest(client, env, _obs("10.0.2.20")).json()["items"][0]["id"]
    headers_b = login(org_b.users[Role.ANALYST])
    assert client.get("/api/v1/observations", headers=headers_b).json() == []
    assert client.get(f"/api/v1/observations/{obs_id}", headers=headers_b).status_code == 404
    assert client.get("/api/v1/scopes", headers=headers_b).json() == []
    # B ne peut pas utiliser le périmètre de A.
    body = {"scope_id": env["scope"]["id"], "observations": [_obs("10.0.2.20")]}
    assert client.post("/api/v1/observations", headers=headers_b, json=body).status_code == 404
    # A ne peut pas rattacher son observation à un actif de B.
    asset_b = client.post(
        "/api/v1/assets", headers=headers_b, json={"name": "B", "type": "it", "ip": "10.0.2.20"}
    ).json()
    response = client.post(
        f"/api/v1/observations/{obs_id}/match",
        headers=env["analyst"],
        json={"asset_id": asset_b["id"], "decision": "confirm"},
    )
    assert response.status_code == 404
    # L'actif de B (même IP) n'a pas été rattaché automatiquement à l'observation de A.
    again = _ingest(client, env, _obs("10.0.2.20")).json()
    assert _matches(again, 0) == [("Serveur DPI", "confirmed")]
