"""Base de connaissances (RAG) : import de documents, recherche filtrée, questions citées.

Cloisonnement : un document est visible de son organisation, plus le corpus commun (référentiels). La
classification (public / interne / confidentiel) filtre selon le rôle AVANT toute recherche.
Interroger l'IA exige `ai.use` en plus de `knowledge.read` ; chercher sans IA ne l'exige pas.
"""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.config import get_settings
from app.deps import CurrentOrg, DbSession, require_permission
from app.errors import forbidden, not_found
from app.models import AiAnalysis, Classification, KbChunk, KbDocument, KbDocumentStatus, User
from app.services import ai as ai_svc
from app.services import knowledge as svc
from app.services import rbac

router = APIRouter(prefix="/knowledge", tags=["Base de connaissances"])
Reader = Depends(require_permission("knowledge.read"))
Writer = Depends(require_permission("knowledge.write"))
Manager = Depends(require_permission("knowledge.manage"))
Asker = Depends(require_permission("ai.use"))


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID | None
    kind: str
    framework_id: uuid.UUID | None
    title: str
    filename: str | None
    classification: str
    status: str
    chunk_count: int
    embedded_count: int
    signals: dict[str, int]
    version: str | None
    created_at: datetime


class UploadOut(BaseModel):
    document: DocumentOut
    already_present: bool
    embedded: int
    embed_error: str | None


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)


class HitOut(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    framework: str | None
    section: str | None
    page: int | None
    text: str
    cosine: float | None
    lexical: float
    score: float


class SearchOut(BaseModel):
    mode: str
    abstained: bool
    best_cosine: float | None
    reason: str | None
    hits: list[HitOut]


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


class AnswerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_id: uuid.UUID
    answer: str
    citations: list[dict[str, Any]]
    missing_info: list[str]
    confidence: str | None
    limits: str | None
    verification: dict[str, Any]
    model: str | None
    created_at: datetime


class StatusOut(BaseModel):
    documents: int
    chunks: int
    embedded: int
    shared_documents: int
    classifications: list[str]


def _run(fn, *args, **kwargs):  # type: ignore[no-untyped-def]
    try:
        return fn(*args, **kwargs)
    except svc.KnowledgeError as exc:
        raise HTTPException(exc.status, exc.message) from exc
    except ai_svc.AiFailedError as exc:
        raise HTTPException(exc.status, exc.message) from exc


def _visible(db: DbSession, user: User, doc_id: uuid.UUID) -> KbDocument:
    doc = db.get(KbDocument, doc_id)
    if doc is None or not (doc.org_id == user.org_id or doc.org_id is None):
        raise not_found()
    if doc.classification.value not in svc.allowed_classifications(db, user):
        raise not_found()  # on ne révèle pas l'existence d'un document au-dessus de son niveau
    return doc


@router.get("/status", response_model=StatusOut)
def kb_status(db: DbSession, org: CurrentOrg, user: User = Reader) -> StatusOut:
    levels = svc.allowed_classifications(db, user)
    scope = (KbChunk.org_id == user.org_id) | KbChunk.org_id.is_(None)
    docs = (svc.document_scope(user)) & (KbDocument.status == KbDocumentStatus.ACTIVE)
    return StatusOut(
        documents=db.scalar(select(func.count()).where(docs, KbDocument.classification.in_(levels))) or 0,
        chunks=db.scalar(select(func.count()).where(scope, KbChunk.classification.in_(levels))) or 0,
        embedded=db.scalar(
            select(func.count()).where(scope, KbChunk.classification.in_(levels), KbChunk.embedding.is_not(None))
        ) or 0,
        shared_documents=db.scalar(select(func.count()).where(KbDocument.org_id.is_(None), KbDocument.status == KbDocumentStatus.ACTIVE)) or 0,
        classifications=levels,
    )  # fmt: skip


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(db: DbSession, org: CurrentOrg, user: User = Reader) -> list[KbDocument]:
    levels = svc.allowed_classifications(db, user)
    return list(
        db.scalars(
            select(KbDocument)
            .where(svc.document_scope(user), KbDocument.status == KbDocumentStatus.ACTIVE,
                   KbDocument.classification.in_(levels))
            .order_by(KbDocument.org_id.is_(None).desc(), KbDocument.title)
        )
    )  # fmt: skip


@router.get("/documents/{doc_id}", response_model=DocumentOut)
def get_document(
    doc_id: uuid.UUID, db: DbSession, org: CurrentOrg, user: User = Reader
) -> KbDocument:
    return _visible(db, user, doc_id)


@router.post("/documents", response_model=UploadOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    db: DbSession,
    org: CurrentOrg,
    file: UploadFile = File(...),  # noqa: B008
    title: str | None = Form(default=None, max_length=300),
    classification: Classification = Form(default=Classification.INTERNAL),
    rights_confirmed: bool = Form(default=False),
    user: User = Writer,
) -> UploadOut:
    """Importe un document (txt, md, docx, pdf avec texte). Les instructions qu'il contient sont des
    données : elles sont signalées, jamais exécutées."""
    if (
        classification == Classification.CONFIDENTIAL
        and "knowledge.read.confidential" not in rbac.effective_permissions(db, user)
    ):
        raise forbidden()  # on ne dépose pas ce qu'on ne pourrait pas relire
    name = file.filename or "document"
    data = file.file.read(get_settings().kb_max_upload_mb * 1024 * 1024 + 1)
    result = _run(
        svc.ingest_document, db, user, title=(title or name.rsplit(".", 1)[0]), filename=name,
        mime=file.content_type, data=data, classification=classification, rights_confirmed=rights_confirmed,
    )  # fmt: skip
    return UploadOut(
        document=DocumentOut.model_validate(result.document), already_present=result.already_present,
        embedded=result.embedded, embed_error=result.embed_error,
    )  # fmt: skip


@router.post("/documents/{doc_id}/archive", response_model=DocumentOut)
def archive_document(
    doc_id: uuid.UUID, db: DbSession, org: CurrentOrg, user: User = Manager
) -> KbDocument:
    doc = _visible(db, user, doc_id)
    _run(svc.archive_document, db, user, doc)
    return doc


@router.post("/ingest-frameworks")
def ingest_frameworks(db: DbSession, org: CurrentOrg, user: User = Manager) -> dict[str, Any]:
    """Un document commun par référentiel (identifiants + intitulés courts, jamais le texte des normes)."""
    results = _run(svc.ingest_frameworks, db, user)
    return {
        "documents": len(results),
        "created": sum(1 for r in results if not r.already_present),
        "embedded": sum(r.embedded for r in results),
        "embed_error": next((r.embed_error for r in results if r.embed_error), None),
    }


@router.post("/reindex")
def reindex(db: DbSession, org: CurrentOrg, user: User = Manager) -> dict[str, Any]:
    embedded, remaining, error = _run(svc.reindex, db, user)
    return {"embedded": embedded, "remaining": remaining, "embed_error": error}


@router.post("/search", response_model=SearchOut)
def search(body: SearchIn, db: DbSession, org: CurrentOrg, user: User = Reader) -> SearchOut:
    out = svc.search(db, user, body.query, top_k=body.top_k)
    return SearchOut(
        mode=out.mode, abstained=out.abstained, best_cosine=out.best_cosine, reason=out.reason,
        hits=[HitOut(**{k: getattr(h, k) for k in HitOut.model_fields}) for h in out.hits],
    )  # fmt: skip


@router.post("/ask", response_model=AnswerOut)
def ask(body: AskIn, db: DbSession, org: CurrentOrg, user: User = Asker) -> AiAnalysis:
    """Réponse fondée sur les documents visibles de l'utilisateur, avec citations vérifiées par le Core ;
    si rien n'est assez pertinent, le Core s'abstient sans interroger le modèle."""
    if "knowledge.read" not in rbac.effective_permissions(db, user):
        raise forbidden()
    result = _run(svc.ask, db, user, body.question)
    db.commit()
    db.refresh(result.analysis)
    return result.analysis
