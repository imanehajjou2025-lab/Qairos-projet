"""Cycle de vie des clés de signature du registre : création, rotation, révocation, sauvegarde.

États : `active` (une seule par organisation, signe les nouveaux blocs) → `retired` (ne signe plus,
ses anciens blocs restent valides) ou `revoked` (compromission déclarée : les blocs signés à partir
de `compromised_since` sont invalides, les précédents valides mais signalés).
"""

import base64
import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import conflict, not_found
from app.models import LedgerKey
from app.services import ledger_signer as signer


def active_key(db: Session, org_id: uuid.UUID) -> LedgerKey | None:
    return db.scalar(
        select(LedgerKey).where(LedgerKey.org_id == org_id, LedgerKey.status == "active")
    )


def create_key(db: Session, org_id: uuid.UUID) -> LedgerKey:
    seed = signer.new_seed()
    public = signer.public_from_seed(seed)
    key_id = hashlib.sha256(public).hexdigest()
    signer.write_seed(org_id, key_id, seed)
    key = LedgerKey(
        org_id=org_id,
        key_id=key_id,
        algorithm=signer.ALGORITHM,
        public_key=public,
        backend=signer.backend_name(),
        status="active",
    )
    db.add(key)
    db.flush()
    return key


def signing_key(db: Session, org_id: uuid.UUID) -> LedgerKey:
    """Clé active ; la crée à la première utilisation. Ne régénère jamais une clé perdue."""
    key = active_key(db, org_id)
    if key is None:
        if db.scalar(select(LedgerKey.id).where(LedgerKey.org_id == org_id).limit(1)):
            raise conflict(
                "Aucune clé active (toutes retirées ou révoquées) : effectuez une rotation."
            )
        return create_key(db, org_id)
    if not signer.key_file(org_id, key.key_id).exists():
        raise conflict(
            "Clé privée de signature introuvable : restaurez-la depuis la sauvegarde "
            "avant de sceller (aucune régénération automatique)."
        )
    return key


def rotate(db: Session, org_id: uuid.UUID) -> LedgerKey:
    old = active_key(db, org_id)
    if old is not None:
        old.status, old.retired_at = "retired", datetime.now(UTC)
        db.flush()
    return create_key(db, org_id)


def revoke(
    db: Session,
    org_id: uuid.UUID,
    key_id: str,
    user_id: uuid.UUID,
    reason: str,
    compromised_since: datetime | None,
) -> LedgerKey:
    key = db.scalar(select(LedgerKey).where(LedgerKey.org_id == org_id, LedgerKey.key_id == key_id))
    if key is None:
        raise not_found()
    if key.status == "revoked":
        raise conflict("Cette clé est déjà révoquée")
    now = datetime.now(UTC)
    was_active = key.status == "active"
    key.status, key.revoked_at, key.revoked_by = "revoked", now, user_id
    key.revocation_reason = reason
    key.compromised_since = compromised_since or now
    db.flush()
    if was_active:
        create_key(db, org_id)  # la signature reste possible avec une clé saine
    return key


# --- Sauvegarde chiffrée (passphrase) ----------------------------------------------------------

_KDF = {"n": 2**15, "r": 8, "p": 1}


def _derive(passphrase: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(
        passphrase.encode(), salt=salt, n=n, r=r, p=p, dklen=32, maxmem=128 * 1024 * 1024
    )


def backup(org_id: uuid.UUID, key_id: str, passphrase: str) -> dict[str, Any]:
    """Graine chiffrée (scrypt + AES-256-GCM), liée à l'organisation et à la clé (AAD)."""
    if len(passphrase) < 16:
        raise ValueError("La passphrase de sauvegarde doit comporter au moins 16 caractères")
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    seed = signer.load_seed(org_id, key_id)
    salt, nonce = os.urandom(16), os.urandom(12)
    aad = f"{org_id}:{key_id}".encode()
    ct = AESGCM(_derive(passphrase, salt, **_KDF)).encrypt(nonce, seed, aad)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return {
        "version": 1, "org_id": str(org_id), "key_id": key_id, "kdf": "scrypt", "kdf_params": _KDF,
        "salt": b64(salt), "nonce": b64(nonce), "ciphertext": b64(ct),
    }  # fmt: skip


def restore(doc: dict[str, Any], passphrase: str) -> tuple[uuid.UUID, str]:
    """Restaure la graine ; vérifie que la clé publique dérivée correspond bien au `key_id`."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    org_id, key_id = uuid.UUID(doc["org_id"]), str(doc["key_id"])
    params = doc["kdf_params"]
    salt, nonce = base64.b64decode(doc["salt"]), base64.b64decode(doc["nonce"])
    try:
        seed = AESGCM(_derive(passphrase, salt, params["n"], params["r"], params["p"])).decrypt(
            nonce, base64.b64decode(doc["ciphertext"]), f"{org_id}:{key_id}".encode()
        )
    except InvalidTag as exc:
        raise ValueError("Passphrase incorrecte ou sauvegarde altérée") from exc
    if hashlib.sha256(signer.public_from_seed(seed)).hexdigest() != key_id:
        raise ValueError("La graine restaurée ne correspond pas à la clé annoncée")
    signer.write_seed(org_id, key_id, seed)
    return org_id, key_id


def dumps(doc: dict[str, Any]) -> str:
    return json.dumps(doc, indent=2)
