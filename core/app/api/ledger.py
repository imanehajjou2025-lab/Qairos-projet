"""M12 Registre de preuves : scellement signé ML-DSA-65, vérification, preuves d'inclusion."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.deps import DbSession, client_ip, get_in_org, require_permission
from app.errors import not_found
from app.models import LedgerBlock, LedgerEntry, LedgerKey, User
from app.services import audit, events, ledger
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
) -> dict[str, Any]:
    """`expected_head` : empreinte du dernier bloc conservée hors base (ancrage externe)."""
    return ledger.verify(db, user.org_id, expected_head)


@router.get("/public-key")
def public_key(db: DbSession, user: User = Verifier) -> dict[str, Any]:
    key = db.scalar(
        select(LedgerKey)
        .where(LedgerKey.org_id == user.org_id)
        .order_by(LedgerKey.created_at.desc())
    )
    if key is None:
        raise not_found()
    return {
        "key_id": key.key_id,
        "algorithm": key.algorithm,
        "backend": key.backend,
        "public_key": key.public_key.hex(),
        "signer_backend_now": signer.backend_name(),
    }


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
