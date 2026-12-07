"""Noyau transverse : événements de domaine, preuves, lots d'import, données de référence."""

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditedMixin, Base, IdMixin, OrgScopedMixin, TimestampMixin, str_enum


class DomainEvent(IdMixin, OrgScopedMixin, Base):
    """Événement écrit dans la transaction du changement (modèle « outbox »)."""

    __tablename__ = "domain_events"
    __table_args__ = (
        Index(
            "ix_domain_events_pending",
            "created_at",
            postgresql_where=text("processed_at IS NULL"),
        ),
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    kind: Mapped[str] = mapped_column(String(100), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(100))
    entity_id: Mapped[uuid.UUID | None]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error: Mapped[str | None] = mapped_column(Text)


class EvidenceKind(enum.StrEnum):
    TOOL_REPORT = "tool_report"
    DOCUMENT = "document"
    EXPORT = "export"
    ATTESTATION = "attestation"
    PACKAGE = "package"


class EvidenceSource(enum.StrEnum):
    UPLOAD = "upload"
    IMPORT = "import"
    GENERATED = "generated"


class Evidence(IdMixin, TimestampMixin, OrgScopedMixin, AuditedMixin, Base):
    """Fichier de preuve, stocké par son empreinte SHA-256 (jamais écrasé)."""

    __tablename__ = "evidence"
    __table_args__ = (CheckConstraint("size_bytes >= 0", name="size_positive"),)

    kind: Mapped[EvidenceKind] = mapped_column(str_enum(EvidenceKind, "evidence_kind"))
    source: Mapped[EvidenceSource] = mapped_column(str_enum(EvidenceSource, "evidence_source"))
    title: Mapped[str] = mapped_column(String(300))
    original_filename: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(150))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    storage_key: Mapped[str] = mapped_column(String(200))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EvidenceLink(IdMixin, OrgScopedMixin, Base):
    """Rattache une preuve à n'importe quel objet de l'organisation."""

    __tablename__ = "evidence_links"
    __table_args__ = (
        UniqueConstraint("evidence_id", "entity_type", "entity_id", "relation"),
        Index("ix_evidence_links_entity", "entity_type", "entity_id"),
    )

    evidence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), index=True
    )
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID]
    relation: Mapped[str] = mapped_column(String(30), default="supports", server_default="supports")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ImportStatus(enum.StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class ImportBatch(IdMixin, TimestampMixin, OrgScopedMixin, AuditedMixin, Base):
    """Un paquet de rapports importé (cf. contracts/lab-package.md) et son résultat par fichier."""

    __tablename__ = "import_batches"

    tool: Mapped[str] = mapped_column(String(50))
    status: Mapped[ImportStatus] = mapped_column(
        str_enum(ImportStatus, "import_status"),
        default=ImportStatus.PENDING,
        server_default=ImportStatus.PENDING.value,
    )
    scope_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("scopes.id", ondelete="SET NULL"))
    package_evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("evidence.id", ondelete="SET NULL")
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"))
    campaign: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    manifest: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    files_total: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    files_ok: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    files_failed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    files_skipped: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReferenceImportStatus(enum.StrEnum):
    LOADED = "loaded"
    FAILED = "failed"
    SUPERSEDED = "superseded"


class ReferenceImport(IdMixin, TimestampMixin, Base):
    """Traçabilité d'un chargement de données de référence **globales** (CVE, KEV, EPSS,
    référentiels…) : source, version, date de publication, empreinte. Sans `org_id`."""

    __tablename__ = "reference_imports"
    __table_args__ = (UniqueConstraint("kind", "sha256"),)

    kind: Mapped[str] = mapped_column(String(50), index=True)
    source: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(Text)
    version: Mapped[str] = mapped_column(String(100))
    published_on: Mapped[date | None] = mapped_column(Date)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sha256: Mapped[str] = mapped_column(String(64))
    record_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[ReferenceImportStatus] = mapped_column(
        str_enum(ReferenceImportStatus, "reference_import_status"),
        default=ReferenceImportStatus.LOADED,
        server_default=ReferenceImportStatus.LOADED.value,
    )
    loaded_by: Mapped[str] = mapped_column(String(254))
    notes: Mapped[str | None] = mapped_column(Text)
