"""Intégration bout en bout : paquet de laboratoire → observations → actifs → Q-THREAT →
Q-CLOCK → risques → Q-CONTROL → registre signé → tableaux de bord ; et cloisonnement entre
organisations sur toute la chaîne."""

import hashlib
import io
import json
import zipfile
from datetime import UTC, date, datetime, timedelta

import pytest

import app.connectors.importers  # noqa: F401
from app.models import CryptoAsset, Observation, Role, TechnicalFinding
from app.services.crypto.classify import CryptoUsage, PqcStatus
from app.services.threat_feeds import load_epss, load_kev, load_nvd
from tests.test_p3a_importers import CHECKOV, GITLEAKS, ZAP
from tests.test_p3b_threat import EPSS, KEV, NVD

API = "/api/v1"
IP = "10.0.0.5"

TRIVY = json.dumps(
    {
        "SchemaVersion": 2,
        "Results": [
            {
                "Target": "web01",
                "Class": "os-pkgs",
                "Packages": [{"Name": "nginx", "Version": "1.18.0"}],
                "Vulnerabilities": [],
            }
        ],
    }
).encode()


def _package(files: list[tuple[str, str, bytes]]) -> bytes:
    manifest = {
        "schema_version": "0.1",
        "campaign": {"kind": "initial"},
        "files": [
            {"path": p, "tool": t, "target": IP, "sha256": hashlib.sha256(d).hexdigest()}
            for p, t, d in files
        ],
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for p, _, d in files:
            z.writestr(p, d)
        z.writestr("manifest.json", json.dumps(manifest))
    return buf.getvalue()


@pytest.fixture
def platform(client, org_a, login, db):
    assert load_nvd(db, NVD, "v1") == 2 and load_kev(db, KEV, "v1") == 1
    load_epss(db, EPSS, "v1")
    db.commit()
    h = {r: login(org_a.users[r]) for r in (Role.ADMIN, Role.RSSI, Role.ANALYST, Role.AUDITOR)}
    scope = client.post(
        f"{API}/scopes", headers=h[Role.ADMIN], json={"name": "Lab", "targets": ["10.0.0.0/24"]}
    ).json()["id"]
    asset = client.post(
        f"{API}/assets",
        headers=h[Role.ANALYST],
        json={"name": "WEB01", "type": "it", "ip": IP, "criticality": 4, "internet_exposed": True},
    ).json()
    svc = client.post(
        f"{API}/services",
        headers=h[Role.ANALYST],
        json={"name": "Dossier patient", "dgssi_level": 4, "confidentiality_years": 25},
    ).json()
    client.post(
        f"{API}/services/{svc['id']}/assets",
        headers=h[Role.ANALYST],
        json={"asset_id": asset["id"]},
    )
    db.add(
        CryptoAsset(
            org_id=org_a.org.id, asset_id=asset["id"], target=IP, port=443, protocol="tls",
            algorithm="RSA", key_size=2048, usage=CryptoUsage.KEY_EXCHANGE,
            quantum_vulnerable=True, pqc_status=PqcStatus.VULNERABLE,
            first_seen=datetime.now(UTC), last_seen=datetime.now(UTC),
        )
    )  # fmt: skip
    db.commit()
    return h, scope, asset


def _import(client, h, scope, files):
    r = client.post(
        f"{API}/imports/packages",
        headers=h,
        data={"scope_id": scope},
        files={"file": ("p.zip", io.BytesIO(_package(files)), "application/zip")},
    )
    assert r.status_code in (200, 202), r.text
    rep = client.get(f"{API}/imports/{r.json()['params']['import_id']}", headers=h).json()
    assert rep["status"] == "success", rep
    return rep


def test_full_chain(client, org_a, org_b, login, db, platform):
    h, scope, asset = platform
    analyst, rssi, auditor = h[Role.ANALYST], h[Role.RSSI], h[Role.AUDITOR]

    # 1. Import de 4 outils : observations rattachées à l'actif par IP
    _import(
        client, analyst, scope,
        [
            ("reports/trivy/t.json", "trivy", TRIVY),
            ("reports/zap/z.json", "zap", ZAP.replace(b"192.168.1.103", IP.encode())),
            ("reports/gitleaks/g.json", "gitleaks", GITLEAKS),
            ("reports/checkov/c.json", "checkov", CHECKOV),
        ],
    )  # fmt: skip
    obs = client.get(f"{API}/observations", headers=analyst, params={"limit": 200}).json()
    assert {o["source_tool"] for o in obs} == {"trivy", "zap", "gitleaks", "checkov"}
    assert {o["type"] for o in obs} >= {"software", "vulnerability", "secret", "configuration"}

    # 2. Q-THREAT : nginx 1.18.0 (gestionnaire de paquets) ↔ CVE du catalogue, KEV et EPSS
    assert client.post(f"{API}/findings/evaluate", headers=analyst).json()["total"] == 1
    finding = client.get(f"{API}/findings", headers=analyst).json()[0]
    assert finding["cve_id"] == "CVE-2021-23017" and finding["asset_id"] == asset["id"]
    assert finding["applicability"] == "applicable" and finding["in_kev"]
    assert finding["priority_band"] == 4

    # 3. Q-CLOCK : actif RSA sur un service de 25 ans → en retard
    assert client.post(f"{API}/quantum/assess", headers=analyst).json()["status"] == "success"
    clock = client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()
    assert clock["late"] and clock["x_years"] == 25

    # 4. Risques : suggestions (jamais créées seules) → risque lié à l'actif et au constat
    assert client.get(f"{API}/risks", headers=rssi).json() == []
    assert client.get(f"{API}/risks/suggestions", headers=rssi).json()
    risk = client.post(
        f"{API}/risks",
        headers=rssi,
        json={"title": "Exposition nginx", "likelihood": 4, "impact": 5},
    ).json()
    for link in ({"asset_id": asset["id"]}, {"finding_id": finding["id"]}):
        r = client.post(f"{API}/risks/{risk['id']}/links", headers=rssi, json=link)
        assert r.status_code == 201, r.text

    # 5. Q-CONTROL : remédiation issue du constat, SoD, vérification par rescan, clôture
    rid = client.post(
        f"{API}/remediations",
        headers=analyst,
        json={"title": "Mettre à jour nginx", "finding_id": finding["id"], "risk_id": risk["id"]},
    ).json()["id"]
    due = (date.today() + timedelta(days=5)).isoformat()
    owner = str(org_a.users[Role.ANALYST].id)
    client.post(
        f"{API}/remediations/{rid}/assign", headers=rssi, json={"owner_id": owner, "due_date": due}
    )
    client.post(f"{API}/remediations/{rid}/submit", headers=analyst, json={"note": "nginx 1.24"})
    # le responsable ne peut pas vérifier sa propre correction
    assert client.post(
        f"{API}/remediations/{rid}/verify", headers=analyst, json={"method": "rescan"}
    ).status_code in (403, 409)
    # nouveau scan postérieur : nginx 1.24.0, plus de CVE applicable
    db.query(TechnicalFinding).update({"last_seen": datetime.now(UTC) - timedelta(hours=1)})
    db.query(Observation).delete()
    db.commit()
    fixed = TRIVY.replace(b"1.18.0", b"1.24.0")
    _import(client, analyst, scope, [("reports/trivy/t2.json", "trivy", fixed)])
    assert (
        client.post(
            f"{API}/remediations/{rid}/verify", headers=auditor, json={"method": "rescan"}
        ).status_code
        == 200
    )
    assert client.post(f"{API}/remediations/{rid}/close", headers=rssi).status_code == 200
    assert (
        client.get(f"{API}/findings/{finding['id']}", headers=analyst).json()["status"]
        == "remediated"
    )

    # 6. Registre : les preuves d'import sont scellées et la chaîne se vérifie
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    v = client.get(f"{API}/ledger/verify", headers=rssi).json()
    assert v["ok"] and v["entries_checked"] >= 4

    # 7. Tableaux de bord cohérents avec la chaîne
    d = client.get(f"{API}/dashboard/rssi", headers=rssi).json()["sections"]
    assert d["findings"]["remediated"] == 1 and d["findings"]["open"] == 0
    assert d["quantum"]["late_assets"] == 1
    assert d["risks"]["open"] == 1
    assert d["remediations"]["by_status"] == {"closed": 1}
    assert d["ledger"]["blocks"] == 1 and d["ledger"]["pending_entries"] == 0

    # 8. Cloisonnement : l'autre organisation ne voit rien de la chaîne
    b = login(org_b.users[Role.RSSI])
    for path in (
        "findings",
        "risks",
        "remediations",
        "observations",
        "quantum/assessments",
        "ledger/blocks",
    ):
        assert client.get(f"{API}/{path}", headers=b).json() == [], path
    assert client.get(f"{API}/findings/{finding['id']}", headers=b).status_code == 404
    assert client.get(f"{API}/remediations/{rid}", headers=b).status_code == 404
    db_b = client.get(f"{API}/dashboard/rssi", headers=b).json()["sections"]
    assert db_b["findings"]["open"] == 0 and db_b["risks"]["total"] == 0
