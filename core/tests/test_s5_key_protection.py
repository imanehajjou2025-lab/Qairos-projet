"""S5 — protection des graines du registre au repos (passphrase), refus en production sans elle."""

import io
import uuid

import pytest
from pydantic import SecretStr

from app.models import Role
from app.services import ledger_signer as signer

API = "/api/v1"
PASS = "une-passphrase-assez-longue-1"


def _settings(monkeypatch, **changes):
    current = signer.get_settings()
    monkeypatch.setattr(signer, "get_settings", lambda: current.model_copy(update=changes))


def _upload(client, h, content: bytes):
    r = client.post(f"{API}/evidence", headers=h, files={"file": ("p.txt", io.BytesIO(content))})
    assert r.status_code == 201, r.text


def test_encrypted_seed_roundtrip_and_not_readable_from_disk(client, org_a, login, db, monkeypatch):
    _settings(monkeypatch, ledger_key_passphrase=SecretStr(PASS))
    analyst, rssi = login(org_a.users[Role.ANALYST]), login(org_a.users[Role.RSSI])
    _upload(client, analyst, b"a")
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    key_id = client.get(f"{API}/ledger/public-key", headers=rssi).json()["key_id"]
    blob = signer.key_file(org_a.org.id, key_id).read_bytes()
    seed = signer.load_seed(org_a.org.id, key_id)
    assert blob.startswith(signer.MAGIC) and seed not in blob and len(seed) == 32
    assert hashlib_sha(signer.public_from_seed(seed)) == key_id  # même clé que celle annoncée
    _upload(client, analyst, b"b")  # on continue de signer avec la graine chiffrée
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    assert client.get(f"{API}/ledger/verify", headers=rssi).json()["ok"]


def hashlib_sha(b: bytes) -> str:
    import hashlib

    return hashlib.sha256(b).hexdigest()


def test_wrong_passphrase_or_tampered_file_refuses_to_sign_cleanly(
    client, org_a, login, db, monkeypatch
):
    _settings(monkeypatch, ledger_key_passphrase=SecretStr(PASS))
    analyst, rssi = login(org_a.users[Role.ANALYST]), login(org_a.users[Role.RSSI])
    _upload(client, analyst, b"a")
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    key_id = client.get(f"{API}/ledger/public-key", headers=rssi).json()["key_id"]
    path = signer.key_file(org_a.org.id, key_id)
    good = path.read_bytes()
    _upload(client, analyst, b"b")
    # mauvaise passphrase
    _settings(monkeypatch, ledger_key_passphrase=SecretStr("une-autre-passphrase-longue"))
    r = client.post(f"{API}/ledger/seal", headers=rssi)
    assert r.status_code == 503 and "Passphrase" in r.json()["detail"]
    # passphrase absente
    _settings(monkeypatch, ledger_key_passphrase=None)
    r = client.post(f"{API}/ledger/seal", headers=rssi)
    assert r.status_code == 503 and "LEDGER_KEY_PASSPHRASE" in r.json()["detail"]
    # fichier altéré (un octet)
    _settings(monkeypatch, ledger_key_passphrase=SecretStr(PASS))
    path.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 503
    # la copie d'un fichier de clé d'une autre organisation/clé ne se déchiffre pas (AAD)
    other = signer.key_file(uuid.uuid4(), "f" * 64)
    other.write_bytes(good)
    with pytest.raises(signer.SignerUnavailableError):
        signer.load_seed(uuid.UUID(other.name.split(".")[0]), "f" * 64)
    other.unlink()
    path.write_bytes(good)
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201


def test_plaintext_seed_is_converted_and_keeps_the_same_key(client, org_a, login, db, monkeypatch):
    analyst, rssi = login(org_a.users[Role.ANALYST]), login(org_a.users[Role.RSSI])
    _upload(client, analyst, b"a")
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201  # clé en clair (dev)
    key_id = client.get(f"{API}/ledger/public-key", headers=rssi).json()["key_id"]
    path = signer.key_file(org_a.org.id, key_id)
    plain = path.read_bytes()
    assert len(plain) == 32
    assert signer.protect_file(org_a.org.id, key_id, PASS) == "protected"
    assert signer.protect_file(org_a.org.id, key_id, PASS) == "already"
    assert not path.with_suffix(".key.new").exists() and plain not in path.read_bytes()
    _settings(monkeypatch, ledger_key_passphrase=SecretStr(PASS))
    assert signer.load_seed(org_a.org.id, key_id) == plain
    _upload(client, analyst, b"b")
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    assert client.get(f"{API}/ledger/verify", headers=rssi).json()["ok"]


def test_production_requires_passphrase_and_refuses_plaintext(client, org_a, login, db, monkeypatch):
    analyst, rssi = login(org_a.users[Role.ANALYST]), login(org_a.users[Role.RSSI])
    _upload(client, analyst, b"a")
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    key_id = client.get(f"{API}/ledger/public-key", headers=rssi).json()["key_id"]
    _settings(monkeypatch, environment="prod", ledger_key_passphrase=None)
    monkeypatch.setattr(signer, "production_ready", lambda: True)
    monkeypatch.setattr(signer, "backend_name", lambda: "cryptography")
    with pytest.raises(signer.SignerUnavailableError, match="obligatoire"):
        signer.write_seed(org_a.org.id, "a" * 64, b"\x01" * 32)
    with pytest.raises(signer.SignerUnavailableError, match="clair refusée"):
        signer.load_seed(org_a.org.id, key_id)


def _sealed(client, org_a, login):
    analyst, rssi = login(org_a.users[Role.ANALYST]), login(org_a.users[Role.RSSI])
    _upload(client, analyst, b"avant")
    b0 = client.post(f"{API}/ledger/seal", headers=rssi).json()
    return analyst, rssi, b0


def test_reattestation_after_revocation_clears_the_warning(client, org_a, login, db):
    analyst, rssi, b0 = _sealed(client, org_a, login)
    r = client.post(f"{API}/ledger/keys/{b0['key_id']}/revoke", headers=rssi,
                    json={"reason": "poste administrateur compromis"})  # fmt: skip
    assert r.status_code == 200
    v = client.get(f"{API}/ledger/verify", headers=rssi).json()
    assert v["ok"] and any("réattester" in w for w in v["warnings"])
    # seul un humain habilité réattesté ; l'analyste est refusé
    assert client.post(f"{API}/ledger/keys/{b0['key_id']}/reattest", headers=analyst).status_code == 403
    done = client.post(f"{API}/ledger/keys/{b0['key_id']}/reattest", headers=rssi)
    assert done.status_code == 201, done.text
    assert done.json()["blocks_attested"] == 1
    assert done.json()["attested_by_key_id"] != b0["key_id"]
    v = client.get(f"{API}/ledger/verify", headers=rssi).json()
    assert v["ok"] and not any("réattester" in w for w in v["warnings"]), v
    # déjà fait : on ne réattesté pas deux fois ; une clé active n'a rien à réattester
    assert client.post(f"{API}/ledger/keys/{b0['key_id']}/reattest", headers=rssi).status_code == 409
    active = [k for k in client.get(f"{API}/ledger/keys", headers=rssi).json() if k["status"] == "active"]
    assert client.post(f"{API}/ledger/keys/{active[0]['key_id']}/reattest", headers=rssi).status_code == 409


def test_forged_attestation_by_a_revoked_key_does_not_count(client, org_a, login, db):
    """Une attestation scellée par une clé elle-même révoquée ne rétablit rien."""
    analyst, rssi, b0 = _sealed(client, org_a, login)
    client.post(f"{API}/ledger/keys/{b0['key_id']}/revoke", headers=rssi,
                json={"reason": "poste administrateur compromis"})  # fmt: skip
    from app.services import ledger_keys

    assert ledger_keys.attested_block_hashes(db, org_a.org.id) == {}


def test_rotation_due_alert(client, org_a, login, db, monkeypatch):
    analyst, rssi, b0 = _sealed(client, org_a, login)
    keys = client.get(f"{API}/ledger/keys", headers=rssi).json()
    assert keys[0]["rotation_due"] is False and keys[0]["max_age_days"] == 365
    from app.api import ledger as ledger_api

    current = ledger_api.__dict__.get("get_settings")
    assert current is None  # la valeur vient de la configuration, importée à l'appel
    import app.config as cfg

    changed = cfg.get_settings().model_copy(update={"ledger_key_rotation_days": 1})
    monkeypatch.setattr(cfg, "get_settings", lambda: changed)
    from datetime import UTC, datetime, timedelta

    from app.models import LedgerKey

    row = db.query(LedgerKey).one()
    row.created_at = datetime.now(UTC) - timedelta(days=3)
    db.commit()
    assert client.get(f"{API}/ledger/keys", headers=rssi).json()[0]["rotation_due"] is True
