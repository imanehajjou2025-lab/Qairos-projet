"""Preuves : dépôt, consultation, téléchargement, vérification d'intégrité, rattachements."""

import uuid

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.deps import DbSession, client_ip, get_in_org, require_permission
from app.models import Evidence, EvidenceKind, EvidenceLink, EvidenceSource, User
from app.schemas.evidence import (
    EvidenceLinkCreate,
    EvidenceLinkOut,
    EvidenceOut,
    EvidenceUpdate,
    EvidenceVerifyOut,
)
from app.services import audit, events
from app.services import evidence as svc

router = APIRouter(prefix="/evidence", tags=["preuves"])

Reader = Depends(require_permission("evidence.read"))
Writer = Depends(require_permission("evidence.write"))


@router.post("", response_model=EvidenceOut, status_code=status.HTTP_201_CREATED)
def upload_evidence(
    request: Request,
    db: DbSession,
    file: UploadFile = File(...),  # noqa: B008
    title: str | None = Form(default=None, max_length=300),
    kind: EvidenceKind = Form(default=EvidenceKind.DOCUMENT),
    user: User = Writer,
) -> Evidence:
    evidence = svc.create_evidence(
        db,
        user,
        user.org_id,
        file.file,
        filename=file.filename,
        mime=file.content_type,
        title=title,
        kind=kind,
        source=EvidenceSource.UPLOAD,
    )
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="evidence.upload",
        entity_type="evidence",
        entity_id=evidence.id,
        payload={"sha256": evidence.sha256, "size": evidence.size_bytes},
        ip=client_ip(request),
    )
    events.emit(db, user.org_id, "evidence.created", "evidence", evidence.id)
    db.commit()
    return evidence


@router.get("", response_model=list[EvidenceOut])
def list_evidence(
    db: DbSession,
    user: User = Reader,
    kind: EvidenceKind | None = None,
    sha256: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Evidence]:
    stmt = select(Evidence).where(Evidence.org_id == user.org_id)
    if kind:
        stmt = stmt.where(Evidence.kind == kind)
    if sha256:
        stmt = stmt.where(Evidence.sha256 == sha256.lower())
    if entity_type and entity_id:
        stmt = stmt.where(
            Evidence.id.in_(
                select(EvidenceLink.evidence_id).where(
                    EvidenceLink.org_id == user.org_id,
                    EvidenceLink.entity_type == entity_type,
                    EvidenceLink.entity_id == entity_id,
                )
            )
        )
    stmt = stmt.order_by(Evidence.created_at.desc(), Evidence.id)
    return list(db.scalars(stmt.limit(min(max(limit, 1), 500)).offset(max(offset, 0))))


@router.get("/{evidence_id}", response_model=EvidenceOut)
def get_evidence(evidence_id: uuid.UUID, db: DbSession, user: User = Reader) -> Evidence:
    return get_in_org(db, Evidence, evidence_id, user.org_id)


@router.patch("/{evidence_id}", response_model=EvidenceOut)
def update_evidence(
    evidence_id: uuid.UUID,
    body: EvidenceUpdate,
    request: Request,
    db: DbSession,
    user: User = Writer,
) -> Evidence:
    """Seuls le titre et l'échéance sont modifiables : le contenu ne change jamais."""
    evidence = get_in_org(db, Evidence, evidence_id, user.org_id)
    changes = body.model_dump(exclude_unset=True)
    if "title" in changes and changes["title"] is None:
        changes.pop("title")
    for field, value in changes.items():
        setattr(evidence, field, value)
    if changes:
        audit.record(
            db,
            org_id=user.org_id,
            user_id=user.id,
            action="evidence.update",
            entity_type="evidence",
            entity_id=evidence.id,
            payload={k: str(v) for k, v in changes.items()},
            ip=client_ip(request),
        )
        db.commit()
    return evidence


@router.get("/{evidence_id}/download")
def download_evidence(evidence_id: uuid.UUID, db: DbSession, user: User = Reader) -> Response:
    evidence = get_in_org(db, Evidence, evidence_id, user.org_id)
    # Toujours en pièce jointe, jamais interprété par le navigateur (contenu non fiable).
    disposition = f"attachment; filename*=UTF-8''{_quote(evidence.original_filename)}"
    return StreamingResponse(
        svc.iter_file(evidence),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": disposition,
            "X-Content-Type-Options": "nosniff",
            "X-Evidence-SHA256": evidence.sha256,
            "Content-Length": str(evidence.size_bytes),
        },
    )


def _quote(name: str) -> str:
    from urllib.parse import quote

    return quote(name, safe="")


@router.post("/{evidence_id}/verify", response_model=EvidenceVerifyOut)
def verify_evidence(
    evidence_id: uuid.UUID, db: DbSession, user: User = Reader
) -> dict[str, object]:
    return svc.verify(get_in_org(db, Evidence, evidence_id, user.org_id))


@router.post(
    "/{evidence_id}/links", response_model=EvidenceLinkOut, status_code=status.HTTP_201_CREATED
)
def add_evidence_link(
    evidence_id: uuid.UUID,
    body: EvidenceLinkCreate,
    request: Request,
    response: Response,
    db: DbSession,
    user: User = Writer,
) -> EvidenceLink:
    evidence = get_in_org(db, Evidence, evidence_id, user.org_id)
    link, created = svc.add_link(
        db, user, evidence, body.entity_type, body.entity_id, body.relation
    )
    if created:
        audit.record(
            db,
            org_id=user.org_id,
            user_id=user.id,
            action="evidence.link",
            entity_type="evidence",
            entity_id=evidence.id,
            payload={"entity_type": body.entity_type, "entity_id": str(body.entity_id)},
            ip=client_ip(request),
        )
    else:
        response.status_code = status.HTTP_200_OK
    db.commit()
    return link


@router.get("/{evidence_id}/links", response_model=list[EvidenceLinkOut])
def list_evidence_links(
    evidence_id: uuid.UUID, db: DbSession, user: User = Reader
) -> list[EvidenceLink]:
    evidence = get_in_org(db, Evidence, evidence_id, user.org_id)
    return list(
        db.scalars(
            select(EvidenceLink)
            .where(EvidenceLink.evidence_id == evidence.id)
            .order_by(EvidenceLink.created_at)
        )
    )


@router.delete("/{evidence_id}/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evidence_link(
    evidence_id: uuid.UUID, link_id: uuid.UUID, request: Request, db: DbSession, user: User = Writer
) -> None:
    evidence = get_in_org(db, Evidence, evidence_id, user.org_id)
    link = get_in_org(db, EvidenceLink, link_id, user.org_id)
    if link.evidence_id != evidence.id:
        from app.errors import not_found

        raise not_found()
    db.delete(link)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="evidence.unlink",
        entity_type="evidence",
        entity_id=evidence.id,
        payload={"entity_type": link.entity_type, "entity_id": str(link.entity_id)},
        ip=client_ip(request),
    )
    db.commit()
