# ruff: noqa: E501
"""M12 Registre de preuves : scellement signé ML-DSA-65, vérification, preuves d'inclusion."""

import base64
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import DbSession, client_ip, get_in_org, require_permission
from app.errors import not_found
from app.models import (
    Evidence,
    EvidenceKind,
    EvidenceSource,
    LedgerAnchor,
    LedgerBlock,
    LedgerEntry,
    LedgerKey,
    User,
)
from app.services import anchoring, audit, certificates, events, ledger
from app.services import ledger_keys as keys_svc
from app.services import ledger_signer as signer

router = APIRouter(prefix="/ledger", tags=["registre de preuves"])
Sealer = Depends(require_permission("ledger.seal"))
Verifier = Depends(require_permission("ledger.verify"))


class BlockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    index: int
    prev_hash: str
    merkle_root: str
    block_hash: str
    key_id: str
    algorithm: str
    entries_count: int
    sealed_by: uuid.UUID | None
    created_at: datetime


@router.post("/seal", response_model=BlockOut, status_code=201)
def seal(request: Request, db: DbSession, user: User = Sealer) -> LedgerBlock:
    """Scelle les preuves en attente dans un bloc signé (décision humaine, jamais l'IA)."""
    block = ledger.seal(db, user.org_id, user.id)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="ledger.seal",
        entity_type="ledger_block",
        entity_id=block.id,
        payload={"index": block.index, "entries": block.entries_count},
        ip=client_ip(request),
    )
    events.emit(db, user.org_id, "ledger.sealed", "ledger_block", block.id)
    db.commit()
    return block


@router.get("/blocks", response_model=list[BlockOut])
def blocks(db: DbSession, user: User = Verifier) -> list[LedgerBlock]:
    return list(
        db.scalars(
            select(LedgerBlock).where(LedgerBlock.org_id == user.org_id).order_by(LedgerBlock.index)
        )
    )


@router.get("/verify")
def verify(
    db: DbSession,
    user: User = Verifier,
    expected_head: str | None = Query(default=None, min_length=64, max_length=64),
    external: bool = Query(default=False),
) -> dict[str, Any]:
    """`expected_head` : empreinte du dernier bloc conservée hors base. `external=true` : relit
    aussi les puits d'ancrage externes (Git en ajout seul, jetons RFC 3161) et signale toute
    réécriture, troncature ou remplacement de clé (une réécriture totale de la base ne passe pas)."""
    result = ledger.verify(db, user.org_id, expected_head)
    if external:
        ext = anchoring.verify_external(db, user.org_id)
        result["external"] = ext
        if not ext["ok"]:
            result["ok"] = False
            first = ext["alerts"][0]
            result["first_invalid"] = result.get("first_invalid") or {
                "block_index": first.get("block_index"), "entry_id": None,
                "reason": f"ancrage externe : {first['reason']}",
            }  # fmt: skip
        result["warnings"] = [*result.get("warnings", []), *ext["warnings"]]
    return result


@router.get("/anchors")
def list_anchors(
    db: DbSession, user: User = Verifier, limit: int = Query(100, ge=1, le=500)
) -> list[dict[str, Any]]:
    """Index des ancrages (confort, non probant : la vérification relit les puits)."""
    rows = db.scalars(
        select(LedgerAnchor).where(LedgerAnchor.org_id == user.org_id)
        .order_by(LedgerAnchor.created_at.desc()).limit(limit)
    )  # fmt: skip
    return [
        {"id": a.id, "kind": a.kind, "sink": a.sink, "status": a.status,
         "block_index": a.block_index, "head_hash": a.head_hash, "reference": a.reference,
         "attempts": a.attempts, "error": a.error, "anchored_at": a.anchored_at,
         "created_at": a.created_at}
        for a in rows
    ]  # fmt: skip


@router.get("/export")
def export_ledger(db: DbSession, user: User = Verifier) -> dict[str, Any]:
    """Lot de vérification pour un tiers (outil autonome `qairos-verify`) : blocs, entrées, clés
    publiques, jetons d'horodatage. Aucun contenu de preuve."""
    blocks = db.scalars(
        select(LedgerBlock).where(LedgerBlock.org_id == user.org_id).order_by(LedgerBlock.index)
    ).all()
    entries = db.scalars(
        select(LedgerEntry).where(LedgerEntry.org_id == user.org_id, LedgerEntry.block_id.is_not(None))
        .order_by(LedgerEntry.block_id, LedgerEntry.position)
    ).all()  # fmt: skip
    by_block: dict[Any, list[str]] = {}
    for e in entries:
        by_block.setdefault(e.block_id, []).append(e.evidence_sha256)
    keys = db.scalars(select(LedgerKey).where(LedgerKey.org_id == user.org_id)).all()
    tokens = db.scalars(
        select(LedgerAnchor).where(
            LedgerAnchor.org_id == user.org_id, LedgerAnchor.token.is_not(None)
        )
    ).all()
    return {
        "format": "qairos.ledger.export.v1", "org_id": str(user.org_id),
        "exported_at": datetime.now(UTC).isoformat(),
        "blocks": [
            {"index": b.index, "prev_hash": b.prev_hash, "merkle_root": b.merkle_root,
             "block_hash": b.block_hash, "key_id": b.key_id, "created_at": b.created_at.isoformat(),
             "signature": b.signature.hex(), "entries": by_block.get(b.id, [])}
            for b in blocks
        ],
        "keys": [
            {"key_id": k.key_id, "algorithm": k.algorithm, "public_key": k.public_key.hex(),
             "status": k.status, "created_at": k.created_at.isoformat()}
            for k in keys
        ],
        "tsa_tokens": [
            {"record": a.record, "record_sha256": a.record_sha256, "token_b64": base64.b64encode(a.token or b"").decode()}
            for a in tokens
        ],
    }  # fmt: skip


def _key_view(k: LedgerKey) -> dict[str, Any]:
    from app.config import get_settings

    return {
        **keys_svc.rotation_status(k, get_settings().ledger_key_rotation_days),
        "key_id": k.key_id,
        "algorithm": k.algorithm,
        "backend": k.backend,
        "status": k.status,
        "public_key": k.public_key.hex(),
        "created_at": k.created_at,
        "retired_at": k.retired_at,
        "revoked_at": k.revoked_at,
        "compromised_since": k.compromised_since,
        "revocation_reason": k.revocation_reason,
    }


@router.get("/public-key")
def public_key(db: DbSession, user: User = Verifier) -> dict[str, Any]:
    key = keys_svc.active_key(db, user.org_id) or db.scalar(
        select(LedgerKey)
        .where(LedgerKey.org_id == user.org_id)
        .order_by(LedgerKey.created_at.desc())
    )
    if key is None:
        raise not_found()
    return {
        **_key_view(key),
        "signer_backend_now": signer.backend_name(),
        "production_ready": signer.production_ready(),
    }


@router.get("/keys")
def list_keys(db: DbSession, user: User = Verifier) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(LedgerKey).where(LedgerKey.org_id == user.org_id).order_by(LedgerKey.created_at)
    )
    return [_key_view(k) for k in rows]


class RevokeIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
    compromised_since: datetime | None = None


@router.post("/keys/rotate", status_code=201)
def rotate_key(request: Request, db: DbSession, user: User = Sealer) -> dict[str, Any]:
    """Retire la clé active (ses anciens blocs restent valides) et en crée une nouvelle."""
    key = keys_svc.rotate(db, user.org_id)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="ledger.key.rotate",
        entity_type="ledger_key", entity_id=key.id, payload={"key_id": key.key_id},
        ip=client_ip(request),
    )  # fmt: skip
    db.commit()
    return _key_view(key)


@router.post("/keys/{key_id}/revoke")
def revoke_key(
    key_id: str, body: RevokeIn, request: Request, db: DbSession, user: User = Sealer
) -> dict[str, Any]:
    """Déclare une clé compromise : les blocs signés à partir de `compromised_since` deviennent
    invalides. Si c'était la clé active, une nouvelle clé est créée aussitôt."""
    key = keys_svc.revoke(db, user.org_id, key_id, user.id, body.reason, body.compromised_since)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="ledger.key.revoke",
        entity_type="ledger_key", entity_id=key.id,
        payload={"key_id": key.key_id, "reason": body.reason}, ip=client_ip(request),
    )  # fmt: skip
    db.commit()
    return _key_view(key)


@router.post("/keys/{key_id}/reattest", status_code=201)
def reattest_key(
    key_id: str, request: Request, db: DbSession, user: User = Sealer
) -> dict[str, Any]:
    """Reconfirme, par la clé saine actuelle, les blocs d'une clé retirée ou révoquée (avant la
    compromission). Décision humaine (`ledger.seal`) ; l'historique n'est pas modifié."""
    result = keys_svc.reattest(db, user.org_id, user.id, key_id)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="ledger.key.reattest",
        entity_type="ledger_key", entity_id=None,
        payload={"key_id": key_id, "blocks": result["blocks_attested"]}, ip=client_ip(request),
    )  # fmt: skip
    events.emit(db, user.org_id, "ledger.sealed", "ledger_block", result["block_id"])
    db.commit()
    return result


@router.get("/entries/{entry_id}/proof")
def entry_proof(entry_id: uuid.UUID, db: DbSession, user: User = Verifier) -> dict[str, Any]:
    entry = get_in_org(db, LedgerEntry, entry_id, user.org_id)
    proof = ledger.proof_for(db, user.org_id, entry)
    if proof is None:
        raise not_found()
    return proof


@router.get("/entries")
def entries(
    db: DbSession, user: User = Verifier, pending: bool | None = None
) -> list[dict[str, Any]]:
    stmt = select(LedgerEntry).where(LedgerEntry.org_id == user.org_id)
    if pending is not None:
        stmt = stmt.where(
            LedgerEntry.block_id.is_(None) if pending else LedgerEntry.block_id.is_not(None)
        )
    return [
        {
            "id": e.id,
            "evidence_id": e.evidence_id,
            "sha256": e.evidence_sha256,
            "block_id": e.block_id,
            "position": e.position,
            "added_at": e.added_at,
        }
        for e in db.scalars(stmt.order_by(LedgerEntry.added_at, LedgerEntry.id))
    ]


# --- Certificats de conformité vérifiables par un tiers (phase 5A) ------------------------------


class CertificateIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    statement: str = Field(min_length=3, max_length=2000)
    evidence_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


@router.post("/certificates", status_code=201)
def issue_certificate(body: CertificateIn, request: Request, db: DbSession, user: User = Sealer) -> dict[str, Any]:
    """Émet un certificat signé ML-DSA-65 (décision humaine) ; il est lui-même scellé au prochain bloc."""
    cert, ev = certificates.issue(db, user, title=body.title, statement=body.statement, evidence_ids=body.evidence_ids)
    audit.record(db, org_id=user.org_id, user_id=user.id, action="ledger.certificate", entity_type="evidence",
                 entity_id=ev.id, payload={"title": body.title, "evidence": len(body.evidence_ids)}, ip=client_ip(request))
    db.commit()
    return {"evidence_id": str(ev.id), "certificate": cert}


@router.get("/certificates")
def list_certificates(db: DbSession, user: User = Verifier) -> list[dict[str, Any]]:
    rows = db.scalars(select(Evidence).where(
        Evidence.org_id == user.org_id, Evidence.kind == EvidenceKind.ATTESTATION,
        Evidence.source == EvidenceSource.GENERATED).order_by(Evidence.created_at.desc()))
    return [{"evidence_id": str(e.id), "title": e.title, "sha256": e.sha256, "created_at": e.created_at.isoformat()} for e in rows]


@router.get("/certificates/{evidence_id}")
def get_certificate(evidence_id: uuid.UUID, db: DbSession, user: User = Verifier) -> dict[str, Any]:
    return certificates.load(db, user.org_id, evidence_id)
