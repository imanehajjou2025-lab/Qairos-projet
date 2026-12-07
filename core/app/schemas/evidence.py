"""Schémas des preuves, des imports de paquets et des référentiels importés."""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models import EvidenceKind, EvidenceSource, ImportStatus, ReferenceImportStatus


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    created_by: uuid.UUID | None
    kind: EvidenceKind
    source: EvidenceSource
    title: str
    original_filename: str
    mime: str
    size_bytes: int
    sha256: str
    expires_at: datetime | None


class EvidenceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    expires_at: datetime | None = None


class EvidenceVerifyOut(BaseModel):
    ok: bool
    reason: str | None = None
    expected: str
    actual: str | None = None


class EvidenceLinkCreate(BaseModel):
    entity_type: str = Field(min_length=1, max_length=50)
    entity_id: uuid.UUID
    relation: str = Field(default="supports", min_length=1, max_length=30)


class EvidenceLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    relation: str
    created_by: uuid.UUID | None
    created_at: datetime


class ImportBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    created_by: uuid.UUID | None
    tool: str
    status: ImportStatus
    scope_id: uuid.UUID | None
    package_evidence_id: uuid.UUID | None
    task_id: uuid.UUID | None
    campaign: dict[str, Any] | None
    results: list[dict[str, Any]]
    files_total: int
    files_ok: int
    files_failed: int
    files_skipped: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None


class ReferenceImportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    source: str
    source_url: str | None
    version: str | None
    published_on: date | None
    fetched_at: datetime
    sha256: str
    record_count: int
    status: ReferenceImportStatus
    notes: str | None
