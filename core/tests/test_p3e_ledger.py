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
