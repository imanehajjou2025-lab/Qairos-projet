"""Phase 3E — registre de preuves : Merkle, chaînage, signature ML-DSA-65, altérations détectées."""

import io

import pytest

from app.engines.ledger import inclusion_proof, merkle_root, verify_inclusion
from app.models import LedgerBlock, Role
from app.services import ledger_signer

API = "/api/v1"


def _h(login, org, role):
    return login(org.users[role])


def _upload(client, h, content: bytes, name="p.txt"):
    r = client.post(
        f"{API}/evidence", headers=h, files={"file": (name, io.BytesIO(content), "text/plain")}
    )
    assert r.status_code == 201, r.text
    return r.json()


# --- Moteur pur ------------------------------------------------------------------------


def test_merkle_root_and_inclusion_proofs_for_any_size():
    for n in (1, 2, 3, 4, 5, 7, 8, 13):
        shas = [f"{i:064x}" for i in range(n)]
        root = merkle_root(shas)
        for i in range(n):
            assert verify_inclusion(shas[i], inclusion_proof(shas, i), root)
        assert not verify_inclusion(f"{n + 1:064x}", inclusion_proof(shas, 0), root)
    assert merkle_root(["0" * 64, "1" * 64]) != merkle_root(["1" * 64, "0" * 64])  # l'ordre compte
    with pytest.raises(ValueError):
        merkle_root([])


def test_ml_dsa_65_signature_sizes_and_tamper_detection():
    pk, sk = ledger_signer._keygen()
    assert len(pk) == 1952  # taille FIPS 204 ML-DSA-65
    sig = ledger_signer.sign(sk, b"bloc")
    assert len(sig) == 3309 and ledger_signer.verify(pk, b"bloc", sig)
    assert not ledger_signer.verify(pk, b"blo\x00", sig)
    assert not ledger_signer.verify(pk, b"bloc", sig[:-1] + bytes([sig[-1] ^ 1]))
    assert not ledger_signer.verify(pk, b"bloc", b"court")


# --- API -------------------------------------------------------------------------------


def test_seal_and_verify_chain_of_blocks(client, org_a, login):
    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 409  # rien à sceller
    _upload(client, analyst, b"un")
    _upload(client, analyst, b"deux")
    b0 = client.post(f"{API}/ledger/seal", headers=rssi).json()
    assert b0["index"] == 0 and b0["prev_hash"] == "0" * 64 and b0["entries_count"] == 2
    _upload(client, analyst, b"trois")
    b1 = client.post(f"{API}/ledger/seal", headers=rssi).json()
    assert b1["index"] == 1 and b1["prev_hash"] == b0["block_hash"]
    v = client.get(f"{API}/ledger/verify", headers=rssi).json()
    assert (
        v["ok"]
        and v["blocks_checked"] == 2
        and v["entries_checked"] == 3
        and v["pending_entries"] == 0
    )
    pk = client.get(f"{API}/ledger/public-key", headers=rssi).json()
    assert pk["algorithm"] == "ML-DSA-65" and len(bytes.fromhex(pk["public_key"])) == 1952
    entry = client.get(f"{API}/ledger/entries", headers=rssi, params={"pending": False}).json()[0]
    proof = client.get(f"{API}/ledger/entries/{entry['id']}/proof", headers=rssi).json()
    assert proof["valid"] and proof["block_index"] == 0


def test_modified_evidence_file_is_located(client, org_a, login, _evidence_dir):
    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    _upload(client, analyst, b"ok")
    ev = _upload(client, analyst, b"a falsifier")
    client.post(f"{API}/ledger/seal", headers=rssi)
    (_evidence_dir / str(org_a.org.id) / ev["sha256"][:2] / ev["sha256"]).write_bytes(b"falsifie")
    v = client.get(f"{API}/ledger/verify", headers=rssi).json()
    assert not v["ok"] and v["first_invalid"]["block_index"] == 0
    assert v["first_invalid"]["entry_id"] and "altéré" in v["first_invalid"]["reason"]


def test_tampered_block_fields_are_detected(client, org_a, login, db):
    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    for i in range(3):
        _upload(client, analyst, f"p{i}".encode())
        client.post(f"{API}/ledger/seal", headers=rssi)
    assert client.get(f"{API}/ledger/verify", headers=rssi).json()["ok"]
    blocks = db.query(LedgerBlock).order_by(LedgerBlock.index).all()

    def verify():
        db.expire_all()
        return client.get(f"{API}/ledger/verify", headers=rssi).json()

    # 1. signature altérée (bloc 1)
    sig = blocks[1].signature
    blocks[1].signature = sig[:-1] + bytes([sig[-1] ^ 1])
    db.commit()
    r = verify()
    assert (
        not r["ok"]
        and r["first_invalid"]["block_index"] == 1
        and "signature" in r["first_invalid"]["reason"]
    )
    blocks[1].signature = sig
    # 2. racine de Merkle modifiée (bloc 2)
    root = blocks[2].merkle_root
    blocks[2].merkle_root = "f" * 64
    db.commit()
    r = verify()
    assert (
        not r["ok"]
        and r["first_invalid"]["block_index"] == 2
        and "Merkle" in r["first_invalid"]["reason"]
    )
    blocks[2].merkle_root = root
    # 3. chaînage rompu
    prev = blocks[1].prev_hash
    blocks[1].prev_hash = "a" * 64
    db.commit()
    r = verify()
    assert (
        not r["ok"]
        and r["first_invalid"]["block_index"] == 1
        and "chaînage" in r["first_invalid"]["reason"]
    )
    blocks[1].prev_hash = prev
    db.commit()
    assert verify()["ok"]
    # 4. bloc supprimé : discontinuité
    db.query(type(blocks[1])).filter_by(id=blocks[1].id).update({"index": 5})
    db.commit()
    r = verify()
    assert not r["ok"]


def test_deleted_evidence_is_detected(client, org_a, login, db):
    from app.models import Evidence

    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    ev = _upload(client, analyst, b"x")
    client.post(f"{API}/ledger/seal", headers=rssi)
    db.query(Evidence).filter_by(id=ev["id"]).delete()
    db.commit()
    v = client.get(f"{API}/ledger/verify", headers=rssi).json()
    assert not v["ok"] and "supprimée" in v["first_invalid"]["reason"]


def test_ledger_roles_isolation_and_ai(client, org_a, org_b, login):
    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    _upload(client, analyst, b"x")
    assert client.post(f"{API}/ledger/seal", headers=analyst).status_code == 403
    assert (
        client.post(f"{API}/ledger/seal", headers=_h(login, org_a, Role.EXECUTIVE)).status_code
        == 403
    )
    assert (
        client.get(f"{API}/ledger/verify", headers=_h(login, org_a, Role.AUDITOR)).status_code
        == 200
    )
    client.post(f"{API}/ledger/seal", headers=rssi)
    b = _h(login, org_b, Role.RSSI)
    assert client.get(f"{API}/ledger/blocks", headers=b).json() == []
    assert client.get(f"{API}/ledger/verify", headers=b).json()["blocks_checked"] == 0
    assert client.get(f"{API}/ledger/public-key", headers=b).status_code == 404
    entry = client.get(f"{API}/ledger/entries", headers=rssi).json()[0]
    assert client.get(f"{API}/ledger/entries/{entry['id']}/proof", headers=b).status_code == 404
    admin = _h(login, org_a, Role.ADMIN)
    uid = client.post(
        f"{API}/users",
        headers=admin,
        json={"email": "ia@a.ma", "full_name": "IA", "role": "ai_service"},
    ).json()["id"]
    tok = client.post(f"{API}/users/{uid}/service-token", headers=admin, json={"days": 1}).json()[
        "access_token"
    ]
    assert (
        client.post(f"{API}/ledger/seal", headers={"Authorization": f"Bearer {tok}"}).status_code
        == 403
    )


def test_each_org_has_its_own_signing_key(client, org_a, org_b, login):
    for org in (org_a, org_b):
        _upload(client, _h(login, org, Role.ANALYST), b"meme contenu")
        client.post(f"{API}/ledger/seal", headers=_h(login, org, Role.RSSI))
    ka = client.get(f"{API}/ledger/public-key", headers=_h(login, org_a, Role.RSSI)).json()[
        "public_key"
    ]
    kb = client.get(f"{API}/ledger/public-key", headers=_h(login, org_b, Role.RSSI)).json()[
        "public_key"
    ]
    assert ka != kb


# --- Vérifications Phase 3 bis : conformité FIPS 204, robustesse du registre -----------------


def _openssl_mldsa():
    import shutil
    import subprocess

    exe = shutil.which("openssl")
    if not exe:
        return None
    probe = subprocess.run(  # noqa: S603
        [exe, "list", "-signature-algorithms"], capture_output=True, text=True, check=False
    )
    return exe if "ML-DSA-65" in probe.stdout + probe.stderr else None


@pytest.mark.skipif(_openssl_mldsa() is None, reason="OpenSSL >= 3.5 (ML-DSA) indisponible")
def test_ml_dsa_interoperability_with_openssl(tmp_path):
    """Implémentation indépendante (OpenSSL 3.5) : signatures vérifiées dans les deux sens."""
    import subprocess

    exe = _openssl_mldsa()

    def run(*args):
        subprocess.run([exe, *args], check=True, capture_output=True, cwd=tmp_path)  # noqa: S603

    # OpenSSL signe, notre vérificateur valide
    run("genpkey", "-algorithm", "ML-DSA-65", "-out", "k.pem")
    run("pkey", "-in", "k.pem", "-pubout", "-outform", "DER", "-out", "pub.der")
    (tmp_path / "m.bin").write_bytes(b"bloc-de-test")
    run("pkeyutl", "-sign", "-inkey", "k.pem", "-in", "m.bin", "-out", "s.bin")
    pub = (tmp_path / "pub.der").read_bytes()[-1952:]
    assert ledger_signer.verify(pub, b"bloc-de-test", (tmp_path / "s.bin").read_bytes())
    # notre signataire signe, OpenSSL valide
    pk, sk = ledger_signer._keygen()
    sig = ledger_signer.sign(sk, b"hello")
    spki_prefix = bytes.fromhex("308207b2300b0609608648016503040312038207a100")  # OID ML-DSA-65
    (tmp_path / "p2.der").write_bytes(spki_prefix + pk)
    (tmp_path / "h.bin").write_bytes(b"hello")
    (tmp_path / "s2.bin").write_bytes(sig)
    run("pkey", "-pubin", "-inform", "DER", "-in", "p2.der", "-out", "p2.pem")
    run("pkeyutl", "-verify", "-pubin", "-inkey", "p2.pem", "-in", "h.bin", "-sigfile", "s2.bin")


def test_signature_is_bound_to_key_and_message():
    pk1, sk1 = ledger_signer._keygen()
    pk2, _ = ledger_signer._keygen()
    sig = ledger_signer.sign(sk1, b"m")
    assert ledger_signer.verify(pk1, b"m", sig)
    assert not ledger_signer.verify(pk2, b"m", sig)  # autre clé publique
    assert not ledger_signer.verify(pk1[:-1], b"m", sig)  # clé tronquée
    assert not ledger_signer.verify(pk1, b"", sig)


def test_private_key_file_and_no_silent_regeneration(client, org_a, login, db):
    import os
    import stat

    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    _upload(client, analyst, b"a")
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    key_id = client.get(f"{API}/ledger/public-key", headers=rssi).json()["key_id"]
    path = ledger_signer.key_file(org_a.org.id, key_id)
    assert path.exists() and len(path.read_bytes()) == 32  # graine FIPS 204 (ξ)
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    path.unlink()  # perte de la clé privée
    _upload(client, analyst, b"b")
    r = client.post(f"{API}/ledger/seal", headers=rssi)
    assert r.status_code == 409 and "introuvable" in r.json()["detail"]
    assert not path.exists()  # aucune clé régénérée en silence
    assert client.get(f"{API}/ledger/verify", headers=rssi).json()[
        "ok"
    ]  # l'historique reste vérifiable


def test_reordering_and_insertion_are_detected(client, org_a, login, db):
    from app.models import LedgerEntry

    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    for c in (b"1", b"2", b"3"):
        _upload(client, analyst, c)
    client.post(f"{API}/ledger/seal", headers=rssi)
    entries = db.query(LedgerEntry).order_by(LedgerEntry.position).all()

    def verify():
        db.expire_all()
        return client.get(f"{API}/ledger/verify", headers=rssi).json()

    assert verify()["ok"]
    # réorganisation de deux preuves dans le bloc
    a, b = entries[0], entries[1]
    pa, pb = a.position, b.position
    a.position, b.position = 99, pa
    db.flush()
    b.position, a.position = pa, pb
    db.query(LedgerEntry).filter_by(id=a.id).update({"position": pb})
    db.query(LedgerEntry).filter_by(id=b.id).update({"position": pa})
    db.commit()
    r = verify()
    assert not r["ok"] and "Merkle" in r["first_invalid"]["reason"]
    db.query(LedgerEntry).filter_by(id=a.id).update({"position": pa})
    db.query(LedgerEntry).filter_by(id=b.id).update({"position": pb})
    db.commit()
    assert verify()["ok"]
    # suppression d'une entrée du bloc
    db.query(LedgerEntry).filter_by(id=entries[2].id).update({"block_id": None})
    db.commit()
    r = verify()
    assert not r["ok"] and "nombre d'entrées" in r["first_invalid"]["reason"]


def test_block_reordering_and_tail_truncation(client, org_a, login, db):
    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    heads = []
    for c in (b"x", b"y", b"z"):
        _upload(client, analyst, c)
        heads.append(client.post(f"{API}/ledger/seal", headers=rssi).json()["block_hash"])
    ok = client.get(f"{API}/ledger/verify", headers=rssi).json()
    assert ok["ok"] and ok["head_hash"] == heads[-1]
    # ancrage externe correct / incorrect
    assert client.get(
        f"{API}/ledger/verify", headers=rssi, params={"expected_head": heads[-1]}
    ).json()["ok"]
    assert not client.get(
        f"{API}/ledger/verify", headers=rssi, params={"expected_head": heads[0]}
    ).json()["ok"]
    # permutation de deux blocs
    blocks = db.query(LedgerBlock).order_by(LedgerBlock.index).all()
    ids = [b.id for b in blocks]
    db.query(LedgerBlock).filter_by(id=ids[0]).update({"index": 10})
    db.query(LedgerBlock).filter_by(id=ids[1]).update({"index": 0})
    db.query(LedgerBlock).filter_by(id=ids[0]).update({"index": 1})
    db.commit()
    assert not client.get(f"{API}/ledger/verify", headers=rssi).json()["ok"]
    db.query(LedgerBlock).filter_by(id=ids[0]).update({"index": 10})
    db.query(LedgerBlock).filter_by(id=ids[1]).update({"index": 1})
    db.query(LedgerBlock).filter_by(id=ids[0]).update({"index": 0})
    db.commit()
    assert client.get(f"{API}/ledger/verify", headers=rssi).json()["ok"]
    # suppression du dernier bloc : invisible en interne, détectée via l'ancrage externe
    from app.models import LedgerEntry

    db.query(LedgerEntry).filter(LedgerEntry.block_id == ids[2]).update({"block_id": None})
    db.query(LedgerBlock).filter_by(id=ids[2]).delete()
    db.commit()
    assert client.get(f"{API}/ledger/verify", headers=rssi).json()["ok"]  # limite documentée
    r = client.get(f"{API}/ledger/verify", headers=rssi, params={"expected_head": heads[-1]}).json()
    assert not r["ok"] and "ancrage" in r["first_invalid"]["reason"]


def test_merkle_second_preimage_and_large_tree():
    shas = [f"{i:064x}" for i in range(257)]
    root = merkle_root(shas)
    assert all(verify_inclusion(shas[i], inclusion_proof(shas, i), root) for i in (0, 128, 256))
    # un nœud interne ne peut pas être présenté comme une feuille (séparation de domaine)
    two = merkle_root(shas[:2])
    assert merkle_root([two]) != two
    # modifier une feuille change la racine
    assert merkle_root(shas[:-1] + ["f" * 64]) != root


# --- Moteurs, cycle de vie des clés, sauvegarde (réserves de validation) ----------------------


def _engines():
    from cryptography.hazmat.primitives.asymmetric import mldsa
    from dilithium_py.ml_dsa import ML_DSA_65

    return mldsa, ML_DSA_65


def test_engines_are_interoperable_from_the_same_seed():
    """Même graine → même clé publique ; chaque moteur valide les signatures de l'autre."""
    from cryptography.hazmat.primitives import serialization as ser

    mldsa, dil = _engines()
    for seed in (bytes(32), bytes(range(32)), ledger_signer.new_seed()):
        key = mldsa.MLDSA65PrivateKey.from_seed_bytes(seed)
        pub = key.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
        dpub, dsk = dil.key_derive(seed)
        assert pub == dpub
        msg = b"bloc " + seed[:4]
        assert dil.verify(pub, msg, key.sign(msg))  # cryptography → dilithium-py
        key.public_key().verify(dil.sign(dsk, msg), msg)  # dilithium-py → cryptography


def test_dev_fallback_is_refused_in_production(monkeypatch):
    class _Prod:
        environment = "prod"

    monkeypatch.setattr(ledger_signer, "get_settings", lambda: _Prod())
    monkeypatch.setattr(ledger_signer, "backend_name", lambda: "dilithium-py")
    with pytest.raises(ledger_signer.SignerUnavailableError, match="production"):
        ledger_signer.public_from_seed(bytes(32))
    with pytest.raises(ledger_signer.SignerUnavailableError):
        ledger_signer.verify(b"k", b"m", b"s")


def test_rotation_keeps_old_blocks_valid_and_signs_with_new_key(client, org_a, login, db):
    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    _upload(client, analyst, b"avant")
    b0 = client.post(f"{API}/ledger/seal", headers=rssi).json()
    assert client.post(f"{API}/ledger/keys/rotate", headers=analyst).status_code == 403
    new = client.post(f"{API}/ledger/keys/rotate", headers=rssi).json()
    assert new["status"] == "active" and new["key_id"] != b0["key_id"]
    _upload(client, analyst, b"apres")
    b1 = client.post(f"{API}/ledger/seal", headers=rssi).json()
    assert b1["key_id"] == new["key_id"]
    keys = client.get(f"{API}/ledger/keys", headers=rssi).json()
    assert [k["status"] for k in keys] == ["retired", "active"]
    assert client.get(f"{API}/ledger/verify", headers=rssi).json()["ok"]


def test_revocation_invalidates_blocks_after_compromise_only(client, org_a, login, db):
    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    _upload(client, analyst, b"1")
    b0 = client.post(f"{API}/ledger/seal", headers=rssi).json()
    _upload(client, analyst, b"2")
    client.post(f"{API}/ledger/seal", headers=rssi)
    body = {"reason": "poste de l'administrateur compromis"}
    assert client.post(f"{API}/ledger/keys/zz/revoke", headers=rssi, json=body).status_code == 404
    # compromission déclarée entre les deux blocs : le 2e bloc devient invalide, le 1er est signalé
    blocks = db.query(LedgerBlock).order_by(LedgerBlock.index).all()
    cut = blocks[0].created_at + (blocks[1].created_at - blocks[0].created_at) / 2
    r = client.post(
        f"{API}/ledger/keys/{b0['key_id']}/revoke",
        headers=rssi,
        json={**body, "compromised_since": cut.isoformat()},
    )
    assert r.status_code == 200 and r.json()["status"] == "revoked"
    assert (
        client.post(f"{API}/ledger/keys/{b0['key_id']}/revoke", headers=rssi, json=body).status_code
        == 409
    )
    v = client.get(f"{API}/ledger/verify", headers=rssi).json()
    assert not v["ok"] and v["first_invalid"]["block_index"] == 1
    assert "compromission" in v["first_invalid"]["reason"]
    # une nouvelle clé active a été créée automatiquement : on peut sceller à nouveau
    _upload(client, analyst, b"3")
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    actives = [
        k for k in client.get(f"{API}/ledger/keys", headers=rssi).json() if k["status"] == "active"
    ]
    assert len(actives) == 1


def test_key_backup_restore_roundtrip(client, org_a, login, tmp_path):
    from app.services import ledger_keys

    analyst, rssi = _h(login, org_a, Role.ANALYST), _h(login, org_a, Role.RSSI)
    _upload(client, analyst, b"x")
    key_id = client.post(f"{API}/ledger/seal", headers=rssi).json()["key_id"]
    org = org_a.org.id
    seed = ledger_signer.load_seed(org, key_id)
    doc = ledger_keys.backup(org, key_id, "une-passphrase-assez-longue")
    assert seed.hex() not in str(doc)  # la graine n'apparaît jamais en clair
    with pytest.raises(ValueError, match="16 caractères"):
        ledger_keys.backup(org, key_id, "court")
    _upload(client, analyst, b"y")
    ledger_signer.key_file(org, key_id).unlink()  # incident : perte du fichier de clé
    lost = client.post(f"{API}/ledger/seal", headers=rssi)
    assert lost.status_code == 409 and "introuvable" in lost.json()["detail"]
    with pytest.raises(ValueError, match="Passphrase incorrecte"):
        ledger_keys.restore(doc, "mauvaise-passphrase-longue")
    tampered = {**doc, "key_id": "0" * 64}
    with pytest.raises(ValueError):
        ledger_keys.restore(tampered, "une-passphrase-assez-longue")
    assert ledger_keys.restore(doc, "une-passphrase-assez-longue") == (org, key_id)
    assert ledger_signer.load_seed(org, key_id) == seed
    assert client.post(f"{API}/ledger/seal", headers=rssi).status_code == 201
    assert client.get(f"{API}/ledger/verify", headers=rssi).json()["ok"]
