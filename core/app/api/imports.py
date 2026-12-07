"""Imports de paquets de laboratoire (cf. contracts/lab-package.md) et leur rapport."""

import uuid

from fastapi import APIRouter, File, Form, Request, UploadFile, status
from sqlalchemy import select

from app.config import get_settings
from app.deps import Collector, DbSession, client_ip, get_in_org
from app.models import (
    EvidenceKind,
    EvidenceSource,
    ImportBatch,
    Task,
    TaskStatus,
)
from app.schemas.crypto import TaskOut
from app.schemas.evidence import ImportBatchOut
from app.services import audit
from app.services import evidence as evidence_svc
from app.services.ingestion import load_active_scope

router = APIRouter(prefix="/imports", tags=["imports"])


@router.post("/packages", response_model=TaskOut, status_code=status.HTTP_202_ACCEPTED)
def import_package(
    request: Request,
    db: DbSession,
    user: Collector,
    scope_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),  # noqa: B008
    tool: str = Form(default="lab-package", max_length=50),
) -> Task:
    """Dépose l'archive (conservée comme preuve) et lance son traitement en tâche de fond."""
    scope = load_active_scope(db, scope_id, user.org_id)
    package = evidence_svc.create_evidence(
        db,
        user,
        user.org_id,
        file.file,
        filename=file.filename,
        mime="application/zip",
        title=f"Paquet {file.filename or ''}".strip(),
        kind=EvidenceKind.PACKAGE,
        source=EvidenceSource.UPLOAD,
        max_bytes=get_settings().max_package_mb * 2**20,
    )
    task = Task(
        org_id=user.org_id,
        kind="import_package",
        status=TaskStatus.PENDING,
        created_by=user.id,
        params={"scope_id": str(scope.id), "evidence_id": str(package.id)},
    )
    db.add(task)
    db.flush()
    batch = ImportBatch(
        org_id=user.org_id,
        created_by=user.id,
        tool=tool,
        scope_id=scope.id,
        package_evidence_id=package.id,
        task_id=task.id,
    )
    db.add(batch)
    db.flush()
    task.params = {**task.params, "import_id": str(batch.id)}
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="import.requested",
        entity_type="import_batch",
        entity_id=batch.id,
        payload={"scope": scope.name, "sha256": package.sha256},
        ip=client_ip(request),
    )
    db.commit()

    from app.tasks.imports import import_package as import_task

    import_task.delay(str(batch.id))
    db.refresh(task)
    return task


@router.get("", response_model=list[ImportBatchOut])
def list_imports(db: DbSession, user: Collector, limit: int = 50) -> list[ImportBatch]:
    stmt = (
        select(ImportBatch)
        .where(ImportBatch.org_id == user.org_id)
        .order_by(ImportBatch.created_at.desc())
        .limit(min(max(limit, 1), 200))
    )
    return list(db.scalars(stmt))


@router.get("/{import_id}", response_model=ImportBatchOut)
def get_import(import_id: uuid.UUID, db: DbSession, user: Collector) -> ImportBatch:
    return get_in_org(db, ImportBatch, import_id, user.org_id)
