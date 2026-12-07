"""Preuves : stockage adressé par le contenu (SHA-256), liens vers les objets, vérification."""

import hashlib
import os
import re
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import bad_request, not_found
from app.models import (
    Asset,
    AuditFinding,
    AuditMission,
    BusinessService,
    Control,
    CryptoAsset,
    Evidence,
    EvidenceKind,
    EvidenceLink,
    EvidenceSource,
    Observation,
    Remediation,
    Risk,
    Scope,
    TechnicalFinding,
    User,
    Zone,
)

CHUNK = 1024 * 1024

# Types d'objets auxquels une preuve peut être rattachée. Les phases suivantes y ajoutent
# risques, constats, actions, contrôles… via `register_entity`.
ENTITY_MODELS: dict[str, type] = {
    "asset": Asset,
    "business_service": BusinessService,
    "zone": Zone,
    "scope": Scope,
    "observation": Observation,
    "crypto_asset": CryptoAsset,
    "remediation": Remediation,
    "risk": Risk,
    "technical_finding": TechnicalFinding,
    "control": Control,
    "audit_mission": AuditMission,
    "audit_finding": AuditFinding,
}


def register_entity(entity_type: str, model: type) -> None:
    ENTITY_MODELS[entity_type] = model


def safe_filename(name: str | None) -> str:
    """Nom d'affichage sans chemin ni caractère de contrôle (jamais utilisé comme chemin disque)."""
    base = re.split(r"[\/]", name or "")[-1]
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip().strip(".")
    return (base or "fichier")[:255]


def _root(org_id: uuid.UUID) -> Path:
    return get_settings().evidence_dir / str(org_id)


def storage_path(org_id: uuid.UUID, storage_key: str) -> Path:
    path = (_root(org_id) / storage_key).resolve()
    if not path.is_relative_to(_root(org_id).resolve()):
        raise not_found()
    return path


def store_stream(org_id: uuid.UUID, stream: BinaryIO, max_bytes: int) -> tuple[str, int, str]:
    """Écrit le flux de façon atomique ; renvoie (sha256, taille, clé de stockage).

    Un contenu identique est stocké une seule fois par organisation (le cloisonnement exclut
    tout partage entre organisations).
    """
    root = _root(org_id)
    root.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    fd, tmp_name = tempfile.mkstemp(dir=root, prefix=".upload-")
    try:
        with os.fdopen(fd, "wb") as tmp:
            while chunk := stream.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise bad_request(f"Fichier trop volumineux (maximum {max_bytes // 2**20} Mo)")
                digest.update(chunk)
                tmp.write(chunk)
        sha = digest.hexdigest()
        key = f"{sha[:2]}/{sha}"
        final = root / key
        final.parent.mkdir(parents=True, exist_ok=True)
        if final.exists():
            Path(tmp_name).unlink()
        else:
            os.replace(tmp_name, final)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return sha, size, key


def create_evidence(
    db: Session,
    user: User | None,
    org_id: uuid.UUID,
    stream: BinaryIO,
    *,
    filename: str | None,
    mime: str | None,
    title: str | None = None,
    kind: EvidenceKind = EvidenceKind.DOCUMENT,
    source: EvidenceSource = EvidenceSource.UPLOAD,
    max_bytes: int | None = None,
) -> Evidence:
    limit = max_bytes or get_settings().max_upload_mb * 2**20
    sha, size, key = store_stream(org_id, stream, limit)
    name = safe_filename(filename)
    evidence = Evidence(
        org_id=org_id,
        created_by=user.id if user else None,
        kind=kind,
        source=source,
        title=(title or name)[:300],
        original_filename=name,
        mime=(mime or "application/octet-stream")[:150],
        size_bytes=size,
        sha256=sha,
        storage_key=key,
    )
    db.add(evidence)
    db.flush()
    from app.services import ledger  # import tardif : le registre dépend des preuves

    ledger.add_entry(db, evidence)
    return evidence


def iter_file(evidence: Evidence) -> Iterator[bytes]:
    path = storage_path(evidence.org_id, evidence.storage_key)
    if not path.is_file():
        raise not_found()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            yield chunk


def verify(evidence: Evidence) -> dict[str, object]:
    """Recalcule l'empreinte du fichier stocké et la compare à celle enregistrée."""
    path = storage_path(evidence.org_id, evidence.storage_key)
    if not path.is_file():
        return {"ok": False, "reason": "fichier absent", "expected": evidence.sha256}
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
            size += len(chunk)
    actual = digest.hexdigest()
    ok = actual == evidence.sha256 and size == evidence.size_bytes
    return {
        "ok": ok,
        "reason": None if ok else "empreinte différente",
        "expected": evidence.sha256,
        "actual": actual,
    }


def ensure_entity(db: Session, org_id: uuid.UUID, entity_type: str, entity_id: uuid.UUID) -> None:
    model = ENTITY_MODELS.get(entity_type)
    if model is None:
        raise bad_request(
            f"Type d'objet inconnu : {entity_type} (attendu : {', '.join(sorted(ENTITY_MODELS))})"
        )
    obj = db.get(model, entity_id)
    if obj is None or obj.org_id != org_id:
        raise not_found()


def add_link(
    db: Session,
    user: User,
    evidence: Evidence,
    entity_type: str,
    entity_id: uuid.UUID,
    relation: str,
) -> tuple[EvidenceLink, bool]:
    ensure_entity(db, evidence.org_id, entity_type, entity_id)
    existing = db.scalar(
        select(EvidenceLink).where(
            EvidenceLink.evidence_id == evidence.id,
            EvidenceLink.entity_type == entity_type,
            EvidenceLink.entity_id == entity_id,
            EvidenceLink.relation == relation,
        )
    )
    if existing:
        return existing, False
    link = EvidenceLink(
        org_id=evidence.org_id,
        evidence_id=evidence.id,
        entity_type=entity_type,
        entity_id=entity_id,
        relation=relation,
        created_by=user.id,
    )
    db.add(link)
    db.flush()
    return link, True
