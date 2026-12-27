"""S7 — instantanés avant/après, changements, proposition de criticité, rapport HTML/PDF."""

import hashlib
from datetime import UTC, datetime, timedelta

from app.models import Role
from tests.test_p3c_qclock import _env

API = "/api/v1"


def _snap(client, h, label):
    r = client.post(f"{API}/snapshots", headers=h, json={"label": label})
    assert r.status_code == 201, r.text
    return r.json()


def test_snapshots_compare_before_after_a_change(client, org_a, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db, years=10)
    before = _snap(client, rssi, "avant")
    client.post(f"{API}/quantum/assess", headers=analyst)  # évaluation Q-CLOCK : l'état change
    client.post(
        f"{API}/assets", headers=analyst, json={"name": "SRV2", "type": "it", "ip": "10.0.0.50"}
    )
    after = _snap(client, rssi, "après")
    cmp_ = client.get(
        f"{API}/snapshots/compare",
        headers=rssi,
        params={"before": before["id"], "after": after["id"]},
    ).json()
    assert cmp_["before"]["label"] == "avant" and cmp_["after"]["label"] == "après"
    ind = {r["indicator"]: r for r in cmp_["changed"]}
    assert any(r["delta"] > 0 for k, r in ind.items() if k.startswith("inventory"))
    # un instantané est immuable et relisible tel quel
    full = client.get(f"{API}/snapshots/{before['id']}", headers=rssi).json()
    assert full["metrics"]["sections"] and full["label"] == "avant"
    assert [s["label"] for s in client.get(f"{API}/snapshots", headers=rssi).json()] == [
        "après",
        "avant",
    ]


def test_snapshots_are_org_scoped_and_role_restricted(client, org_a, org_b, login, db):
    rssi, analyst, _ = _env(client, org_a, login, db)
    snap = _snap(client, rssi, "x")
    other = login(org_b.users[Role.RSSI])
    assert client.get(f"{API}/snapshots/{snap['id']}", headers=other).status_code == 404
    assert client.get(f"{API}/snapshots", headers=other).json() == []
    assert client.post(f"{API}/snapshots", headers=analyst, json={"label": "n"}).status_code == 403
    assert client.get(f"{API}/snapshots/compare", headers=other,
                      params={"before": snap["id"], "after": snap["id"]}).status_code == 404  # fmt: skip


def test_changes_since_lists_new_and_retired(client, org_a, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db)
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat().replace("+00:00", "Z")
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat().replace("+00:00", "Z")
    now = client.get(f"{API}/changes", headers=rssi, params={"since": past}).json()
    assert [a["name"] for a in now["assets"]["new"]] == ["VPN"]
    assert now["crypto"]["new"] and now["crypto"]["new"][0]["algorithm"] == "RSA"
    later = client.get(f"{API}/changes", headers=rssi, params={"since": future}).json()
    assert later["assets"]["new"] == [] and later["crypto"]["new"] == []
    assert (
        client.get(
            f"{API}/changes", headers=rssi, params={"since": "2026-12-01T00:00:00"}
        ).status_code
        == 422
    )


def test_criticality_proposal_is_transparent_and_never_applied(client, org_a, login, db):
    rssi, analyst, asset = _env(
        client, org_a, login, db
    )  # service DGSSI 4, actif exposé, criticité 4
    p = client.get(f"{API}/criticality/proposals/{asset['id']}", headers=analyst).json()
    assert p["proposed"] == 4 and p["current"] == 4 and not p["differs"] and p["factors"]
    low = client.post(
        f"{API}/assets", headers=analyst, json={"name": "BAS", "type": "it", "criticality": 1}
    ).json()
    none = client.get(f"{API}/criticality/proposals/{low['id']}", headers=analyst).json()
    assert none["proposed"] is None and "aucun service" in none["reason"]
    client.patch(f"{API}/assets/{asset['id']}", headers=analyst, json={"criticality": 2})
    proposals = client.get(f"{API}/criticality/proposals", headers=analyst).json()
    assert [(x["asset_name"], x["current"], x["proposed"]) for x in proposals] == [("VPN", 2, 4)]
    # la suggestion ne modifie rien
    assert client.get(f"{API}/assets/{asset['id']}", headers=analyst).json()["criticality"] == 2
    assert (
        client.get(
            f"{API}/criticality/proposals", headers=login(org_a.users[Role.AUDITOR])
        ).status_code
        == 403
    )


def test_html_report_with_comparison_and_pdf_when_available(client, org_a, login, db):
    rssi, analyst, _ = _env(client, org_a, login, db)
    a = _snap(client, rssi, "avant")
    b = _snap(client, rssi, "après")
    r = client.get(
        f"{API}/reports/summary", headers=rssi, params={"before": a["id"], "after": b["id"]}
    )
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "<h1>QAIROS" in r.text and "Comparaison" in r.text and "inventory" in r.text
    for part in ("executive", "top-risks", "exposure", "crypto-inventory", "top-findings", "method"):
        assert f"id='{part}'" in r.text, part
    assert "Intégrité confirmée" in r.text  # le RSSI peut vérifier le registre
    assert (
        client.get(f"{API}/reports/summary", headers=rssi, params={"before": a["id"]}).status_code
        == 422
    )
    assert (
        client.get(f"{API}/reports/summary", headers=login(org_a.users[Role.ANALYST])).status_code
        == 403
    )
    pdf = client.get(f"{API}/reports/summary", headers=rssi, params={"format": "pdf"})
    assert pdf.status_code in (200, 503)
    if pdf.status_code == 200:
        assert pdf.content.startswith(b"%PDF")
    else:  # WeasyPrint absent de cet environnement : message explicite, pas d'erreur 500
        assert "WeasyPrint" in pdf.text


def test_generated_reports_are_kept_with_date_author_and_hash(client, org_a, org_b, login, db):
    rssi, analyst, _ = _env(client, org_a, login, db)
    r = client.post(f"{API}/reports", headers=rssi, json={"format": "html"})
    assert r.status_code == 201, r.text
    made = r.json()
    assert made["created_at"] and made["author"] and made["size"] > 0
    listed = client.get(f"{API}/reports", headers=rssi).json()
    assert [x["id"] for x in listed] == [made["id"]] and "content" not in listed[0]
    file = client.get(f"{API}/reports/{made['id']}/download", headers=rssi)
    assert file.status_code == 200 and "attachment" in file.headers["content-disposition"]
    assert hashlib.sha256(file.content).hexdigest() == made["sha256"]
    other = login(org_b.users[Role.RSSI])
    assert client.get(f"{API}/reports", headers=other).json() == []
    assert client.get(f"{API}/reports/{made['id']}/download", headers=other).status_code == 404
    assert client.post(f"{API}/reports", headers=analyst, json={}).status_code == 403
