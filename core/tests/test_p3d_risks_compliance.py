"""Phase 3D — risques (ISO 27005 paramétrable) et conformité (référentiels, contrôles, synthèse)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.engines.risk import MethodError, band_for, level_of, validate_bands
from app.models import CryptoAsset, Role
from app.services.compliance import load_framework
from app.services.crypto.classify import CryptoUsage, PqcStatus
from app.services.threat_feeds import FeedError

API = "/api/v1"
NIST = Path(__file__).resolve().parents[2] / "contracts" / "frameworks" / "nist-csf-2.0.json"


def _h(login, org, role):
    return login(org.users[role])


# --- Méthode ---------------------------------------------------------------------------


def test_level_and_bands_pure():
    from app.engines.risk import DEFAULT_BANDS

    assert level_of(4, 5) == 20
    assert [band_for(n, DEFAULT_BANDS) for n in (1, 4, 5, 9, 10, 16, 17, 25)] == [
        "faible",
        "faible",
        "moyen",
        "moyen",
        "élevé",
        "élevé",
        "critique",
        "critique",
    ]
    with pytest.raises(MethodError):
        level_of(0, 3)
    for bad in (
        [{"max": 25, "label": "x"}],
        [{"max": 5, "label": "a"}, {"max": 20, "label": "b"}],
        [{"max": 9, "label": "a"}, {"max": 5, "label": "b"}, {"max": 25, "label": "c"}],
    ):
        with pytest.raises(MethodError):
            validate_bands(bad)


def _risk(client, h, **extra):
    body = {"title": "Risque test", "likelihood": 4, "impact": 4, **extra}
    r = client.post(f"{API}/risks", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_risk_levels_residual_and_validation(client, org_a, login):
    h = _h(login, org_a, Role.ANALYST)
    r = _risk(client, h, residual_likelihood=2, residual_impact=2)
    assert (r["level"], r["band"], r["residual_level"], r["residual_band"]) == (
        16,
        "élevé",
        4,
        "faible",
    )
    assert (
        client.post(
            f"{API}/risks", headers=h, json={"title": "abc", "likelihood": 6, "impact": 1}
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{API}/risks",
            headers=h,
            json={"title": "abc", "likelihood": 1, "impact": 1, "residual_likelihood": 2},
        ).status_code
        == 422
    )
    upd = client.patch(f"{API}/risks/{r['id']}", headers=h, json={"impact": 5})
    assert upd.json()["level"] == 20 and upd.json()["band"] == "critique"
    assert (
        client.patch(f"{API}/risks/{r['id']}", headers=h, json={"status": "accepted"}).status_code
        == 400
    )


def test_settings_recompute_levels_and_are_governance_only(client, org_a, login):
    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    r = _risk(client, analyst)
    body = {
        "likelihood_labels": list("abcde"),
        "impact_labels": list("vwxyz"),
        "bands": [{"max": 10, "label": "ok"}, {"max": 25, "label": "ko"}],
        "acceptance_max_level": 8,
    }
    assert client.put(f"{API}/risk-settings", headers=analyst, json=body).status_code == 403
    assert client.put(f"{API}/risk-settings", headers=rssi, json=body).status_code == 200
    assert client.get(f"{API}/risks/{r['id']}", headers=analyst).json()["band"] == "ko"
    bad = dict(body, bands=[{"max": 10, "label": "ok"}])
    assert client.put(f"{API}/risk-settings", headers=rssi, json=bad).status_code == 422


def test_acceptance_is_human_only_motivated_and_bounded(client, org_a, login):
    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    exe = _h(login, org_a, Role.EXECUTIVE)
    r = _risk(client, analyst, likelihood=1, impact=3)
    assert (
        client.post(
            f"{API}/risks/{r['id']}/accept", headers=analyst, json={"note": "ok ok ok"}
        ).status_code
        == 403
    )
    assert (
        client.post(f"{API}/risks/{r['id']}/accept", headers=rssi, json={"note": "x"}).status_code
        == 422
    )
    ok = client.post(
        f"{API}/risks/{r['id']}/accept",
        headers=exe,
        json={"note": "Risque toléré par la direction"},
    )
    assert ok.status_code == 200 and ok.json()["status"] == "accepted" and ok.json()["accepted_by"]
    assert (
        client.post(
            f"{API}/risks/{r['id']}/accept", headers=rssi, json={"note": "encore une fois"}
        ).status_code
        == 409
    )
    high = _risk(client, analyst, likelihood=5, impact=5)
    assert (
        client.post(
            f"{API}/risks/{high['id']}/accept", headers=rssi, json={"note": "trop haut"}
        ).status_code
        == 409
    )


def test_ai_service_cannot_accept_or_create_risks(client, org_a, login):
    admin = _h(login, org_a, Role.ADMIN)
    uid = client.post(
        f"{API}/users",
        headers=admin,
        json={"email": "ia@org-a.ma", "full_name": "IA", "role": "ai_service"},
    ).json()["id"]
    tok = client.post(f"{API}/users/{uid}/service-token", headers=admin, json={"days": 1}).json()[
        "access_token"
    ]
    ai = {"Authorization": f"Bearer {tok}"}
    assert (
        client.post(
            f"{API}/risks", headers=ai, json={"title": "abc", "likelihood": 1, "impact": 1}
        ).status_code
        == 403
    )
    analyst = _h(login, org_a, Role.ANALYST)
    r = _risk(client, analyst, likelihood=1, impact=1)
    assert (
        client.post(
            f"{API}/risks/{r['id']}/accept", headers=ai, json={"note": "approuvé par l'IA"}
        ).status_code
        == 403
    )


def test_links_reference_only_own_org_objects(client, org_a, org_b, login):
    h, hb = _h(login, org_a, Role.ANALYST), _h(login, org_b, Role.ANALYST)
    asset = client.post(f"{API}/assets", headers=h, json={"name": "A1", "type": "it"}).json()
    other = client.post(f"{API}/assets", headers=hb, json={"name": "B1", "type": "it"}).json()
    r = _risk(client, h)
    ok = client.post(f"{API}/risks/{r['id']}/links", headers=h, json={"asset_id": asset["id"]})
    assert ok.status_code == 201, ok.text
    assert (
        client.post(
            f"{API}/risks/{r['id']}/links", headers=h, json={"asset_id": other["id"]}
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/risks/{r['id']}/links",
            headers=h,
            json={"asset_id": asset["id"], "service_id": asset["id"]},
        ).status_code
        == 422
    )
    assert client.post(f"{API}/risks/{r['id']}/links", headers=h, json={}).status_code == 422
    assert client.get(f"{API}/risks/{r['id']}", headers=hb).status_code == 404
    assert client.get(f"{API}/risks", headers=hb).json() == []
    assert (
        client.delete(f"{API}/risks/{r['id']}/links/{ok.json()['id']}", headers=h).status_code
        == 204
    )


def test_projection_is_flat_without_quantum_and_grows_with_it(client, org_a, login, db):
    h = _h(login, org_a, Role.ANALYST)
    asset = client.post(
        f"{API}/assets", headers=h, json={"name": "VPN", "type": "network", "criticality": 4}
    ).json()
    svc = client.post(
        f"{API}/services",
        headers=h,
        json={"name": "Dossier", "dgssi_level": 4, "confidentiality_years": 25},
    ).json()
    client.post(f"{API}/services/{svc['id']}/assets", headers=h, json={"asset_id": asset["id"]})
    r = _risk(client, h, likelihood=3, impact=5)
    client.post(f"{API}/risks/{r['id']}/links", headers=h, json={"asset_id": asset["id"]})
    flat = client.get(f"{API}/risks/{r['id']}/projection", headers=h).json()
    assert not flat["quantum_related"] and {p["projected_level"] for p in flat["series"]} == {15.0}
    db.add(
        CryptoAsset(
            org_id=org_a.org.id,
            asset_id=asset["id"],
            target="x",
            port=443,
            protocol="tls",
            algorithm="RSA",
            usage=CryptoUsage.KEY_EXCHANGE,
            quantum_vulnerable=True,
            pqc_status=PqcStatus.VULNERABLE,
            first_seen=datetime.now(UTC),
            last_seen=datetime.now(UTC),
        )
    )
    db.commit()
    client.post(f"{API}/quantum/assess", headers=h)
    proj = client.get(f"{API}/risks/{r['id']}/projection", headers=h).json()
    levels = [p["projected_level"] for p in proj["series"]]
    assert (
        proj["quantum_related"]
        and levels[0] == 0
        and levels == sorted(levels)
        and levels[-1] > levels[1]
    )
    sug = client.get(f"{API}/risks/suggestions", headers=h).json()
    assert sug == []  # l'actif est déjà couvert par un risque


def test_suggestions_for_uncovered_late_asset_and_default_scenarios(client, org_a, login, db):
    h = _h(login, org_a, Role.ANALYST)
    asset = client.post(f"{API}/assets", headers=h, json={"name": "VPN", "type": "network"}).json()
    svc = client.post(
        f"{API}/services",
        headers=h,
        json={"name": "Dossier", "dgssi_level": 4, "confidentiality_years": 25},
    ).json()
    client.post(f"{API}/services/{svc['id']}/assets", headers=h, json={"asset_id": asset["id"]})
    db.add(
        CryptoAsset(
            org_id=org_a.org.id,
            asset_id=asset["id"],
            target="x",
            port=443,
            protocol="tls",
            algorithm="RSA",
            usage=CryptoUsage.KEY_EXCHANGE,
            quantum_vulnerable=True,
            pqc_status=PqcStatus.VULNERABLE,
            first_seen=datetime.now(UTC),
            last_seen=datetime.now(UTC),
        )
    )
    db.commit()
    client.post(f"{API}/quantum/assess", headers=h)
    sug = client.get(f"{API}/risks/suggestions", headers=h).json()
    assert [s["kind"] for s in sug] == ["quantum_late"] and sug[0]["asset_id"] == asset["id"]
    assert client.get(f"{API}/risks", headers=h).json() == []  # jamais créé automatiquement
    added = client.post(f"{API}/risk-scenarios/defaults", headers=h)
    assert added.status_code == 201 and any("déchiffrement" in s["name"] for s in added.json())
    assert client.post(f"{API}/risk-scenarios/defaults", headers=h).json() == []  # idempotent


# --- Conformité ------------------------------------------------------------------------


@pytest.fixture
def nist(db):
    fw, count = load_framework(db, NIST.read_bytes())
    db.commit()
    assert count == 22
    return fw


def test_framework_loading_is_traced_idempotent_and_validated(db, nist):
    fw2, _ = load_framework(db, NIST.read_bytes())
    assert fw2.id == nist.id
    for bad in (
        b"{}",
        b"[]",
        json.dumps(
            {"code": "X", "name": "x", "version": "1", "source": "s", "requirements": []}
        ).encode(),
        json.dumps(
            {
                "code": "X",
                "name": "x",
                "version": "1",
                "source": "s",
                "requirements": [{"ref": "A"}, {"ref": "A"}],
            }
        ).encode(),
        json.dumps(
            {
                "code": "X",
                "name": "x",
                "version": "1",
                "source": "s",
                "requirements": [{"ref": "A", "type": "bizarre"}],
            }
        ).encode(),
    ):
        with pytest.raises(FeedError):
            load_framework(db, bad)


def test_reference_data_is_shared_and_exposes_the_verification_state(client, org_a, org_b, login, nist):
    for org in (org_a, org_b):
        fws = client.get(f"{API}/frameworks", headers=_h(login, org, Role.AUDITOR)).json()
        assert fws[0]["code"] == "NIST-CSF" and fws[0]["requirements_count"] == 22
    reqs = client.get(
        f"{API}/frameworks/{nist.id}/requirements", headers=_h(login, org_a, Role.AUDITOR)
    ).json()
    assert len(reqs) == 22 and all(r["source_verified"] for r in reqs)  # vérifié le 2026-12-23
    refs = client.get(
        f"{API}/reference-imports",
        headers=_h(login, org_a, Role.AUDITOR),
        params={"kind": "framework:NIST-CSF"},
    ).json()
    assert refs[0]["record_count"] == 22


def test_compliance_summary_uses_worst_control_and_applicability(client, org_a, login, nist):
    h = _h(login, org_a, Role.ANALYST)
    reqs = {
        r["ref"]: r["id"]
        for r in client.get(f"{API}/frameworks/{nist.id}/requirements", headers=h).json()
    }
    c1 = client.post(
        f"{API}/controls", headers=h, json={"code": "C-1", "name": "Politique de sécurité"}
    ).json()
    c2 = client.post(
        f"{API}/controls", headers=h, json={"code": "C-2", "name": "Gestion des accès"}
    ).json()
    assert (
        client.post(
            f"{API}/controls", headers=h, json={"code": "C-1", "name": "doublon ici"}
        ).status_code
        == 409
    )
    for c, ref in ((c1, "GV.PO"), (c2, "GV.PO"), (c2, "PR.AA")):
        assert (
            client.post(
                f"{API}/mappings",
                headers=h,
                json={"control_id": c["id"], "requirement_id": reqs[ref]},
            ).status_code
            == 201
        )
    assert (
        client.post(
            f"{API}/mappings",
            headers=h,
            json={"control_id": c1["id"], "requirement_id": reqs["GV.PO"]},
        ).status_code
        == 409
    )
    assert (
        client.put(
            f"{API}/controls/{c1['id']}/assessment", headers=h, json={"status": "compliant"}
        ).status_code
        == 422
    )
    assert (
        client.put(
            f"{API}/controls/{c1['id']}/assessment",
            headers=h,
            json={"status": "compliant", "notes": "Politique approuvée"},
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"{API}/controls/{c2['id']}/assessment", headers=h, json={"status": "partial"}
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"{API}/requirements/{reqs['RS.MI']}/applicability",
            headers=h,
            json={"applicable": False},
        ).status_code
        == 422
    )
    assert (
        client.put(
            f"{API}/requirements/{reqs['RS.MI']}/applicability",
            headers=h,
            json={"applicable": False, "justification": "Hors périmètre"},
        ).status_code
        == 200
    )
    s = client.get(f"{API}/compliance/summary", headers=h).json()[0]
    assert s["applicable"] == 21 and s["not_applicable"] == 1 and s["unverified_sources"] == 0
    # GV.PO : conforme + partiel => partiel (le plus défavorable) ; PR.AA : partiel.
    assert s["counts"]["partial"] == 2
    assert (
        s["counts"]["partial"] + s["counts"]["not_covered"] == 21 and s["counts"]["compliant"] == 0
    )
    assert s["coverage_rate"] == round(2 / 21, 3)
    gaps = client.get(f"{API}/compliance/gaps", headers=h, params={"framework_id": nist.id}).json()
    assert len(gaps) == 21 and {g["state"] for g in gaps} == {"partial", "not_covered"}


def test_compliance_isolation_and_roles(client, org_a, org_b, login, nist):
    h, hb = _h(login, org_a, Role.ANALYST), _h(login, org_b, Role.ANALYST)
    c = client.post(f"{API}/controls", headers=h, json={"code": "C-1", "name": "Contrôle A"}).json()
    reqs = client.get(f"{API}/frameworks/{nist.id}/requirements", headers=h).json()
    assert client.get(f"{API}/controls", headers=hb).json() == []
    assert (
        client.put(
            f"{API}/controls/{c['id']}/assessment", headers=hb, json={"status": "partial"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/mappings",
            headers=hb,
            json={"control_id": c["id"], "requirement_id": reqs[0]["id"]},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/controls",
            headers=_h(login, org_a, Role.EXECUTIVE),
            json={"code": "Z", "name": "Contrôle Z"},
        ).status_code
        == 403
    )
    s = client.get(f"{API}/compliance/summary", headers=hb).json()[0]
    assert s["counts"]["not_covered"] == 22  # le travail de A n'apparaît pas chez B
