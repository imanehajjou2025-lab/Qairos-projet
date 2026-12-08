"""Registre de preuves : entrées, scellement en blocs chaînés signés (ML-DSA-65), vérification."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engines.ledger import block_hash, inclusion_proof, merkle_root, verify_inclusion
from app.errors import conflict
from app.models import Evidence, LedgerBlock, LedgerEntry, LedgerKey
from app.services import evidence as evidence_svc
from app.services import ledger_keys as keys_svc
from app.services import ledger_signer as signer

GENESIS = "0" * 64


def add_entry(db: Session, evidence: Evidence) -> LedgerEntry:
    """Une nouvelle preuve entre dans le registre (en attente de scellement)."""
    entry = LedgerEntry(
        org_id=evidence.org_id,
        evidence_id=evidence.id,
        evidence_sha256=evidence.sha256,
        entity_type="evidence",
        entity_id=evidence.id,
    )
    db.add(entry)
    return entry


def pending_entries(db: Session, org_id: uuid.UUID) -> list[LedgerEntry]:
    return list(
        db.scalars(
            select(LedgerEntry)
            .where(LedgerEntry.org_id == org_id, LedgerEntry.block_id.is_(None))
            .order_by(LedgerEntry.added_at, LedgerEntry.id)
        )
    )


def seal(db: Session, org_id: uuid.UUID, user_id: uuid.UUID) -> LedgerBlock:
    entries = pending_entries(db, org_id)
    if not entries:
        raise conflict("Aucune preuve en attente de scellement")
    last = db.scalar(
        select(LedgerBlock).where(LedgerBlock.org_id == org_id).order_by(LedgerBlock.index.desc())
    )
    index = 0 if last is None else last.index + 1
    prev = GENESIS if last is None else last.block_hash
    key = keys_svc.signing_key(db, org_id)
    created = datetime.now(UTC)
    root = merkle_root([e.evidence_sha256 for e in entries])
    digest = block_hash(index, prev, root, created.isoformat(), str(org_id))
    block = LedgerBlock(
        org_id=org_id,
        index=index,
        prev_hash=prev,
        merkle_root=root,
        block_hash=digest,
        signature=signer.sign(signer.load_seed(org_id, key.key_id), bytes.fromhex(digest)),
        key_id=key.key_id,
        algorithm=signer.ALGORITHM,
        entries_count=len(entries),
        sealed_by=user_id,
        created_at=created,
    )
    db.add(block)
    db.flush()
    for position, entry in enumerate(entries):
        entry.block_id, entry.position = block.id, position
    db.flush()
    return block


def _fail(
    block: LedgerBlock,
    blocks_checked: int,
    entries_checked: int,
    reason: str,
    entry: LedgerEntry | None = None,
) -> dict[str, Any]:
    return {
        "ok": False,
        "blocks_checked": blocks_checked,
        "entries_checked": entries_checked,
        "first_invalid": {
            "block_index": block.index,
            "entry_id": str(entry.id) if entry else None,
            "reason": reason,
        },
    }


def _key_problem(key: LedgerKey, block: LedgerBlock) -> str | None:
    if block.created_at < key.created_at:
        return "bloc antérieur à la création de sa clé de signature"
    if key.status == "retired" and key.retired_at and block.created_at > key.retired_at:
        return "bloc signé avec une clé déjà retirée"
    if key.status == "revoked":
        since = key.compromised_since or key.revoked_at
        if since and block.created_at >= since:
            return "bloc signé avec une clé après sa compromission déclarée"
    return None


def verify(db: Session, org_id: uuid.UUID, expected_head: str | None = None) -> dict[str, Any]:
    """Recalcule tout : fichiers, racines, chaînage, empreintes, signatures. S'arrête au premier
    élément invalide et le localise."""
    keys = {k.key_id: k for k in db.scalars(select(LedgerKey).where(LedgerKey.org_id == org_id))}
    blocks = list(
        db.scalars(
            select(LedgerBlock).where(LedgerBlock.org_id == org_id).order_by(LedgerBlock.index)
        )
    )
    checked_entries = 0
    warnings: list[str] = []
    warned: set[str] = set()
    attested: dict[str, set[str]] | None = None
    prev = GENESIS
    for expected_index, block in enumerate(blocks):
        checked_blocks = expected_index

        if block.index != expected_index:
            return _fail(
                block,
                checked_blocks,
                checked_entries,
                "index de bloc discontinu (bloc manquant ou supprimé)",
            )
        if block.prev_hash != prev:
            return _fail(
                block,
                checked_blocks,
                checked_entries,
                "chaînage rompu (prev_hash ne correspond pas au bloc précédent)",
            )
        entries = list(
            db.scalars(
                select(LedgerEntry)
                .where(LedgerEntry.block_id == block.id)
                .order_by(LedgerEntry.position)
            )
        )
        if len(entries) != block.entries_count:
            return _fail(
                block, checked_blocks, checked_entries, "nombre d'entrées différent de celui scellé"
            )
        for entry in entries:
            checked_entries += 1
            ev = db.get(Evidence, entry.evidence_id) if entry.evidence_id else None
            if ev is None:
                return _fail(
                    block, checked_blocks, checked_entries, "preuve supprimée du système", entry
                )
            if ev.sha256 != entry.evidence_sha256:
                return _fail(
                    block,
                    checked_blocks,
                    checked_entries,
                    "empreinte de la preuve modifiée en base",
                    entry,
                )
            file_check = evidence_svc.verify(ev)
            if not file_check["ok"]:
                return _fail(
                    block,
                    checked_blocks,
                    checked_entries,
                    f"fichier de preuve altéré ou absent ({file_check['reason']})",
                    entry,
                )
        if merkle_root([e.evidence_sha256 for e in entries]) != block.merkle_root:
            return _fail(
                block, checked_blocks, checked_entries, "racine de Merkle différente des entrées"
            )
        expected = block_hash(
            block.index,
            block.prev_hash,
            block.merkle_root,
            block.created_at.isoformat(),
            str(org_id),
        )
        if expected != block.block_hash:
            return _fail(block, checked_blocks, checked_entries, "empreinte du bloc incorrecte")
        key = keys.get(block.key_id)
        if key is not None:
            problem = _key_problem(key, block)
            if problem:
                return _fail(block, checked_blocks, checked_entries, problem)
            if key.status == "revoked" and key.key_id not in warned:
                warned.add(key.key_id)
                if attested is None:
                    attested = keys_svc.attested_block_hashes(db, org_id)
            if key.status == "revoked" and block.block_hash not in attested.get(key.key_id, set()):
                warning = (
                    f"clé {key.key_id[:12]} révoquée : blocs antérieurs au "
                    f"{key.compromised_since:%Y-%m-%d %H:%M} conservés mais à réattester"
                )
                if warning not in warnings:
                    warnings.append(warning)
        if key is None or not signer.verify(
            key.public_key, bytes.fromhex(block.block_hash), block.signature
        ):
            return _fail(block, checked_blocks, checked_entries, "signature ML-DSA invalide")
        prev = block.block_hash
    head = blocks[-1].block_hash if blocks else None
    if expected_head is not None and expected_head != head:
        # Seule parade à une troncature de la fin de chaîne : comparer à une tête ancrée hors base.
        tail = blocks[-1] if blocks else None
        return {
            "ok": False,
            "blocks_checked": len(blocks),
            "entries_checked": checked_entries,
            "first_invalid": {
                "block_index": tail.index if tail else None,
                "entry_id": None,
                "reason": "tête de chaîne différente de l'ancrage externe (blocs supprimés ?)",
            },
            "head_hash": head,
        }
    pending = len(pending_entries(db, org_id))
    return {
        "head_hash": head,
        "warnings": warnings,
        "ok": True,
        "blocks_checked": len(blocks),
        "entries_checked": checked_entries,
        "pending_entries": pending,
        "first_invalid": None,
    }


def proof_for(db: Session, org_id: uuid.UUID, entry: LedgerEntry) -> dict[str, Any] | None:
    if entry.block_id is None:
        return None
    block = db.get(LedgerBlock, entry.block_id)
    siblings = list(
        db.scalars(
            select(LedgerEntry)
            .where(LedgerEntry.block_id == block.id)
            .order_by(LedgerEntry.position)
        )
    )
    shas = [e.evidence_sha256 for e in siblings]
    proof = inclusion_proof(shas, entry.position or 0)
    return {
        "evidence_sha256": entry.evidence_sha256,
        "block_index": block.index,
        "merkle_root": block.merkle_root,
        "block_hash": block.block_hash,
        "proof": proof,
        "valid": verify_inclusion(entry.evidence_sha256, proof, block.merkle_root),
    }
