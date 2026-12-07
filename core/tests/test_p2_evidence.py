"""Phase 2 — preuves : dépôt, empreinte, intégrité, téléchargement, rattachements, cloisonnement."""

import hashlib
import io

from app.models import Role

API = "/api/v1"


def _h(login, org, role):
    return login(org.users[role])


def _upload(client, headers, content=b"rapport de test", name="rapport.txt", **data):
    return client.post(
        f"{API}/evidence",
        headers=headers,
        files={"file": (name, io.BytesIO(content), "text/plain")},
        data=data,
    )


def test_upload_computes_sha256_and_downloads_as_attachment(client, org_a, login):
    h = _h(login, org_a, Role.ANALYST)
    r = _upload(client, h, b"abc", "../../etc/passwd")
    assert r.status_code == 201, r.text
    ev = r.json()
    assert ev["sha256"] == hashlib.sha256(b"abc").hexdigest()
    assert ev["original_filename"] == "passwd"  # jamais un chemin
    dl = client.get(f"{API}/evidence/{ev['id']}/download", headers=h)
    assert dl.status_code == 200 and dl.content == b"abc"
    assert dl.headers["content-disposition"].startswith("attachment")
    assert dl.headers["x-content-type-options"] == "nosniff"


def test_same_content_is_stored_once_per_org_but_two_records(client, org_a, login, _evidence_dir):
    h = _h(login, org_a, Role.ANALYST)
    a, b = _upload(client, h, b"identique").json(), _upload(client, h, b"identique").json()
    assert a["id"] != b["id"] and a["sha256"] == b["sha256"]
    files = [p for p in _evidence_dir.rglob("*") if p.is_file()]
    assert len(files) == 1


def test_upload_rejects_oversize(client, org_a, login, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    r = _upload(client, _h(login, org_a, Role.ANALYST), b"x" * (2**20 + 1))
    assert r.status_code == 400


def test_verify_detects_tampering_and_missing_file(client, org_a, login, _evidence_dir):
    h = _h(login, org_a, Role.AUDITOR)
    ev = _upload(client, _h(login, org_a, Role.ANALYST), b"original").json()
    assert client.post(f"{API}/evidence/{ev['id']}/verify", headers=h).json()["ok"] is True
    stored = next(p for p in _evidence_dir.rglob("*") if p.is_file())
    stored.write_bytes(b"falsifie")
    res = client.post(f"{API}/evidence/{ev['id']}/verify", headers=h).json()
    assert res["ok"] is False and res["actual"] != res["expected"]
    stored.unlink()
    assert (
        client.post(f"{API}/evidence/{ev['id']}/verify", headers=h).json()["reason"]
        == "fichier absent"
    )


def test_roles_for_evidence(client, org_a, login):
    assert _upload(client, _h(login, org_a, Role.EXECUTIVE)).status_code == 403
    ev = _upload(client, _h(login, org_a, Role.ANALYST)).json()
    assert (
        client.get(
            f"{API}/evidence/{ev['id']}", headers=_h(login, org_a, Role.EXECUTIVE)
        ).status_code
        == 403
    )
    assert (
        client.get(f"{API}/evidence/{ev['id']}", headers=_h(login, org_a, Role.AUDITOR)).status_code
        == 200
    )


def test_cross_org_evidence_is_404_everywhere(client, org_a, org_b, login):
    ev = _upload(client, _h(login, org_b, Role.ANALYST)).json()
    a = _h(login, org_a, Role.ADMIN)
    for method, url in (
        ("get", f"{API}/evidence/{ev['id']}"),
        ("get", f"{API}/evidence/{ev['id']}/download"),
        ("post", f"{API}/evidence/{ev['id']}/verify"),
        ("get", f"{API}/evidence/{ev['id']}/links"),
    ):
        assert getattr(client, method)(url, headers=a).status_code == 404, url
    assert client.get(f"{API}/evidence", headers=a).json() == []


def test_links_validate_target_and_reject_other_org_objects(client, org_a, org_b, login):
    a = _h(login, org_a, Role.ANALYST)
    asset = client.post(f"{API}/assets", headers=a, json={"name": "SRV1", "type": "it"}).json()
    asset_b = client.post(
        f"{API}/assets", headers=_h(login, org_b, Role.ANALYST), json={"name": "SRVB", "type": "it"}
    ).json()
    ev = _upload(client, a).json()
    ok = client.post(
        f"{API}/evidence/{ev['id']}/links",
        headers=a,
        json={"entity_type": "asset", "entity_id": asset["id"]},
    )
    assert ok.status_code == 201, ok.text
    again = client.post(
        f"{API}/evidence/{ev['id']}/links",
        headers=a,
        json={"entity_type": "asset", "entity_id": asset["id"]},
    )
    assert again.status_code == 200 and again.json()["id"] == ok.json()["id"]  # idempotent
    assert (
        client.post(
            f"{API}/evidence/{ev['id']}/links",
            headers=a,
            json={"entity_type": "asset", "entity_id": asset_b["id"]},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/evidence/{ev['id']}/links",
            headers=a,
            json={"entity_type": "nope", "entity_id": asset["id"]},
        ).status_code
        == 400
    )
    found = client.get(
        f"{API}/evidence", headers=a, params={"entity_type": "asset", "entity_id": asset["id"]}
    ).json()
    assert [e["id"] for e in found] == [ev["id"]]
    assert (
        client.delete(f"{API}/evidence/{ev['id']}/links/{ok.json()['id']}", headers=a).status_code
        == 204
    )


def test_evidence_actions_are_audited(client, org_a, login):
    _upload(client, _h(login, org_a, Role.ANALYST))
    log = client.get(f"{API}/audit-log", headers=_h(login, org_a, Role.ADMIN)).json()
    assert any(e["action"] == "evidence.upload" for e in log)
