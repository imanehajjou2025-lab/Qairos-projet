"""Dossiers d'étude : réservés à la consultante, chaque entreprise reste cloisonnée."""
import uuid

from app.models import Role, StudyDossier
from app.services import studies

API = "/api/v1"


def _consultant(db, org, login):
    user = org.users[Role.ADMIN]
    user = db.merge(user)
    user.is_consultant = True
    db.commit()
    return login(user)


def _open(client, home, study_id):
    r = client.post(f"{API}/studies/{study_id}/open", headers=home)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_only_a_consultant_manages_studies(client, org_a, login):
    admin = login(org_a.users[Role.ADMIN])
    assert client.get(f"{API}/studies", headers=admin).status_code == 403
    assert client.post(f"{API}/studies", headers=admin, json={"name": "X SA"}).status_code == 403
    assert client.get(f"{API}/studies/current", headers=admin).json() is None


def test_a_study_is_isolated_and_followed_from_real_data(client, org_a, org_b, login, db):
    home = _consultant(db, org_a, login)
    body = {"name": "Atlas Santé", "sector": "santé", "objective": "Migration PQC"}
    first = client.post(f"{API}/studies", headers=home, json=body).json()
    second = client.post(f"{API}/studies", headers=home, json={"name": "Atlas Santé"}).json()
    assert [s["count"] for s in first["steps"]] == [0] * 12

    inside = _open(client, home, first["id"])
    me = client.get(f"{API}/auth/me", headers=inside).json()
    assert me["organization"]["name"] == "Atlas Santé" and not me["is_consultant"]
    assert {"inventory.write", "risk.write", "users.manage"} <= set(me["permissions"])
    r = client.post(
        f"{API}/assets", headers=inside, json={"name": "SRV", "type": "it", "ip": "10.1.1.1"}
    )
    assert r.status_code == 201, r.text

    current = client.get(f"{API}/studies/current", headers=inside).json()
    assert {s["key"]: s["count"] for s in current["steps"]}["assets"] == 1
    # l'actif n'apparaît ni chez la consultante ni dans l'autre dossier
    assert client.get(f"{API}/assets", headers=home).json() == []
    other = _open(client, home, second["id"])
    assert client.get(f"{API}/assets", headers=other).json() == []
    assert client.get(f"{API}/assets/{r.json()['id']}", headers=other).status_code == 404


def test_another_consultant_cannot_see_or_open_the_study(client, org_a, org_b, login, db):
    mine = _consultant(db, org_a, login)
    study = client.post(f"{API}/studies", headers=mine, json={"name": "Secret SA"}).json()
    theirs = _consultant(db, org_b, login)
    assert client.get(f"{API}/studies", headers=theirs).json() == []
    assert client.post(f"{API}/studies/{study['id']}/open", headers=theirs).status_code == 404
    r = client.patch(f"{API}/studies/{study['id']}", headers=theirs, json={"status": "delivered"})
    assert r.status_code == 404


def test_platform_admin_manages_enterprises_which_manage_their_cases(client, org_a, login, db):
    boss = db.merge(org_a.users[Role.ADMIN])
    boss.is_consultant = boss.is_platform_admin = True
    db.commit()
    boss_h = login(boss)
    body = {
        "name": "Atlas SA",
        "admin_name": "Admin Atlas",
        "admin_email": "admin@atlas-sa.ma",
        "admin_password": "Mot-de-passe-Atlas-1",
    }
    created = client.post(f"{API}/platform/enterprises", headers=boss_h, json=body)
    assert created.status_code == 201, created.text
    again = client.post(f"{API}/platform/enterprises", headers=boss_h, json=body)
    assert again.status_code == 409

    r = client.post(
        f"{API}/auth/login",
        json={"email": body["admin_email"], "password": body["admin_password"]},
    )
    ent = {"Authorization": f"Bearer {r.json()['access_token']}"}
    # l'administrateur d'entreprise tient ses dossiers, mais ne voit pas les autres entreprises
    assert client.get(f"{API}/platform/enterprises", headers=ent).status_code == 403
    case = client.post(f"{API}/studies", headers=ent, json={"name": "Audit 2027"}).json()
    assert [s["name"] for s in client.get(f"{API}/studies", headers=ent).json()] == ["Audit 2027"]
    assert client.get(f"{API}/studies", headers=boss_h).json() == []
    assert client.post(f"{API}/studies/{case['id']}/open", headers=boss_h).status_code == 404

    listed = client.get(f"{API}/platform/enterprises", headers=boss_h).json()
    assert [(e["name"], e["admin"]["email"]) for e in listed] == [("Atlas SA", body["admin_email"])]
    assert [c["name"] for c in listed[0]["cases"]] == ["Audit 2027"]

    inside = _open(client, ent, case["id"])
    client.post(f"{API}/assets", headers=inside, json={"name": "SRV", "type": "it"})
    path = f"{API}/platform/dossiers/{listed[0]['cases'][0]['id']}/open"
    assert client.post(path, headers=ent).status_code == 403
    opened = client.post(path, headers=boss_h)
    assert opened.status_code == 200, opened.text
    client.post(path, headers=boss_h)  # une seconde ouverture ne recrée aucun compte
    seen = {"Authorization": f"Bearer {opened.json()['access_token']}"}
    assert [a["name"] for a in client.get(f"{API}/assets", headers=seen).json()] == ["SRV"]
    mine = client.get(f"{API}/studies", headers=boss_h).json()
    assert [s["name"] for s in mine] == ["Audit 2027"]
    again = client.get(f"{API}/platform/enterprises", headers=boss_h).json()
    assert [c["name"] for c in again[0]["cases"]] == ["Audit 2027"]
    extra = client.post(
        f"{API}/platform/enterprises/{listed[0]['id']}/dossiers",
        headers=boss_h,
        json={"name": "Audit 2028"},
    )
    assert extra.status_code == 201, extra.text
    assert {c["name"] for c in extra.json()["cases"]} == {"Audit 2027", "Audit 2028"}
    assert len(client.get(f"{API}/studies", headers=ent).json()) == 2

    off = client.patch(
        f"{API}/platform/enterprises/{listed[0]['id']}", headers=boss_h, json={"active": False}
    )
    assert off.status_code == 200
    assert client.get(f"{API}/auth/me", headers=ent).status_code == 401
    assert client.get(f"{API}/auth/me", headers=inside).status_code == 401


def test_only_an_empty_dossier_can_be_deleted(client, org_a, org_b, login, db):
    mine = _consultant(db, org_a, login)
    theirs = _consultant(db, org_b, login)
    empty = client.post(f"{API}/studies", headers=mine, json={"name": "Vide SA"}).json()
    used = client.post(f"{API}/studies", headers=mine, json={"name": "Active SA"}).json()
    inside = _open(client, mine, used["id"])
    body = {"name": "SRV", "type": "it", "ip": "10.1.1.2"}
    assert client.post(f"{API}/assets", headers=inside, json=body).status_code == 201
    # Un second titulaire a sa propre fiche du dossier vide.
    other = db.merge(org_b.users[Role.ADMIN])
    studies.grant_access(db, other, db.get(StudyDossier, uuid.UUID(empty["id"])))
    db.commit()

    url = f"{API}/studies/{empty['id']}"
    assert client.delete(url, headers=theirs).status_code == 404
    assert client.delete(f"{API}/studies/{used['id']}", headers=mine).status_code == 409
    assert client.delete(url, headers=mine).status_code == 204
    assert [s["name"] for s in client.get(f"{API}/studies", headers=mine).json()] == ["Active SA"]
    assert client.get(f"{API}/studies", headers=theirs).json() == []
