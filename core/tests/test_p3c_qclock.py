"""Phase 3C — Q-CLOCK : moteur Mosca / Monte Carlo, moteur temporel, API, calque du graphe."""

from datetime import UTC, date, datetime

import pytest

from sqlalchemy import select

from app.engines.quantum.risk_engine import (
    DEFAULT_Z_CDF,
    ParameterError,
    assess,
    draw_samples,
    latest_start,
    p_exposure,
    validate_cdf,
)
from app.engines.quantum.temporal_engine import clock_state, deadline_date
from app.models import CryptoAsset, Role
from app.services.crypto.classify import CryptoUsage, PqcStatus

API = "/api/v1"


# --- Moteur de risque (fonctions pures) --------------------------------------------------


def test_samples_are_reproducible_and_seed_dependent():
    a = draw_samples(DEFAULT_Z_CDF, 5000, seed=1)
    assert a == draw_samples(DEFAULT_Z_CDF, 5000, seed=1)
    assert a != draw_samples(DEFAULT_Z_CDF, 5000, seed=2)
    assert a == sorted(a) and a[0] >= 0


def test_samples_follow_the_declared_cdf():
    z = draw_samples(DEFAULT_Z_CDF, 50000, seed=7)
    for years, prob in DEFAULT_Z_CDF.items():
        observed = sum(1 for v in z if v <= years) / len(z)
        assert observed == pytest.approx(prob, abs=0.01)


def test_p_exposure_is_monotonic_in_x_y_and_d():
    z = draw_samples(DEFAULT_Z_CDF, 10000, seed=3)
    assert p_exposure(z, 5, 2) <= p_exposure(z, 25, 2) <= p_exposure(z, 25, 6)
    assert p_exposure(z, 25, 2, d=0) <= p_exposure(z, 25, 2, d=3)
    assert p_exposure(z, 0, 0) == 0.0


def test_deadline_is_the_last_acceptable_start():
    z = draw_samples(DEFAULT_Z_CDF, 10000, seed=3)
    d = latest_start(z, x=3, y=2, threshold=0.2)
    assert d is not None and d > 0
    assert p_exposure(z, 3, 2, d=d) <= 0.2 + 1e-9  # à d* : seuil respecté
    assert p_exposure(z, 3, 2, d=d + 0.5) > 0.2  # un peu plus tard : seuil dépassé


def test_late_when_even_immediate_start_exceeds_threshold():
    z = draw_samples(DEFAULT_Z_CDF, 10000, seed=3)
    assert latest_start(z, x=25, y=2, threshold=0.2) is None
    r = assess(z, x=25, y=2, threshold=0.2, criticality=4, internet_exposed=True, vulnerable=True)
    assert r.late and r.d_star is None and r.p_exposure > 0.2


def test_priority_uses_criticality_and_internet_exposure():
    z = draw_samples(DEFAULT_Z_CDF, 10000, seed=3)
    kw = dict(x=25, y=2, threshold=0.2, vulnerable=True)
    base = assess(z, criticality=2, internet_exposed=False, **kw).priority_score
    assert assess(z, criticality=4, internet_exposed=False, **kw).priority_score == pytest.approx(
        base * 2, abs=1e-3
    )
    assert assess(z, criticality=2, internet_exposed=True, **kw).priority_score == pytest.approx(
        base * 1.5, abs=1e-3
    )


def test_non_vulnerable_asset_has_zero_exposure():
    r = assess(
        [1.0, 2.0], x=99, y=9, threshold=0.2, criticality=4, internet_exposed=True, vulnerable=False
    )
    assert r.p_exposure == 0 and not r.late and r.priority_score == 0


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"5": 0.1},
        {"5": 0.5, "10": 0.4},
        {"5": 1.2, "10": 1.5},
        {"0": 0.1, "5": 0.2},
        {"-1": 0.1, "5": 0.2},
    ],
)
def test_invalid_cdf_rejected(bad):
    with pytest.raises(ParameterError):
        validate_cdf({float(k): v for k, v in bad.items()})


def test_temporal_engine():
    assert deadline_date(date(2026, 12, 7), None) is None
    assert deadline_date(date(2026, 12, 7), 2.0) == date(
        2028, 12, 6
    )  # 730 jours (2 × 365,25 arrondi)
    assert (
        clock_state(None) == "late" and clock_state(0.5) == "urgent" and clock_state(3) == "planned"
    )
    assert clock_state(None, vulnerable=False) == "not_applicable"


# --- API --------------------------------------------------------------------------------


def _env(client, org, login, db, years=25, algo_vulnerable=True, name="VPN", type_="network"):
    rssi, analyst = login(org.users[Role.RSSI]), login(org.users[Role.ANALYST])
    asset = client.post(
        f"{API}/assets",
        headers=analyst,
        json={
            "name": name,
            "type": type_,
            "ip": "10.0.0.9",
            "criticality": 4,
            "internet_exposed": True,
        },
    ).json()
    svc = client.post(
        f"{API}/services",
        headers=analyst,
        json={"name": "Dossier patient", "dgssi_level": 4, "confidentiality_years": years},
    ).json()
    client.post(
        f"{API}/services/{svc['id']}/assets", headers=analyst, json={"asset_id": asset["id"]}
    )
    db.add(
        CryptoAsset(
            org_id=org.org.id,
            asset_id=asset["id"],
            target="10.0.0.9",
            port=443,
            protocol="tls",
            algorithm="RSA",
            key_size=2048,
            usage=CryptoUsage.KEY_EXCHANGE,
            quantum_vulnerable=algo_vulnerable,
            pqc_status=PqcStatus.VULNERABLE if algo_vulnerable else PqcStatus.HYBRID,
            first_seen=datetime.now(UTC),
            last_seen=datetime.now(UTC),
        )
    )
    db.commit()
    return rssi, analyst, asset


def test_assess_marks_long_confidentiality_asset_late(client, org_a, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db)
    r = client.post(f"{API}/quantum/assess", headers=analyst)
    assert r.status_code == 202 and r.json()["status"] == "success"
    a = client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()
    assert a["late"] and a["state"] == "late" and a["deadline_date"] is None
    assert a["x_years"] == 25 and a["y_years"] == 2 and a["y_source"] == "default"
    assert [
        x["asset_id"]
        for x in client.get(
            f"{API}/quantum/assessments", headers=analyst, params={"late": True}
        ).json()
    ] == [asset["id"]]


def test_short_confidentiality_gets_a_deadline_and_estimate_changes_it(client, org_a, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db, years=2)
    client.post(f"{API}/quantum/assess", headers=analyst)
    first = client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()
    assert not first["late"] and first["deadline_date"] and first["d_star_years"] > 0
    r = client.put(
        f"{API}/quantum/migration-estimates/{asset['id']}", headers=analyst, json={"years": 4}
    )
    assert r.status_code == 200
    client.post(f"{API}/quantum/assess", headers=analyst)
    second = client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()
    assert second["y_source"] == "manual" and second["d_star_years"] < first["d_star_years"]


def test_results_are_reproducible_and_parameters_are_versioned(client, org_a, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db, years=5)
    client.post(f"{API}/quantum/assess", headers=analyst)
    one = client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()
    client.post(f"{API}/quantum/assess", headers=analyst)
    two = client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()
    assert (one["p_exposure"], one["d_star_years"]) == (two["p_exposure"], two["d_star_years"])
    assert client.get(f"{API}/quantum/parameters", headers=analyst).json()["is_default"] is True
    body = {
        "z_cdf": {"5": 0.3, "10": 0.6, "20": 0.9},
        "threshold": 0.1,
        "runs": 5000,
        "seed": 42,
        "justification": "Scénario pessimiste",
    }
    put = client.put(f"{API}/quantum/parameters", headers=rssi, json=body)
    assert put.status_code == 200 and put.json()["version"] == 1
    client.post(f"{API}/quantum/assess", headers=analyst)
    three = client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()
    assert three["parameters_version"] == 1 and three["p_exposure"] > one["p_exposure"]


def test_parameters_restricted_and_validated(client, org_a, login, db):
    body = {
        "z_cdf": {"5": 0.3, "10": 0.6},
        "threshold": 0.2,
        "runs": 5000,
        "seed": 1,
        "justification": "Test",
    }
    for role in (Role.ANALYST, Role.ADMIN, Role.EXECUTIVE, Role.AUDITOR):
        assert (
            client.put(
                f"{API}/quantum/parameters", headers=login(org_a.users[role]), json=body
            ).status_code
            == 403
        )
    rssi = login(org_a.users[Role.RSSI])
    bad = dict(body, z_cdf={"5": 0.6, "10": 0.3})
    assert client.put(f"{API}/quantum/parameters", headers=rssi, json=bad).status_code == 422
    assert (
        client.put(
            f"{API}/quantum/parameters", headers=rssi, json=dict(body, justification="")
        ).status_code
        == 422
    )
    assert (
        client.put(f"{API}/quantum/parameters", headers=rssi, json=dict(body, runs=10)).status_code
        == 422
    )


def test_migrated_asset_is_reset_and_graph_layer_has_colors(client, org_a, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db)
    client.post(f"{API}/quantum/assess", headers=analyst)
    nodes = {n["id"]: n for n in client.get(f"{API}/graph", headers=analyst).json()["nodes"]}
    assert nodes[asset["id"]]["data"]["quantum"]["color"] == "red"
    db.query(CryptoAsset).update({"quantum_vulnerable": False, "pqc_status": PqcStatus.HYBRID})
    db.commit()
    client.post(f"{API}/quantum/assess", headers=analyst)
    a = client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()
    assert a["state"] == "not_applicable" and a["p_exposure"] == 0 and not a["late"]
    nodes = {n["id"]: n for n in client.get(f"{API}/graph", headers=analyst).json()["nodes"]}
    assert nodes[asset["id"]]["data"]["quantum"]["color"] == "grey"


def test_quantum_isolation_and_roles(client, org_a, org_b, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db)
    client.post(f"{API}/quantum/assess", headers=analyst)
    b = login(org_b.users[Role.ANALYST])
    assert client.get(f"{API}/quantum/clock/{asset['id']}", headers=b).status_code == 404
    assert client.get(f"{API}/quantum/assessments", headers=b).json() == []
    assert (
        client.put(
            f"{API}/quantum/migration-estimates/{asset['id']}", headers=b, json={"years": 1}
        ).status_code
        == 404
    )
    assert (
        client.post(f"{API}/quantum/assess", headers=login(org_a.users[Role.EXECUTIVE])).status_code
        == 403
    )
    assert client.get(f"{API}/quantum/parameters", headers=b).json()["is_default"] is True


def test_pqc_readiness_and_weaknesses(client, org_a, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db)
    db.add(
        CryptoAsset(
            org_id=org_a.org.id,
            asset_id=asset["id"],
            target="10.0.0.9",
            port=22,
            protocol="ssh",
            algorithm="AES-128",
            usage=CryptoUsage.ENCRYPTION,
            quantum_vulnerable=False,
            pqc_status=PqcStatus.NOT_APPLICABLE,
            classical_weakness="AES-128 : marge réduite",
            first_seen=datetime.now(UTC),
            last_seen=datetime.now(UTC),
        )
    )
    db.commit()
    w = client.get(f"{API}/crypto/weaknesses", headers=analyst).json()
    assert [x["algorithm"] for x in w] == ["AES-128"]
    r = client.get(f"{API}/crypto/pqc-readiness", headers=analyst).json()
    assert r["counts"]["vulnerable"] == 1 and r["readiness"] == 0.0


def test_signature_only_vulnerability_is_not_a_confidentiality_exposure(client, org_a, login, db):
    """Migrer l'échange de clés en hybride lève l'exposition « collecter maintenant » même si le
    certificat reste ECDSA (constaté sur le lab réel) ; une vraie vulnérabilité d'échange de clés
    reste, elle, évaluée."""
    rssi, analyst, asset = _env(client, org_a, login, db, algo_vulnerable=False)
    db.add(
        CryptoAsset(
            org_id=org_a.org.id, asset_id=asset["id"], target="10.0.0.9", port=443, protocol="tls",
            algorithm="ECDSA", usage=CryptoUsage.SIGNATURE, quantum_vulnerable=True,
            pqc_status=PqcStatus.VULNERABLE, first_seen=datetime.now(UTC),
            last_seen=datetime.now(UTC),
        )
    )
    db.commit()
    client.post(f"{API}/quantum/assess", headers=analyst)
    assert client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).status_code == 404
    # un échange de clés vulnérable redevient évalué
    db.add(
        CryptoAsset(
            org_id=org_a.org.id, asset_id=asset["id"], target="10.0.0.9", port=22, protocol="ssh",
            algorithm="ECDH", usage=CryptoUsage.KEY_EXCHANGE, quantum_vulnerable=True,
            pqc_status=PqcStatus.VULNERABLE, first_seen=datetime.now(UTC),
            last_seen=datetime.now(UTC),
        )
    )
    db.commit()
    client.post(f"{API}/quantum/assess", headers=analyst)
    assert client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()["late"]


def test_resolved_asset_is_listed_only_on_request(client, org_a, login, db):
    """Après migration, l'actif reste consultable (0 %) sans fausser la liste par défaut."""
    rssi, analyst, asset = _env(client, org_a, login, db)
    client.post(f"{API}/quantum/assess", headers=analyst)
    for c in db.scalars(select(CryptoAsset)):
        c.quantum_vulnerable, c.pqc_status = False, PqcStatus.HYBRID
    db.commit()
    client.post(f"{API}/quantum/assess", headers=analyst)
    url = f"{API}/quantum/assessments"
    assert client.get(url, headers=analyst).json() == []
    [row] = client.get(url, headers=analyst, params={"include_resolved": True}).json()
    assert row["asset_id"] == asset["id"] and not row["vulnerable"] and row["p_exposure"] == 0
