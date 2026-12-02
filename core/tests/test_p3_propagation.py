"""P3 — propagation de la durée de confidentialité X sur un jeu connu.

Jeu de test (« A → B » = A dépend de B) :

    Services : Dossier patient (25 ans) → App
               Messagerie (5 ans)       → Serveur mail, Serveur
               Archives (40 ans)        → Base
    Dépendances : App → Serveur → Base → Serveur (cycle) ; Serveur → Stockage
    Isolés : Orphelin, VPN, Sauvegarde

Valeurs attendues :
    App 25 · Serveur 40 (hérité de Base par le cycle) · Base 40 · Stockage 40
    Serveur mail 5 · Orphelin / VPN / Sauvegarde : aucune
    Flux VPN → App (sans service) 25 · Sauvegarde → Orphelin (service Archives) 40
    Orphelin → Sauvegarde (sans service) aucune
"""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Asset, AssetType, BusinessService, Dependency, Role, ServiceAsset, User
from app.services.propagation import asset_x_years
from tests.conftest import OrgFixture

Login = Callable[[User], dict[str, str]]

EXPECTED = {
    "App": 25,
    "Serveur": 40,
    "Base": 40,
    "Stockage": 40,
    "Serveur mail": 5,
    "Orphelin": None,
    "VPN": None,
    "Sauvegarde": None,
}


def _post(client: TestClient, url: str, headers: dict[str, str], body: dict) -> dict:
    response = client.post(url, headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _build(client: TestClient, headers: dict[str, str]) -> dict[str, dict]:
    ids: dict[str, dict] = {}
    for name, years in (("Dossier patient", 25), ("Messagerie", 5), ("Archives", 40)):
        ids[name] = _post(
            client,
            "/api/v1/services",
            headers,
            {"name": name, "dgssi_level": 3, "confidentiality_years": years},
        )
    for name in EXPECTED:
        ids[name] = _post(client, "/api/v1/assets", headers, {"name": name, "type": "it"})
    for service, asset in (
        ("Dossier patient", "App"),
        ("Messagerie", "Serveur mail"),
        ("Messagerie", "Serveur"),
        ("Archives", "Base"),
    ):
        _post(
            client,
            f"/api/v1/services/{ids[service]['id']}/assets",
            headers,
            {"asset_id": ids[asset]["id"]},
        )
    for source, target in (
        ("App", "Serveur"),
        ("Serveur", "Base"),
        ("Base", "Serveur"),
        ("Serveur", "Stockage"),
    ):
        _post(
            client,
            "/api/v1/dependencies",
            headers,
            {"source_asset_id": ids[source]["id"], "target_asset_id": ids[target]["id"]},
        )
    for key, source, target, service in (
        ("flow_vpn_app", "VPN", "App", None),
        ("flow_backup", "Sauvegarde", "Orphelin", "Archives"),
        ("flow_none", "Orphelin", "Sauvegarde", None),
    ):
        ids[key] = _post(
            client,
            "/api/v1/flows",
            headers,
            {
                "source_asset_id": ids[source]["id"],
                "target_asset_id": ids[target]["id"],
                "protocol": "https",
                "port": 443,
                "service_id": ids[service]["id"] if service else None,
            },
        )
    return ids


def _x_by_name(client: TestClient, headers: dict[str, str]) -> dict[str, int | None]:
    return {a["name"]: a["x_years"] for a in client.get("/api/v1/assets", headers=headers).json()}


def test_known_dataset_gives_expected_values(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.RSSI])
    ids = _build(client, headers)
    assert _x_by_name(client, headers) == EXPECTED

    # Même valeur dans la fiche de l'actif.
    detail = client.get(f"/api/v1/assets/{ids['Serveur']['id']}", headers=headers).json()
    assert detail["x_years"] == 40

    flows = {f["id"]: f["x_years"] for f in client.get("/api/v1/flows", headers=headers).json()}
    assert flows[ids["flow_vpn_app"]["id"]] == 25
    assert flows[ids["flow_backup"]["id"]] == 40
    assert flows[ids["flow_none"]["id"]] is None


def test_explanation_gives_services_and_shortest_paths(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.AUDITOR])
    ids = _build(client, login(org_a.users[Role.RSSI]))
    body = client.get(
        f"/api/v1/assets/{ids['Stockage']['id']}/confidentiality", headers=headers
    ).json()
    assert body["x_years"] == 40
    summary = [
        (c["service_name"], c["confidentiality_years"], c["direct"], [p["name"] for p in c["path"]])
        for c in body["contributions"]
    ]
    assert summary == [
        ("Archives", 40, False, ["Base", "Serveur", "Stockage"]),
        ("Dossier patient", 25, False, ["App", "Serveur", "Stockage"]),
        ("Messagerie", 5, False, ["Serveur", "Stockage"]),
    ]

    server = client.get(
        f"/api/v1/assets/{ids['Serveur']['id']}/confidentiality", headers=headers
    ).json()
    direct = {c["service_name"]: c["direct"] for c in server["contributions"]}
    assert direct == {"Archives": False, "Dossier patient": False, "Messagerie": True}

    orphan = client.get(
        f"/api/v1/assets/{ids['Orphelin']['id']}/confidentiality", headers=headers
    ).json()
    assert orphan == {"asset_id": ids["Orphelin"]["id"], "x_years": None, "contributions": []}


def test_change_of_service_duration_is_immediate(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.RSSI])
    ids = _build(client, headers)
    client.patch(
        f"/api/v1/services/{ids['Archives']['id']}",
        headers=headers,
        json={"confidentiality_years": 10},
    )
    x = _x_by_name(client, headers)
    assert (x["Serveur"], x["Base"], x["Stockage"], x["App"]) == (25, 25, 25, 25)


def test_archived_asset_breaks_propagation(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.RSSI])
    ids = _build(client, headers)
    client.delete(f"/api/v1/assets/{ids['Serveur']['id']}", headers=headers)
    x = _x_by_name(client, headers)
    assert x["App"] == 25
    assert x["Base"] == 40  # son propre service
    assert x["Stockage"] is None  # ne recevait que via Serveur
    archived = client.get(f"/api/v1/assets/{ids['Serveur']['id']}", headers=headers).json()
    assert archived["x_years"] is None


def test_unlinking_service_removes_inheritance(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.RSSI])
    ids = _build(client, headers)
    client.delete(
        f"/api/v1/services/{ids['Archives']['id']}/assets/{ids['Base']['id']}", headers=headers
    )
    x = _x_by_name(client, headers)
    assert (x["Serveur"], x["Base"], x["Stockage"]) == (25, 25, 25)


def test_graph_carries_x_years(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.EXECUTIVE])
    ids = _build(client, login(org_a.users[Role.RSSI]))
    graph = client.get("/api/v1/graph", headers=headers).json()
    nodes = {n["label"]: n["data"].get("x_years") for n in graph["nodes"] if n["kind"] == "asset"}
    assert nodes == EXPECTED
    edges = {e["id"]: e["data"]["x_years"] for e in graph["edges"] if e["kind"] == "flow"}
    assert edges[f"flow:{ids['flow_vpn_app']['id']}"] == 25


def test_isolation_between_orgs(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    headers_a = login(org_a.users[Role.RSSI])
    _build(client, headers_a)
    # Org B : mêmes noms, durées différentes.
    headers_b = login(org_b.users[Role.RSSI])
    service = _post(
        client,
        "/api/v1/services",
        headers_b,
        {"name": "Dossier patient", "dgssi_level": 4, "confidentiality_years": 99},
    )
    app_b = _post(client, "/api/v1/assets", headers_b, {"name": "App", "type": "it"})
    _post(client, f"/api/v1/services/{service['id']}/assets", headers_b, {"asset_id": app_b["id"]})

    assert _x_by_name(client, headers_a) == EXPECTED
    assert _x_by_name(client, headers_b) == {"App": 99}
    other = client.get(f"/api/v1/assets/{app_b['id']}/confidentiality", headers=headers_a)
    assert other.status_code == 404


def test_pure_cycle_and_long_chain_terminate(db: Session, org_a: OrgFixture) -> None:
    """Cycle A ⇄ B et chaîne de 300 actifs : la CTE termine et propage jusqu'au bout."""
    org_id = org_a.org.id
    service = BusinessService(org_id=org_id, name="S", dgssi_level=2, confidentiality_years=7)
    a = Asset(org_id=org_id, name="A", type=AssetType.IT)
    b = Asset(org_id=org_id, name="B", type=AssetType.IT)
    chain = [Asset(org_id=org_id, name=f"N{i:03}", type=AssetType.IT) for i in range(300)]
    db.add_all([service, a, b, *chain])
    db.flush()
    db.add(ServiceAsset(org_id=org_id, service_id=service.id, asset_id=a.id))
    db.add(Dependency(org_id=org_id, source_asset_id=a.id, target_asset_id=b.id, kind="d"))
    db.add(Dependency(org_id=org_id, source_asset_id=b.id, target_asset_id=a.id, kind="d"))
    db.add(Dependency(org_id=org_id, source_asset_id=b.id, target_asset_id=chain[0].id, kind="d"))
    for source, target in zip(chain, chain[1:], strict=False):
        db.add(
            Dependency(
                org_id=org_id, source_asset_id=source.id, target_asset_id=target.id, kind="d"
            )
        )
    db.commit()

    x = asset_x_years(db, org_id)
    assert x[a.id] == x[b.id] == 7
    assert x[chain[-1].id] == 7
    assert len(x) == 302
