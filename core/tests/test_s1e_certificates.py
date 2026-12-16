# ruff: noqa: E501
"""S1e — certificat de conformité signé ML-DSA : émission, vérification hors ligne, altérations, cloisonnement."""

import copy
import io

from app.engines.ledger import certificate as cert_engine
from app.models import Role
from app.services import anchoring, certificates
from app.services import ledger_signer as signer
from tests.test_s1_anchoring import API, _users


def _verify(cert, pub=None):
    return cert_engine.verify(cert, signer.verify, pub)


def _issue(client, db, org, login, anchor=False, monkeypatch=None):
    analyst, rssi = _users(login, org)
    ids = []
    for i in range(3):
        r = client.post(f"{API}/evidence", headers=analyst, files={"file": (f"p{i}.txt", io.BytesIO(b"preuve-%d" % i))})
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    if anchor:
        from app.services import events
        events.process_pending(db)
        anchoring.publish_pending(db)
    return analyst, rssi, ids


def test_issue_and_verify_roundtrip(client, org_a, login, db):
    analyst, rssi, ids = _issue(client, db, org_a, login)
    r = client.post(f"{API}/ledger/certificates", headers=rssi,
                    json={"title": "Chiffrement des données clients", "statement": "Contrôle évalué conforme", "evidence_ids": ids[:2]})
    assert r.status_code == 201, r.text
    cert = r.json()["certificate"]
    pub = bytes.fromhex(cert["keys"][0]["public_key"])
    res = _verify(cert, pub)
    assert res["ok"], res
    assert not any("embarquée" in w for w in res["warnings"])
    assert _verify(cert)["warnings"], "sans clé fournie hors bande : avertissement explicite"
    assert len(cert["evidence"]) == 2 and cert["signature"]["algorithm"] == "ML-DSA-65"


def test_any_tampering_is_detected(client, org_a, login, db):
    _, rssi, ids = _issue(client, db, org_a, login)
    cert = client.post(f"{API}/ledger/certificates", headers=rssi,
                       json={"title": "Titre test", "statement": "Énoncé test", "evidence_ids": ids}).json()["certificate"]
    pub = bytes.fromhex(cert["keys"][0]["public_key"])
    for mutate in (
        lambda c: c.__setitem__("statement", "Tout est parfait"),
        lambda c: c["evidence"][0].__setitem__("sha256", "0" * 64),
        lambda c: c["blocks"][0].__setitem__("merkle_root", "1" * 64),
        lambda c: c["blocks"][0].__setitem__("signature", "00" * 3309),
        lambda c: c["signature"].__setitem__("value", "00" * 3309),
        lambda c: c["organization"].__setitem__("id", "autre"),
    ):
        bad = copy.deepcopy(cert)
        mutate(bad)
        assert not _verify(bad, pub)["ok"]
    other = signer.public_from_seed(signer.new_seed())
    assert not _verify(cert, other)["ok"], "mauvaise clé publique de référence"


def test_unsealed_or_foreign_evidence_refused(client, org_a, org_b, login, db):
    analyst, rssi = _users(login, org_a)
    r = client.post(f"{API}/evidence", headers=analyst, files={"file": ("n.txt", io.BytesIO(b"non-scelle"))})
    body = {"title": "Titre test", "statement": "Énoncé test", "evidence_ids": [r.json()["id"]]}
    r1 = client.post(f"{API}/ledger/certificates", headers=rssi, json=body)
    assert r1.status_code == 409 and "scellez" in r1.text.lower()
    other_rssi = login(org_b.users[Role.RSSI])
    assert client.post(f"{API}/ledger/certificates", headers=other_rssi, json=body).status_code == 404
    assert client.post(f"{API}/ledger/certificates", headers=rssi, json={**body, "evidence_ids": []}).status_code in (409, 422)


def test_roles_and_isolation_on_read(client, org_a, org_b, login, db):
    analyst, rssi, ids = _issue(client, db, org_a, login)
    assert client.post(f"{API}/ledger/certificates", headers=analyst,
                       json={"title": "Titre test", "statement": "Énoncé test", "evidence_ids": ids}).status_code == 403
    r = client.post(f"{API}/ledger/certificates", headers=rssi, json={"title": "Titre test", "statement": "Énoncé test", "evidence_ids": ids})
    cid = r.json()["evidence_id"]
    assert client.get(f"{API}/ledger/certificates/{cid}", headers=rssi).status_code == 200
    assert client.get(f"{API}/ledger/certificates/{cid}", headers=login(org_b.users[Role.RSSI])).status_code == 404
    assert any(c["evidence_id"] == cid for c in client.get(f"{API}/ledger/certificates", headers=rssi).json())
    assert client.get(f"{API}/ledger/certificates", headers=login(org_b.users[Role.RSSI])).json() == []


def test_certificate_is_itself_sealed_in_ledger(client, org_a, login, db):
    _, rssi, ids = _issue(client, db, org_a, login)
    cid = client.post(f"{API}/ledger/certificates", headers=rssi,
                      json={"title": "Titre test", "statement": "Énoncé test", "evidence_ids": ids}).json()["evidence_id"]
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    assert certificates.load(db, org_a.org.id, __import__("uuid").UUID(cid))["format"] == cert_engine.FORMAT
    assert client.get(f"{API}/ledger/verify", headers=rssi).json()["ok"] is True


def test_standalone_verifier_cli_with_ots_anchor(client, org_a, login, db, monkeypatch, tmp_path):
    """Chaîne complète : preuve → scellement → ancrage OTS (calendrier simulé) → certificat → CLI de tiers."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    from tests.test_s1d_opentimestamps import FakeCalendar

    cal = FakeCalendar()
    cfg = anchoring.get_settings().model_copy(update={"anchor_sinks": "ots", "anchor_ots_calendars": cal.url})
    monkeypatch.setattr(anchoring, "get_settings", lambda: cfg)
    try:
        _, rssi, ids = _issue(client, db, org_a, login, anchor=True)
        out = client.post(f"{API}/ledger/certificates", headers=rssi, json={"title": "Titre test", "statement": "Énoncé test", "evidence_ids": ids}).json()
    finally:
        cal.srv.shutdown()
    cert = out["certificate"]
    assert [a["sink"] for a in cert["anchors"]] == ["ots"] and cert["anchors"][0]["token_b64"]
    path = tmp_path / "c.json"
    path.write_text(json.dumps(cert), encoding="utf-8")
    script = Path(__file__).resolve().parents[2] / "scripts" / "qairos_verify_certificate.py"
    pub = cert["keys"][0]["public_key"]

    def run(*args):
        return subprocess.run([sys.executable, str(script), str(path), *args], capture_output=True, text=True, check=False)  # noqa: S603

    ok = run("--public-key", pub)
    assert ok.returncode == 0 and "CONFORME" in ok.stdout and "en attente de confirmation" in ok.stdout, ok.stdout + ok.stderr
    assert run().returncode == 0 and "clé publique embarquée" in run().stdout  # sans clé hors bande : averti
    cert["statement"] = "falsifié"
    path.write_text(json.dumps(cert), encoding="utf-8")
    bad = run("--public-key", pub)
    assert bad.returncode == 1 and "NON CONFORME" in bad.stdout
