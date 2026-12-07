"""Phase 2 — analyse des accès et revues d'accès (suggestions seulement, décisions humaines)."""

from datetime import timedelta

from app.models import Role
from app.services.sessions import now

API = "/api/v1"


def _h(login, org, role):
    return login(org.users[role])


def test_analysis_requires_permission(client, org_a, login):
    assert (
        client.post(
            f"{API}/access-analysis/run", headers=_h(login, org_a, Role.ANALYST)
        ).status_code
        == 403
    )
    assert (
        client.get(f"{API}/access-analysis", headers=_h(login, org_a, Role.EXECUTIVE)).status_code
        == 403
    )


def test_inactive_account_detected_and_not_duplicated(client, org_a, login, db):
    rssi = _h(login, org_a, Role.RSSI)
    stale = org_a.users[Role.ANALYST]
    stale.last_login_at = now() - timedelta(days=200)
    db.commit()
    first = client.post(f"{API}/access-analysis/run", headers=rssi)
    assert first.status_code == 200, first.text
    again = client.post(f"{API}/access-analysis/run", headers=rssi)
    assert again.status_code == 200
    found = client.get(
        f"{API}/access-analysis", headers=rssi, params={"kind": "inactive_account"}
    ).json()
    mine = [f for f in found if f["user_id"] == str(stale.id)]
    assert len(mine) == 1  # relancer l'analyse ne crée pas de doublon


def test_dismissed_finding_is_never_reopened(client, org_a, login, db):
    rssi = _h(login, org_a, Role.RSSI)
    stale = org_a.users[Role.ANALYST]
    stale.last_login_at = now() - timedelta(days=200)
    db.commit()
    client.post(f"{API}/access-analysis/run", headers=rssi)
    fid = client.get(
        f"{API}/access-analysis", headers=rssi, params={"kind": "inactive_account"}
    ).json()[0]["id"]
    r = client.patch(
        f"{API}/access-analysis/{fid}",
        headers=rssi,
        json={"status": "dismissed", "note": "compte de secours"},
    )
    assert r.status_code == 200, r.text
    client.post(f"{API}/access-analysis/run", headers=rssi)
    after = client.get(
        f"{API}/access-analysis", headers=rssi, params={"status": "dismissed"}
    ).json()
    assert any(f["id"] == fid for f in after)


def test_findings_isolated_between_orgs(client, org_a, org_b, login, db):
    org_b.users[Role.ANALYST].last_login_at = now() - timedelta(days=300)
    db.commit()
    client.post(f"{API}/access-analysis/run", headers=_h(login, org_b, Role.RSSI))
    fid = client.get(f"{API}/access-analysis", headers=_h(login, org_b, Role.RSSI)).json()[0]["id"]
    a = _h(login, org_a, Role.RSSI)
    assert (
        client.patch(
            f"{API}/access-analysis/{fid}", headers=a, json={"status": "dismissed"}
        ).status_code
        == 404
    )
    assert all(f["id"] != fid for f in client.get(f"{API}/access-analysis", headers=a).json())


def test_review_lifecycle_with_snapshot_and_verified_apply(client, org_a, login):
    rssi = _h(login, org_a, Role.RSSI)
    admin = _h(login, org_a, Role.ADMIN)
    created = client.post(f"{API}/access-reviews", headers=rssi, json={"name": "Revue T1"})
    assert created.status_code == 201, created.text
    rid = created.json()["id"]
    detail = client.get(f"{API}/access-reviews/{rid}", headers=rssi).json()
    assert detail["items_total"] == len(detail["items"]) >= 5
    analyst = org_a.users[Role.ANALYST]
    item = next(i for i in detail["items"] if i["user_id"] == str(analyst.id))
    base = f"{API}/access-reviews/{rid}/items/{item['id']}"
    # Retirer des accès sans commentaire : refusé.
    assert client.patch(base, headers=rssi, json={"decision": "revoke"}).status_code == 400
    ok = client.patch(base, headers=rssi, json={"decision": "revoke", "comment": "Plus nécessaire"})
    assert ok.status_code == 200, ok.text
    # L'application n'est pas constatée tant que les droits n'ont pas changé.
    assert client.post(f"{base}/apply", headers=rssi).status_code == 409
    client.patch(f"{API}/users/{analyst.id}", headers=admin, json={"is_active": False})
    assert client.post(f"{base}/apply", headers=rssi).status_code == 200


def test_reviewer_cannot_review_own_access(client, org_a, login):
    rssi = _h(login, org_a, Role.RSSI)
    rid = client.post(f"{API}/access-reviews", headers=rssi, json={"name": "Revue"}).json()["id"]
    items = client.get(f"{API}/access-reviews/{rid}", headers=rssi).json()["items"]
    own = next(i for i in items if i["user_id"] == str(org_a.users[Role.RSSI].id))
    r = client.patch(
        f"{API}/access-reviews/{rid}/items/{own['id']}", headers=rssi, json={"decision": "keep"}
    )
    assert r.status_code == 403


def test_review_isolated_and_item_must_belong_to_review(client, org_a, org_b, login):
    rid_b = client.post(
        f"{API}/access-reviews", headers=_h(login, org_b, Role.RSSI), json={"name": "Revue B"}
    ).json()["id"]
    a = _h(login, org_a, Role.RSSI)
    assert client.get(f"{API}/access-reviews/{rid_b}", headers=a).status_code == 404
    rid_a = client.post(f"{API}/access-reviews", headers=a, json={"name": "Revue A"}).json()["id"]
    item_b = client.get(
        f"{API}/access-reviews/{rid_b}", headers=_h(login, org_b, Role.RSSI)
    ).json()["items"][0]["id"]
    r = client.patch(
        f"{API}/access-reviews/{rid_a}/items/{item_b}", headers=a, json={"decision": "keep"}
    )
    assert r.status_code == 404


def test_overdue_is_derived_not_stored(client, org_a, login):
    rssi = _h(login, org_a, Role.RSSI)
    past = (now() - timedelta(days=3)).date().isoformat()
    review = client.post(
        f"{API}/access-reviews", headers=rssi, json={"name": "Vieille", "due_date": past}
    ).json()
    assert review["status"] == "open" and review["effective_status"] == "overdue"
