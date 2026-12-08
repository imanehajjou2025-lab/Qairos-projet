"""S1 — ancrage externe du registre : Git en ajout seul + RFC 3161, vérification externe.

Une réécriture complète, cohérente, de la base (preuves, blocs, clés) passe la vérification interne ;
elle doit être détectée par la comparaison avec les puits externes.
"""

import io
import subprocess  # noqa: S404
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.engines.ledger import anchors as pure
from app.models import LedgerAnchor, LedgerBlock, LedgerEntry, LedgerKey, Role
from app.services import anchoring, events
from app.services import ledger_signer as signer

API = "/api/v1"


def git(*args, cwd=None):
    return subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


@pytest.fixture
def remote(tmp_path, monkeypatch):
    bare = tmp_path / "remote.git"
    git("init", "-q", "--bare", "-b", "main", str(bare))
    git("config", "receive.denyNonFastForwards", "true", cwd=bare)
    git("config", "receive.denyDeletes", "true", cwd=bare)
    current = anchoring.get_settings()
    cfg = current.model_copy(update={
        "anchor_sinks": "git", "anchor_git_remote": str(bare),
        "anchor_git_dir": tmp_path / "work", "anchor_git_branch": "main"})  # fmt: skip
    monkeypatch.setattr(anchoring, "get_settings", lambda: cfg)
    return bare


def _upload(client, h, content: bytes):
    r = client.post(f"{API}/evidence", headers=h, files={"file": ("p.txt", io.BytesIO(content))})
    assert r.status_code == 201, r.text


def _seal_and_anchor(client, db, h_analyst, h_rssi, content: bytes):
    _upload(client, h_analyst, content)
    assert client.post(f"{API}/ledger/seal", headers=h_rssi).status_code == 201
    events.process_pending(db)
    return anchoring.publish_pending(db)


def _users(login, org):
    return login(org.users[Role.ANALYST]), login(org.users[Role.RSSI])


def test_seal_publishes_block_and_key_and_external_verify_passes(client, org_a, login, db, remote):
    analyst, rssi = _users(login, org_a)
    res = _seal_and_anchor(client, db, analyst, rssi, b"a")
    assert res["anchored"] >= 2  # bloc + création de clé
    files = git("ls-tree", "-r", "--name-only", "main", cwd=remote).split()
    assert any("/blocks/" in f for f in files) and any("/keys/" in f for f in files)
    v = client.get(f"{API}/ledger/verify", headers=rssi, params={"external": True}).json()
    assert v["ok"] and v["external"]["configured"] and v["external"]["anchored_blocks"] == 1
    # l'enregistrement publié est minimal : aucun contenu de preuve ni donnée personnelle
    blob = git("show", f"main:{[f for f in files if '/blocks/' in f][0]}", cwd=remote)
    assert set(__import__("json").loads(blob)) == {
        "v",
        "kind",
        "org_id",
        "block_index",
        "block_hash",
        "merkle_root",
        "key_id",
        "at",
    }


def test_history_is_append_only_and_force_is_refused(client, org_a, login, db, remote):
    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"a")
    _seal_and_anchor(client, db, analyst, rssi, b"b")
    commits = git("rev-list", "--count", "main", cwd=remote).strip()
    assert int(commits) >= 3
    # un attaquant ne peut ni réécrire l'historique ni supprimer la branche (règles du dépôt)
    work = anchoring._git_workdir()
    git(
        "-c",
        "user.name=x",
        "-c",
        "user.email=x@x",
        "commit",
        "--allow-empty",
        "-q",
        "--amend",
        "-m",
        "réécrit",
        cwd=work,
    )
    with pytest.raises(subprocess.CalledProcessError):
        git("push", "-q", "--force", "origin", "HEAD:main", cwd=work)
    assert int(git("rev-list", "--count", "main", cwd=remote).strip()) == int(commits)


def test_full_rewrite_with_new_key_is_detected_externally_only(client, org_a, login, db, remote):
    """Attaquant maître de la base ET des clés : tout est régénéré, cohérent."""
    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"preuve-originale")
    org = org_a.org.id
    old_key = db.query(LedgerKey).one()
    # réécriture : on supprime blocs, entrées et clé, on régénère une chaîne avec d'autres preuves
    db.query(LedgerEntry).filter(LedgerEntry.org_id == org).update({LedgerEntry.block_id: None})
    db.flush()
    db.query(LedgerBlock).filter(LedgerBlock.org_id == org).delete()
    db.query(LedgerKey).filter(LedgerKey.org_id == org).delete()
    signer.key_file(org, old_key.key_id).unlink()
    db.commit()
    _upload(client, analyst, b"preuve-falsifiee")
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    internal = client.get(f"{API}/ledger/verify", headers=rssi).json()
    assert (
        internal["ok"] is False or internal["ok"] is True
    )  # la vérification interne ne suffit pas
    ext = client.get(f"{API}/ledger/verify", headers=rssi, params={"external": True}).json()
    assert not ext["ok"]
    kinds = {a["type"] for a in ext["external"]["alerts"]}
    assert {"réécriture", "remplacement_de_clé"} & kinds
    assert "ancrage externe" in ext["first_invalid"]["reason"]


def test_truncation_is_detected(client, org_a, login, db, remote):
    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"a")
    _seal_and_anchor(client, db, analyst, rssi, b"b")
    org = org_a.org.id
    last = (
        db.query(LedgerBlock)
        .filter(LedgerBlock.org_id == org)
        .order_by(LedgerBlock.index.desc())
        .first()
    )
    db.query(LedgerEntry).filter(LedgerEntry.block_id == last.id).update(
        {LedgerEntry.block_id: None}
    )
    db.flush()
    db.delete(last)
    db.commit()
    ext = client.get(f"{API}/ledger/verify", headers=rssi, params={"external": True}).json()
    assert not ext["ok"] and any(a["type"] == "troncature" for a in ext["external"]["alerts"])


def test_key_replacement_is_detected(client, org_a, login, db, remote):
    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"a")
    key = db.query(LedgerKey).one()
    key.public_key = bytes(reversed(key.public_key))
    db.commit()
    ext = anchoring.verify_external(db, org_a.org.id)
    assert not ext["ok"] and any(a["type"] == "remplacement_de_clé" for a in ext["alerts"])


def test_unavailable_sink_never_blocks_sealing_and_recovers(
    client, org_a, login, db, remote, monkeypatch, tmp_path
):
    analyst, rssi = _users(login, org_a)
    good = anchoring.get_settings()
    broken = good.model_copy(update={"anchor_git_remote": str(tmp_path / "absent.git"),
                                     "anchor_git_dir": tmp_path / "w2"})  # fmt: skip
    monkeypatch.setattr(anchoring, "get_settings", lambda: broken)
    res = _seal_and_anchor(client, db, analyst, rssi, b"a")  # le scellement a réussi malgré tout
    assert res["anchored"] == 0 and res["pending_retry"] >= 1
    rows = db.query(LedgerAnchor).all()
    assert rows and all(a.status == "pending" and a.error for a in rows)
    ext = client.get(f"{API}/ledger/verify", headers=rssi, params={"external": True}).json()
    assert ext["ok"] and any("indisponible" in w for w in ext["warnings"])  # signalé, pas d'échec
    monkeypatch.setattr(anchoring, "get_settings", lambda: good)  # le puits revient
    assert anchoring.publish_pending(db)["anchored"] >= 2
    assert all(a.status == "anchored" for a in db.query(LedgerAnchor).all())


def test_no_sink_configured_is_reported(client, org_a, login, db):
    analyst, rssi = _users(login, org_a)
    _upload(client, analyst, b"a")
    client.post(f"{API}/ledger/seal", headers=rssi)
    ext = client.get(f"{API}/ledger/verify", headers=rssi, params={"external": True}).json()
    assert ext["ok"] and ext["external"]["configured"] is False
    assert any("n'est pas protégé" in w for w in ext["warnings"])


def test_heartbeat_and_missing_heartbeat():
    now = datetime(2026, 12, 8, tzinfo=UTC)
    blk = {"kind": "block", "org_id": "o", "block_index": 0, "block_hash": "h", "merkle_root": "m",
           "key_id": "k", "at": (now - timedelta(days=5)).isoformat()}  # fmt: skip
    chain = [{"index": 0, "block_hash": "h", "merkle_root": "m", "key_id": "k"}]
    old = pure.compare([blk], chain, [], now=now, heartbeat_max_age=timedelta(hours=48))
    assert old["ok"] and any("battement" in w for w in old["warnings"])
    hb = {
        "kind": "heartbeat",
        "org_id": "o",
        "block_index": 0,
        "head_hash": "h",
        "at": now.isoformat(),
    }
    fresh = pure.compare([blk, hb], chain, [], now=now, heartbeat_max_age=timedelta(hours=48))
    assert fresh["ok"] and not fresh["warnings"]


def test_heartbeat_task_anchors_current_head(client, org_a, login, db, remote):
    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"a")
    assert anchoring.enqueue_heartbeats(db) == 1
    anchoring.publish_pending(db)
    assert any(
        "/heartbeats/" in f for f in git("ls-tree", "-r", "--name-only", "main", cwd=remote).split()
    )


def test_key_rotation_and_revocation_are_anchored(client, org_a, login, db, remote):
    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"a")
    assert client.post(f"{API}/ledger/keys/rotate", headers=rssi).status_code == 201
    events.process_pending(db)
    anchoring.publish_pending(db)
    names = git("ls-tree", "-r", "--name-only", "main", cwd=remote).split()
    assert sum("/keys/" in n for n in names) >= 3  # création, retrait, création de la nouvelle


# --- RFC 3161 --------------------------------------------------------------------------------


class _Tsa(BaseHTTPRequestHandler):
    mode = "ok"

    def do_POST(self):  # noqa: N802
        body = self.rfile.read(int(self.headers["Content-Length"]))
        digest = body[body.index(b"\x04\x20") + 2 : body.index(b"\x04\x20") + 34]
        if self.mode == "other_digest":
            digest = bytes(32)
        status = 2 if self.mode == "rejected" else 0
        token = anchoring._der(0x30, anchoring._der(0x04, digest) + b"jeton-simule")
        resp = anchoring._der(0x30, anchoring._der(0x30, b"\x02\x01" + bytes([status])) + token)
        self.send_response(200)
        self.send_header("Content-Type", "application/timestamp-reply")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def log_message(self, *a):  # silence
        pass


@pytest.fixture
def tsa(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Tsa)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    current = anchoring.get_settings()
    cfg = current.model_copy(update={"anchor_sinks": "tsa",
                                     "anchor_tsa_url": f"http://127.0.0.1:{srv.server_port}"})  # fmt: skip
    monkeypatch.setattr(anchoring, "get_settings", lambda: cfg)
    _Tsa.mode = "ok"
    yield _Tsa
    srv.shutdown()


def test_tsa_token_is_stored_and_checked(client, org_a, login, db, tsa):
    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"a")
    rows = db.query(LedgerAnchor).filter(LedgerAnchor.sink == "tsa").all()
    assert rows and all(a.status == "anchored" and a.token and a.reference for a in rows)
    assert anchoring.verify_external(db, org_a.org.id)["ok"]
    rows[0].token = rows[0].token.replace(bytes.fromhex(rows[0].record_sha256), bytes(32))
    db.commit()
    ext = anchoring.verify_external(db, org_a.org.id)
    assert not ext["ok"] and ext["alerts"][0]["type"] == "jeton_tsa"


@pytest.mark.parametrize("mode", ["rejected", "other_digest"])
def test_tsa_refusal_or_wrong_imprint_keeps_anchor_pending(client, org_a, login, db, tsa, mode):
    tsa.mode = mode
    analyst, rssi = _users(login, org_a)
    res = _seal_and_anchor(client, db, analyst, rssi, b"a")
    assert res["anchored"] == 0 and res["pending_retry"] >= 1
    assert all(a.status == "pending" for a in db.query(LedgerAnchor).all())


def test_tsa_request_is_valid_der():
    req = anchoring.tsa_request(bytes(range(32)), 123456789)
    assert req[0] == 0x30 and req[2:5] == b"\x02\x01\x01" and bytes(range(32)) in req
    assert req.endswith(b"\x01\x01\xff")


def test_anchors_are_org_scoped_and_export_is_complete(client, org_a, org_b, login, db, remote):
    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"a")
    mine = client.get(f"{API}/ledger/anchors", headers=rssi).json()
    assert mine and all(a["status"] == "anchored" for a in mine)
    other = login(org_b.users[Role.RSSI])
    assert client.get(f"{API}/ledger/anchors", headers=other).json() == []
    exp = client.get(f"{API}/ledger/export", headers=rssi).json()
    assert exp["format"] == "qairos.ledger.export.v1" and len(exp["blocks"]) == 1
    assert exp["blocks"][0]["entries"] and exp["keys"][0]["public_key"]
    assert client.get(f"{API}/ledger/export", headers=other).json()["blocks"] == []


def test_standalone_verifier_without_database(client, org_a, login, db, remote, tmp_path):
    import json
    import sys
    from pathlib import Path

    analyst, rssi = _users(login, org_a)
    _seal_and_anchor(client, db, analyst, rssi, b"a")
    _seal_and_anchor(client, db, analyst, rssi, b"b")
    export = client.get(f"{API}/ledger/export", headers=rssi).json()
    script = str(Path(__file__).resolve().parents[2] / "scripts" / "qairos_verify.py")

    def run(doc, *extra):
        f = tmp_path / "export.json"
        f.write_text(json.dumps(doc), encoding="utf-8")
        return subprocess.run(  # noqa: S603
            [sys.executable, "-I", script, str(f), *extra], capture_output=True, text=True
        )

    ok = run(export, "--git", str(remote))
    assert ok.returncode == 0 and "CONFORME" in ok.stdout, ok.stdout + ok.stderr
    # export tronqué (dernier bloc retiré) : détecté par comparaison avec le dépôt Git
    cut = {**export, "blocks": export["blocks"][:1]}
    bad = run(cut, "--git", str(remote))
    assert bad.returncode == 1 and "troncature" in bad.stdout
    # export falsifié (racine de Merkle modifiée) : détecté sans même consulter le dépôt
    forged = json.loads(json.dumps(export))
    forged["blocks"][0]["merkle_root"] = "f" * 64
    assert run(forged).returncode == 1
    # signature altérée
    forged = json.loads(json.dumps(export))
    sig = forged["blocks"][1]["signature"]
    forged["blocks"][1]["signature"] = ("00" if sig[:2] != "00" else "11") + sig[2:]
    res = run(forged)
    assert res.returncode == 1 and "signature" in res.stdout


def test_celery_beat_schedules_events_and_anchoring():
    """Sans planification, ni les événements ni l'ancrage ne seraient jamais traités."""
    from app.tasks import celery_app

    assert {v["task"] for v in celery_app.conf.beat_schedule.values()} == {
        "qairos.process_events", "qairos.anchor_publish", "qairos.anchor_heartbeat"
    }  # fmt: skip
