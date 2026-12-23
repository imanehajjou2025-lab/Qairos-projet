"""4D avec le VRAI modèle (Qwen2.5-7B) : rapports GRC à partir des faits du Core.

Lent et non déterministe : `AI_REAL_TESTS=1 pytest tests/test_p4d_ai_real.py -s`. On vérifie la sécurité
(brouillon, références existantes, nombres contrôlés, rôle) ; la qualité rédactionnelle est jugée à la main.
"""

import os

import pytest

from app.models import Framework, Requirement, Role
from tests.test_p3c_qclock import _env
from tests.test_p4c_ai_real import real_ai  # noqa: F401  (fixture partagée)

pytestmark = pytest.mark.skipif(
    os.environ.get("AI_REAL_TESTS") != "1", reason="AI_REAL_TESTS=1 requis"
)
API = "/api/v1"


def _show(body):
    print("\nRÉPONSE :", body["answer"])
    print("RECOMMANDATIONS :", [x["title"] for x in body["recommendations"]])
    print("CONFIANCE :", body["confidence"], "| VÉRIFICATION :", body["verification"])
    print("INFO MANQUANTE :", body["missing_info"])


def test_real_risk_and_compliance_reports(client, org_a, login, db, real_ai):  # noqa: F811
    rssi, analyst, asset = _env(client, org_a, login, db, years=10)
    for title, lik, imp in (("Fuite de données patient", 4, 5), ("Indisponibilité du VPN", 3, 4)):
        r = client.post(
            f"{API}/risks", headers=rssi, json={"title": title, "likelihood": lik, "impact": imp}
        )
        assert r.status_code == 201, r.text
    fw = Framework(code="ISO27002", name="ISO/IEC 27002", version="2022", source="test")
    db.add(fw)
    db.flush()
    db.add_all([
        Requirement(framework_id=fw.id, ref="8.24", title="Utilisation de la cryptographie"),
        Requirement(framework_id=fw.id, ref="8.13", title="Sauvegarde des informations"),
    ])  # fmt: skip
    db.commit()

    r = client.post(f"{API}/ai/report", headers=rssi, json={
        "kind": "risk_impact", "question": "Quels risques traiter en premier et quelles décisions prendre ?"})  # fmt: skip
    assert r.status_code == 201, r.text
    _show(r.json())
    assert r.json()["status"] == "draft" and r.json()["source"] == "ai" and r.json()["answer"]
    assert r.json()["verification"].get("unsupported_numbers", []) == []

    r = client.post(f"{API}/ai/report", headers=rssi, json={"kind": "compliance_gaps"})
    assert r.status_code == 201, r.text
    _show(r.json())
    assert r.json()["status"] == "draft" and r.json()["answer"]
    assert "8.99" not in r.json()["answer"]  # aucune exigence inventée
    assert (
        client.post(
            f"{API}/ai/report",
            headers=login(org_a.users[Role.ANALYST]),
            json={"kind": "risk_impact"},
        ).status_code
        == 403
    )
