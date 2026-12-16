# ruff: noqa: E501
"""Émission de certificats de conformité : instantané signé ML-DSA, scellé à son tour dans le registre."""

import io
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engines.ledger import inclusion_proof
from app.engines.ledger.anchors import record_sha256
from app.engines.ledger.certificate import FORMAT, canonical, signed_digest, token_b64
from app.errors import conflict, not_found
from app.models import (
    Evidence,
    EvidenceKind,
    EvidenceSource,
    LedgerAnchor,
    LedgerBlock,
    LedgerEntry,
    LedgerKey,
    Organization,
    User,
)
from app.services import compliance as compliance_svc
from app.services import evidence as evidence_svc
from app.services import ledger_keys as keys_svc
from app.services import ledger_signer as signer

MAX_EVIDENCE = 200


def issue(db: Session, user: User, *, title: str, statement: str, evidence_ids: list[uuid.UUID]) -> tuple[dict[str, Any], Evidence]:
    org_id = user.org_id
    if not evidence_ids or len(evidence_ids) > MAX_EVIDENCE:
        raise conflict(f"Indiquez entre 1 et {MAX_EVIDENCE} preuves")
    entries = list(db.scalars(select(LedgerEntry).where(LedgerEntry.org_id == org_id, LedgerEntry.evidence_id.in_(evidence_ids))))
    if len(entries) != len(set(evidence_ids)):
        raise not_found()  # preuve inconnue ou d'une autre organisation : 404
    unsealed = [e for e in entries if e.block_id is None]
    if unsealed:
        raise conflict(f"{len(unsealed)} preuve(s) non scellée(s) : scellez le registre avant d'émettre le certificat")
    blocks = {b.id: b for b in db.scalars(select(LedgerBlock).where(LedgerBlock.id.in_({e.block_id for e in entries})))}
    head = db.scalar(select(LedgerBlock).where(LedgerBlock.org_id == org_id).order_by(LedgerBlock.index.desc()))
    all_blocks = {**blocks, head.id: head}
    siblings: dict[uuid.UUID, list[str]] = {}
    for bid in blocks:
        siblings[bid] = [e.evidence_sha256 for e in db.scalars(select(LedgerEntry).where(LedgerEntry.block_id == bid).order_by(LedgerEntry.position))]
    ev_rows = {e.id: e for e in db.scalars(select(Evidence).where(Evidence.id.in_(evidence_ids)))}
    org = db.get(Organization, org_id)
    key = keys_svc.signing_key(db, org_id)
    used_keys = {key.key_id, *(b.key_id for b in all_blocks.values())}
    keys = list(db.scalars(select(LedgerKey).where(LedgerKey.org_id == org_id, LedgerKey.key_id.in_(used_keys))))
    anchors = [a for a in db.scalars(select(LedgerAnchor).where(
        LedgerAnchor.org_id == org_id, LedgerAnchor.kind == "block", LedgerAnchor.status == "anchored",
        LedgerAnchor.block_index.in_({b.index for b in all_blocks.values()})))]
    cert: dict[str, Any] = {
        "format": FORMAT, "certificate_id": str(uuid.uuid4()), "issued_at": datetime.now(UTC).isoformat(),
        "organization": {"id": str(org_id), "slug": org.slug if org else "", "name": org.name if org else ""},
        "title": title, "statement": statement, "issued_by": str(user.id),
        "compliance": [{k: s[k] for k in s if k in ("code", "name", "version", "applicable", "counts", "compliance_rate", "coverage_rate", "unverified_sources")}
                       for s in compliance_svc.summary(db, org_id)],
        "evidence": [{"evidence_id": str(e.evidence_id), "title": ev_rows[e.evidence_id].title, "sha256": e.evidence_sha256,
                      "block_index": blocks[e.block_id].index,
                      "proof": inclusion_proof(siblings[e.block_id], e.position or 0)} for e in entries],
        "blocks": [{"index": b.index, "prev_hash": b.prev_hash, "merkle_root": b.merkle_root, "block_hash": b.block_hash,
                    "key_id": b.key_id, "created_at": b.created_at.isoformat(), "signature": b.signature.hex()}
                   for b in sorted(all_blocks.values(), key=lambda x: x.index)],
        "keys": [{"key_id": k.key_id, "algorithm": k.algorithm, "public_key": k.public_key.hex(), "status": k.status} for k in keys],
        "anchors": [{"sink": a.sink, "record": a.record, "record_sha256": a.record_sha256 or record_sha256(a.record),
                     "reference": a.reference, "token_b64": token_b64(a.token)} for a in anchors],
        "limits": "Prouve l'intégrité et la date des preuves listées ; ne prouve pas leur exactitude métier. "
                  "L'ancrage OpenTimestamps prouve une date (signature Bitcoin non post-quantique) ; l'intégrité à long terme repose sur ML-DSA-65.",
    }  # fmt: skip
    cert["signature"] = {"algorithm": signer.ALGORITHM, "key_id": key.key_id,
                         "value": signer.sign(signer.load_seed(org_id, key.key_id), signed_digest(cert)).hex()}
    payload = canonical(cert)
    ev = evidence_svc.create_evidence(
        db, user, org_id, io.BytesIO(payload), filename=f"certificat-{cert['certificate_id'][:8]}.json",
        mime="application/json", title=f"Certificat : {title}"[:200], kind=EvidenceKind.ATTESTATION,
        source=EvidenceSource.GENERATED)  # fmt: skip
    return cert, ev


def load(db: Session, org_id: uuid.UUID, evidence_id: uuid.UUID) -> dict[str, Any]:
    ev = db.scalar(select(Evidence).where(Evidence.id == evidence_id, Evidence.org_id == org_id,
                                          Evidence.kind == EvidenceKind.ATTESTATION))
    if ev is None:
        raise not_found()
    return json.loads(b"".join(evidence_svc.iter_file(ev)))
