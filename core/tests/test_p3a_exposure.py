"""Phase 3A — exposition, logiciels, candidats (shadow IT), chemins et simulation d'isolement."""

from app.models import Role

API = "/api/v1"


def _post_obs(client, h, scope, target, kind="exposure", port=443, ident="tcp/443", **norm):
    return client.post(
        f"{API}/observations",
        headers=h,
        json={
            "scope_id": scope,
            "observations": [
                {
                    "source_tool": "nmap",
                    "connector_version": "1",
                    "type": kind,
                    "target": target,
                    "port": port,
                    "identifier": ident,
                    "severity": "info",
                    "normalized": norm,
                }
            ],
        },
    )


def _env(client, org, login):
    admin, analyst = login(org.users[Role.ADMIN]), login(org.users[Role.ANALYST])
    scope = client.post(
        f"{API}/scopes", headers=admin, json={"name": "S1", "targets": ["10.0.0.0/24"]}
    ).json()["id"]
    mk = lambda **b: client.post(f"{API}/assets", headers=analyst, json=b).json()  # noqa: E731
    return analyst, scope, mk


def test_exposed_services_and_shadow_it_flow(client, org_a, login):
    h, scope, mk = _env(client, org_a, login)
    web = mk(name="WEB01", type="it", ip="10.0.0.5")
    _post_obs(
        client,
        h,
        scope,
        "10.0.0.5",
        service="https",
        product="nginx",
        version="1.18.0",
        protocol="tcp",
    )
    _post_obs(client, h, scope, "10.0.0.99", port=22, ident="tcp/22", service="ssh", protocol="tcp")
    svc = client.get(f"{API}/exposure/services", headers=h).json()
    by_target = {s["target"]: s for s in svc}
    assert by_target["10.0.0.5"]["declared"] and by_target["10.0.0.5"]["asset_id"] == web["id"]
    assert not by_target["10.0.0.99"]["declared"]
    cands = client.get(f"{API}/assets-candidates", headers=h).json()
    assert [c["target"] for c in cands] == ["10.0.0.99"] and cands[0]["target_kind"] == "ip"
    # Promotion : création de l'actif, le candidat disparaît.
    p = client.post(
        f"{API}/assets-candidates/promote",
        headers=h,
        json={"target": "10.0.0.99", "name": "Inconnu"},
    )
    assert p.status_code == 201, p.text
    assert p.json()["ip"] == "10.0.0.99"
    assert client.get(f"{API}/assets-candidates", headers=h).json() == []
    assert (
        client.post(
            f"{API}/assets-candidates/promote", headers=h, json={"target": "10.9.9.9", "name": "x"}
        ).status_code
        == 404
    )


def test_software_inventory_groups_and_keeps_sources(client, org_a, login):
    h, scope, mk = _env(client, org_a, login)
    mk(name="WEB01", type="it", ip="10.0.0.5")
    _post_obs(
        client,
        h,
        scope,
        "10.0.0.5",
        "software",
        443,
        "nginx",
        product="nginx",
        version="1.18.0",
        evidence="banner",
    )
    rows = client.get(f"{API}/software", headers=h).json()
    assert len(rows) == 1 and rows[0]["product"] == "nginx" and rows[0]["asset_name"] == "WEB01"


def test_executive_cannot_promote_candidates(client, org_a, login):
    h, scope, _ = _env(client, org_a, login)
    _post_obs(client, h, scope, "10.0.0.50")
    r = client.post(
        f"{API}/assets-candidates/promote",
        headers=login(org_a.users[Role.EXECUTIVE]),
        json={"target": "10.0.0.50", "name": "x"},
    )
    assert r.status_code == 403


def test_paths_and_what_if_on_known_graph(client, org_a, login):
    h, _, mk = _env(client, org_a, login)
    web, app, db_, dc = (mk(name=n, type="it") for n in ("WEB", "APP", "DB", "DC"))
    for s, t in ((web, app), (app, db_), (web, db_), (db_, dc)):
        r = client.post(
            f"{API}/dependencies",
            headers=h,
            json={"source_asset_id": s["id"], "target_asset_id": t["id"]},
        )
        assert r.status_code == 201, r.text
    svc = client.post(
        f"{API}/services",
        headers=h,
        json={"name": "Vente", "dgssi_level": 3, "confidentiality_years": 5},
    ).json()
    for linked in (web, db_):
        r = client.post(
            f"{API}/services/{svc['id']}/assets", headers=h, json={"asset_id": linked["id"]}
        )
        assert r.status_code == 201, r.text
    paths = client.get(
        f"{API}/graph/paths", headers=h, params={"source_id": web["id"], "target_id": dc["id"]}
    ).json()["paths"]
    assert sorted(len(p) for p in paths) == [3, 4]  # WEB>DB>DC ; WEB>APP>DB>DC
    assert [n["name"] for n in paths[0]] == ["WEB", "DB", "DC"]
    sim = client.post(f"{API}/graph/what-if", headers=h, json={"asset_ids": [db_["id"]]}).json()
    assert set(sim["impacted_assets"]) == {web["id"], app["id"]}
    assert sim["services"][0]["name"] == "Vente" and sim["services"][0]["fully_cut"] is False
    # Isoler le contrôleur impacte tout ce qui en dépend, jusqu'au service.
    sim2 = client.post(f"{API}/graph/what-if", headers=h, json={"asset_ids": [dc["id"]]}).json()
    assert len(sim2["impacted_assets"]) == 3


def test_exposure_views_are_isolated_between_orgs(client, org_a, org_b, login):
    ha, sa, _ = _env(client, org_a, login)
    hb, sb, mkb = _env(client, org_b, login)
    _post_obs(client, ha, sa, "10.0.0.7")
    assert client.get(f"{API}/exposure/services", headers=hb).json() == []
    assert client.get(f"{API}/assets-candidates", headers=hb).json() == []
    other = mkb(name="B1", type="it")
    mine = client.post(f"{API}/assets", headers=ha, json={"name": "A1", "type": "it"}).json()
    r = client.get(
        f"{API}/graph/paths", headers=ha, params={"source_id": mine["id"], "target_id": other["id"]}
    )
    assert r.status_code == 404
    assert (
        client.post(
            f"{API}/graph/what-if", headers=ha, json={"asset_ids": [other["id"]]}
        ).status_code
        == 404
    )
