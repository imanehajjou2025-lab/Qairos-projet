"""P2 — dépendances, flux et /graph."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from app.models import Role, User
from tests.conftest import OrgFixture

Login = Callable[[User], dict[str, str]]


def _post(client: TestClient, url: str, headers: dict[str, str], body: dict) -> dict:
    response = client.post(url, headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _asset(client: TestClient, headers: dict[str, str], name: str, **extra: object) -> dict:
    return _post(client, "/api/v1/assets", headers, {"name": name, "type": "it", **extra})


def _dep(client: TestClient, headers: dict[str, str], source: dict, target: dict) -> dict:
    return _post(
        client,
        "/api/v1/dependencies",
        headers,
        {"source_asset_id": source["id"], "target_asset_id": target["id"]},
    )


def test_dependencies(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    app_ = _asset(client, headers, "Application DPI", type="app")
    srv = _asset(client, headers, "Serveur DPI")
    dep = _dep(client, headers, app_, srv)
    assert dep["kind"] == "depends_on"

    body = {"source_asset_id": app_["id"], "target_asset_id": srv["id"]}
    assert client.post("/api/v1/dependencies", headers=headers, json=body).status_code == 409
    self_dep = {"source_asset_id": app_["id"], "target_asset_id": app_["id"]}
    assert client.post("/api/v1/dependencies", headers=headers, json=self_dep).status_code == 422

    listed = client.get(f"/api/v1/dependencies?asset_id={srv['id']}", headers=headers).json()
    assert [d["id"] for d in listed] == [dep["id"]]
    assert client.delete(f"/api/v1/dependencies/{dep['id']}", headers=headers).status_code == 204


def test_dependency_isolation_and_roles(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.ANALYST])
    a1 = _asset(client, headers, "A1")
    b1 = _asset(client, login(org_b.users[Role.ANALYST]), "B1")
    body = {"source_asset_id": a1["id"], "target_asset_id": b1["id"]}
    assert client.post("/api/v1/dependencies", headers=headers, json=body).status_code == 404

    a2 = _asset(client, headers, "A2")
    auditor = login(org_a.users[Role.AUDITOR])
    ok_body = {"source_asset_id": a1["id"], "target_asset_id": a2["id"]}
    assert client.post("/api/v1/dependencies", headers=auditor, json=ok_body).status_code == 403
    dep = _dep(client, headers, a1, a2)
    other = login(org_b.users[Role.ADMIN])
    assert client.delete(f"/api/v1/dependencies/{dep['id']}", headers=other).status_code == 404
    assert client.get("/api/v1/dependencies", headers=other).json() == []


def test_flows(client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    vpn = _asset(client, headers, "VPN", type="network")
    srv = _asset(client, headers, "Serveur DPI")
    service = _post(
        client,
        "/api/v1/services",
        headers,
        {"name": "Dossier patient", "dgssi_level": 4, "confidentiality_years": 25},
    )
    flow = _post(
        client,
        "/api/v1/flows",
        headers,
        {
            "source_asset_id": vpn["id"],
            "target_asset_id": srv["id"],
            "protocol": "HTTPS",
            "port": 443,
            "service_id": service["id"],
        },
    )
    assert flow["protocol"] == "https"
    url = f"/api/v1/flows/{flow['id']}"
    assert client.patch(url, headers=headers, json={"port": 8443}).json()["port"] == 8443
    assert client.patch(url, headers=headers, json={"port": 70000}).status_code == 422
    assert client.patch(url, headers=headers, json={"protocol": None}).status_code == 422
    by_service = client.get(f"/api/v1/flows?service_id={service['id']}", headers=headers).json()
    assert [f["id"] for f in by_service] == [flow["id"]]

    headers_b = login(org_b.users[Role.ADMIN])
    assert client.get(url, headers=headers_b).status_code == 404
    assert client.patch(url, headers=headers_b, json={"port": 1}).status_code == 404
    assert client.delete(url, headers=headers_b).status_code == 404
    assert client.delete(url, headers=headers).status_code == 204


def _demo_map(client: TestClient, headers: dict[str, str]) -> dict[str, dict]:
    """Dossier patient ← App DPI → Serveur DPI ⇄ Base DPI (cycle) ; Messagerie à part."""
    zone = _post(client, "/api/v1/zones", headers, {"name": "LAN santé", "trust_level": 3})
    patient = _post(
        client,
        "/api/v1/services",
        headers,
        {"name": "Dossier patient", "dgssi_level": 4, "confidentiality_years": 25},
    )
    mail = _post(
        client,
        "/api/v1/services",
        headers,
        {"name": "Messagerie", "dgssi_level": 2, "confidentiality_years": 2},
    )
    app_ = _asset(client, headers, "App DPI", type="app", zone_id=zone["id"])
    srv = _asset(client, headers, "Serveur DPI", zone_id=zone["id"])
    db_ = _asset(client, headers, "Base DPI")
    vpn = _asset(client, headers, "VPN", type="network", internet_exposed=True)
    mx = _asset(client, headers, "Serveur mail")
    old = _asset(client, headers, "Ancien serveur")
    for service, asset in ((patient, app_), (mail, mx)):
        client.post(
            f"/api/v1/services/{service['id']}/assets",
            headers=headers,
            json={"asset_id": asset["id"]},
        )
    _dep(client, headers, app_, srv)
    _dep(client, headers, srv, db_)
    _dep(client, headers, db_, srv)  # cycle
    _dep(client, headers, mx, old)
    _post(
        client,
        "/api/v1/flows",
        headers,
        {
            "source_asset_id": vpn["id"],
            "target_asset_id": app_["id"],
            "protocol": "https",
            "port": 443,
            "service_id": patient["id"],
        },
    )
    client.delete(f"/api/v1/assets/{old['id']}", headers=headers)  # archivé
    return {
        "zone": zone,
        "patient": patient,
        "mail": mail,
        "app": app_,
        "srv": srv,
        "db": db_,
        "vpn": vpn,
        "mx": mx,
        "old": old,
    }


def test_full_graph(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    m = _demo_map(client, headers)
    graph = client.get("/api/v1/graph", headers=login(org_a.users[Role.EXECUTIVE])).json()

    kinds = {}
    for node in graph["nodes"]:
        kinds.setdefault(node["kind"], set()).add(node["label"])
    assert kinds["zone"] == {"LAN santé"}
    assert kinds["service"] == {"Dossier patient", "Messagerie"}
    assert kinds["asset"] == {"App DPI", "Serveur DPI", "Base DPI", "VPN", "Serveur mail"}

    ids = {n["id"] for n in graph["nodes"]}
    for edge in graph["edges"]:
        assert edge["source"] in ids and edge["target"] in ids, edge
    edge_kinds = [e["kind"] for e in graph["edges"]]
    assert edge_kinds.count("supports") == 2
    assert edge_kinds.count("dependency") == 3  # la dépendance vers l'actif archivé disparaît
    assert edge_kinds.count("flow") == 1

    vpn = next(n for n in graph["nodes"] if n["id"] == m["vpn"]["id"])
    assert vpn["data"]["internet_exposed"] is True
    assert vpn["data"]["quantum"] == "unknown"
    app_node = next(n for n in graph["nodes"] if n["id"] == m["app"]["id"])
    assert app_node["data"]["zone_id"] == m["zone"]["id"]


def test_graph_filtered_by_service(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.RSSI])
    m = _demo_map(client, headers)
    graph = client.get(f"/api/v1/graph?service_id={m['patient']['id']}", headers=headers).json()
    labels = {n["label"] for n in graph["nodes"]}
    # App DPI (lié) + Serveur et Base (dépendances transitives, cycle géré) + VPN (flux du service).
    assert labels == {"Dossier patient", "LAN santé", "App DPI", "Serveur DPI", "Base DPI", "VPN"}
    assert "Serveur mail" not in labels


def test_graph_isolation(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    m = _demo_map(client, login(org_a.users[Role.ANALYST]))
    headers_b = login(org_b.users[Role.RSSI])
    assert client.get("/api/v1/graph", headers=headers_b).json() == {"nodes": [], "edges": []}
    url = f"/api/v1/graph?service_id={m['patient']['id']}"
    assert client.get(url, headers=headers_b).status_code == 404
