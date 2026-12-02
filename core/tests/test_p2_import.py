"""P2 — import CSV des actifs (tout-ou-rien)."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from app.models import Role, User
from tests.conftest import OrgFixture

Login = Callable[[User], dict[str, str]]

CSV_FR = """nom;type;hôte;ip;criticité;niveau_dgssi;exposé_internet;zone;services
VPN siège;network;vpn.chu-atlas.ma;10.0.1.10;4;4;oui;DMZ;Dossier patient
Serveur DPI;it;dpi01;10.0.2.20;4;4;non;;Dossier patient|Messagerie
Serveur mail;it;mx01;10.0.2.30;2;2;non;;Messagerie
"""


def _setup(client: TestClient, headers: dict[str, str]) -> None:
    client.post("/api/v1/zones", headers=headers, json={"name": "DMZ", "trust_level": 1})
    for name, years in (("Dossier patient", 25), ("Messagerie", 2)):
        client.post(
            "/api/v1/services",
            headers=headers,
            json={"name": name, "dgssi_level": 3, "confidentiality_years": years},
        )


def _upload(
    client: TestClient, headers: dict[str, str], content: str | bytes, query: str = ""
) -> object:
    data = content.encode("utf-8") if isinstance(content, str) else content
    return client.post(
        f"/api/v1/assets/import{query}",
        headers=headers,
        files={"file": ("actifs.csv", data, "text/csv")},
    )


def test_import_creates_assets_zone_and_links(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.ANALYST])
    _setup(client, headers)
    response = _upload(client, headers, CSV_FR)
    assert response.status_code == 200, response.text
    assert response.json() | {"errors": []} == {
        "created": 3,
        "updated": 0,
        "unchanged": 0,
        "errors": [],
        "dry_run": False,
    }
    assets = {a["name"]: a for a in client.get("/api/v1/assets", headers=headers).json()}
    assert assets["VPN siège"]["internet_exposed"] is True
    assert assets["VPN siège"]["zone_id"] is not None

    services = {s["name"]: s["id"] for s in client.get("/api/v1/services", headers=headers).json()}
    patient = client.get(f"/api/v1/services/{services['Dossier patient']}/assets", headers=headers)
    assert {a["name"] for a in patient.json()} == {"VPN siège", "Serveur DPI"}


def test_reimport_updates_only_changes(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    _setup(client, headers)
    _upload(client, headers, CSV_FR)
    changed = CSV_FR.replace("mx01;10.0.2.30;2", "mx01;10.0.2.31;3")
    report = _upload(client, headers, changed).json()
    assert (report["created"], report["updated"], report["unchanged"]) == (0, 1, 2)

    mail = next(
        a
        for a in client.get("/api/v1/assets", headers=headers).json()
        if a["name"] == "Serveur mail"
    )
    history = client.get(f"/api/v1/assets/{mail['id']}/history", headers=headers).json()
    assert history[-1]["diff"]["ip"] == {"before": "10.0.2.30", "after": "10.0.2.31"}


def test_invalid_rows_reject_whole_file(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.ANALYST])
    _setup(client, headers)
    bad = CSV_FR + "Routeur;routeur;r1;300.1.1.1;9;1;peut-être;Inconnue;Paie\n"
    response = _upload(client, headers, bad)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["message"].startswith("Import refusé : 1 ligne(s) invalide(s)")
    errors = detail["errors"][0]
    assert errors["line"] == 5
    joined = " | ".join(errors["errors"])
    for expected in ("zone : « Inconnue » inconnue", "« Paie » inconnu", "adresse IP invalide"):
        assert expected in joined
    assert client.get("/api/v1/assets", headers=headers).json() == []  # rien d'enregistré


def test_duplicate_in_file_and_bad_header(
    client: TestClient, org_a: OrgFixture, login: Login
) -> None:
    headers = login(org_a.users[Role.ANALYST])
    dup = "name,type\nA,it\nA,it\n"
    assert _upload(client, headers, dup).status_code == 422
    unknown = "name,type,couleur\nA,it,bleu\n"
    detail = _upload(client, headers, unknown).json()["detail"]
    assert "colonnes inconnues : couleur" in detail["errors"][0]["errors"][0]
    assert _upload(client, headers, "type\nit\n").status_code == 422
    assert _upload(client, headers, "").status_code == 422


def test_dry_run_stores_nothing(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    _setup(client, headers)
    report = _upload(client, headers, CSV_FR, "?dry_run=true").json()
    assert report["created"] == 3 and report["dry_run"] is True
    assert client.get("/api/v1/assets", headers=headers).json() == []


def test_excel_cp1252_and_comma(client: TestClient, org_a: OrgFixture, login: Login) -> None:
    headers = login(org_a.users[Role.ANALYST])
    content = "nom,type,propriétaire\nPoste accueil,it,Équipe réception\n".encode("cp1252")
    assert _upload(client, headers, content).status_code == 200
    asset = client.get("/api/v1/assets", headers=headers).json()[0]
    assert asset["owner"] == "Équipe réception"


def test_import_roles_and_isolation(
    client: TestClient, org_a: OrgFixture, org_b: OrgFixture, login: Login
) -> None:
    assert _upload(client, login(org_a.users[Role.AUDITOR]), CSV_FR).status_code == 403
    _setup(client, login(org_b.users[Role.ANALYST]))  # zone et services de B
    response = _upload(client, login(org_a.users[Role.ANALYST]), CSV_FR)
    assert response.status_code == 422  # A ne voit pas la zone ni les services de B
