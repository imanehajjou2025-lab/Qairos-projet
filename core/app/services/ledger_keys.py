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
from app.services import events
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
    events.emit(
        db, org_id, "ledger.key", "ledger_key", key.id, {"event": "created", "key_id": key_id}
    )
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
        events.emit(db, org_id, "ledger.key", "ledger_key", old.id,
                    {"event": "retired", "key_id": old.key_id})  # fmt: skip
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
    events.emit(db, org_id, "ledger.key", "ledger_key", key.id,
                {"event": "revoked", "key_id": key.key_id})  # fmt: skip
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


# --- Réattestation et alerte de rotation ------------------------------------------------------

ATTESTATION_TYPE = "qairos.key_reattestation.v1"


def _signed_by(db: Session, org_id: uuid.UUID, key: LedgerKey) -> list[Any]:
    from app.models import LedgerBlock

    blocks = list(
        db.scalars(
            select(LedgerBlock)
            .where(LedgerBlock.org_id == org_id, LedgerBlock.key_id == key.key_id)
            .order_by(LedgerBlock.index)
        )
    )
    if key.status == "revoked":  # blocs postérieurs à la compromission : invalides, non attestables
        since = key.compromised_since or key.revoked_at
        blocks = [b for b in blocks if since is None or b.created_at < since]
    return blocks


def reattest(db: Session, org_id: uuid.UUID, user_id: uuid.UUID, key_id: str) -> dict[str, Any]:
    """Les blocs signés par une clé retirée ou révoquée (avant la compromission) sont reconfirmés
    par la clé saine actuelle : un document d'attestation (indices et empreintes des blocs) devient
    une preuve du registre, scellée aussitôt. Aucun bloc existant n'est modifié."""
    from app.models import EvidenceKind, EvidenceSource
    from app.services import evidence as evidence_svc
    from app.services import ledger

    key = db.scalar(select(LedgerKey).where(LedgerKey.org_id == org_id, LedgerKey.key_id == key_id))
    if key is None:
        raise not_found()
    if key.status == "active":
        raise conflict("Cette clé est active : rien à réattester (la réattestation sert après une "
                       "rotation ou une révocation).")  # fmt: skip
    blocks = _signed_by(db, org_id, key)
    if not blocks:
        raise conflict("Aucun bloc attestable pour cette clé")
    already = attested_block_hashes(db, org_id).get(key_id, set())
    todo = [b for b in blocks if b.block_hash not in already]
    if not todo:
        raise conflict("Tous les blocs de cette clé sont déjà réattestés")
    new_key = signing_key(db, org_id)  # clé saine qui signera l'attestation
    doc = json.dumps(
        {"type": ATTESTATION_TYPE, "org_id": str(org_id), "attested_key_id": key_id,
         "attested_key_status": key.status, "attested_by_key_id": new_key.key_id,
         "attested_at": datetime.now(UTC).isoformat(),
         "blocks": [{"index": b.index, "block_hash": b.block_hash} for b in todo]},
        sort_keys=True, ensure_ascii=False,
    ).encode()  # fmt: skip
    import io

    user = None
    ev = evidence_svc.create_evidence(
        db, user, org_id, io.BytesIO(doc), filename=f"reattestation-{key_id[:16]}.json",
        mime="application/json", title=f"Réattestation des blocs de la clé {key_id[:16]}",
        kind=EvidenceKind.ATTESTATION, source=EvidenceSource.GENERATED,
    )  # fmt: skip
    db.flush()  # l'entrée d'attestation doit être visible pour le scellement
    block = ledger.seal(db, org_id, user_id)
    return {
        "evidence_id": ev.id, "block_id": block.id, "sealed_block_index": block.index,
        "blocks_attested": len(todo), "attested_by_key_id": new_key.key_id,
    }  # fmt: skip


def attested_block_hashes(db: Session, org_id: uuid.UUID) -> dict[str, set[str]]:
    """Empreintes de blocs réattestées, par clé : seules comptent les attestations déjà scellées
    dans un bloc signé par une clé non révoquée, dont le contenu correspond au fichier stocké."""
    from app.models import Evidence, EvidenceKind, LedgerBlock, LedgerEntry
    from app.services import evidence as evidence_svc

    out: dict[str, set[str]] = {}
    rows = db.execute(
        select(Evidence, LedgerBlock)
        .join(LedgerEntry, LedgerEntry.evidence_id == Evidence.id)
        .join(LedgerBlock, LedgerBlock.id == LedgerEntry.block_id)
        .where(Evidence.org_id == org_id, Evidence.kind == EvidenceKind.ATTESTATION)
    ).all()
    keys = {k.key_id: k for k in db.scalars(select(LedgerKey).where(LedgerKey.org_id == org_id))}
    for ev, block in rows:
        signer_key = keys.get(block.key_id)
        if signer_key is None or signer_key.status == "revoked":
            continue
        try:
            raw = b"".join(evidence_svc.iter_file(ev))
            doc = json.loads(raw)
        except Exception:  # noqa: BLE001, S112 - fichier absent ou illisible : non comptée
            continue
        if doc.get("type") != ATTESTATION_TYPE or hashlib.sha256(raw).hexdigest() != ev.sha256:
            continue
        out.setdefault(str(doc.get("attested_key_id")), set()).update(
            str(b.get("block_hash")) for b in doc.get("blocks", [])
        )
    return out


def rotation_status(key: LedgerKey, max_age_days: int) -> dict[str, Any]:
    """Alerte de rotation : la clé active dépasse l'âge recommandé."""
    age = (datetime.now(UTC) - key.created_at).days
    return {"age_days": age, "rotation_due": key.status == "active" and age >= max_age_days,
            "max_age_days": max_age_days}  # fmt: skip
