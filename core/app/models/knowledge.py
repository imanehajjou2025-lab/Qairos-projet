"""Base de connaissances (RAG) : documents découpés en passages, avec embeddings pgvector.

Cloisonnement : `org_id` NULL = corpus de référence commun (référentiels) lisible par toutes les
organisations ; sinon le document n'est visible que de son organisation. Le filtre (organisation,
classification) est appliqué DANS la requête de recherche, avant tout classement vectoriel.
"""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

from app.models.base import Base, IdMixin, TimestampMixin, str_enum

EMBED_DIM = 1024  # bge-m3


class Vector(UserDefinedType):
    """Type `vector(n)` de pgvector, sans dépendance supplémentaire (texte « [0.1,0.2,…] »)."""

    cache_ok = True

    def __init__(self, dim: int) -> None:
        self.dim = dim

    def get_col_spec(self, **_: Any) -> str:
        return f"vector({self.dim})"

    def bind_processor(self, dialect: Any) -> Any:
        return lambda v: None if v is None else "[" + ",".join(f"{x:.7g}" for x in v) + "]"

    def result_processor(self, dialect: Any, coltype: Any) -> Any:
        return lambda v: None if v is None else [float(x) for x in str(v).strip("[]").split(",")]


class Classification(enum.StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"


class KbDocumentKind(enum.StrEnum):
    FRAMEWORK = (
        "framework"  # généré depuis un référentiel du Core (identifiants + intitulés courts)
    )
    UPLOAD = "upload"  # document importé par l'organisation


class KbDocumentStatus(enum.StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class KbDocument(IdMixin, TimestampMixin, Base):
    __tablename__ = "kb_documents"
    __table_args__ = (UniqueConstraint("org_id", "sha256", name="uq_kb_documents_org_sha256"),)

    org_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=True
    )
    kind: Mapped[KbDocumentKind] = mapped_column(str_enum(KbDocumentKind, "kb_document_kind"))
    framework_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("frameworks.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    filename: Mapped[str | None] = mapped_column(String(300))
    mime: Mapped[str | None] = mapped_column(String(100))
    sha256: Mapped[str] = mapped_column(String(64))
    classification: Mapped[Classification] = mapped_column(
        str_enum(Classification, "kb_classification"),
        default=Classification.INTERNAL,
        server_default=Classification.INTERNAL.value,
    )
    status: Mapped[KbDocumentStatus] = mapped_column(
        str_enum(KbDocumentStatus, "kb_document_status"),
        default=KbDocumentStatus.ACTIVE,
        server_default=KbDocumentStatus.ACTIVE.value,
    )
    language: Mapped[str] = mapped_column(String(8), default="fr", server_default="fr")
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    embedded_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # L'importeur confirme détenir le droit d'utiliser ce document (copie sous licence, texte officiel…).
    rights_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # signaux d'injection détectés à l'import : signalés, jamais exécutés
    signals: Mapped[dict[str, int]] = mapped_column(JSONB, default=dict, server_default="{}")
    version: Mapped[str | None] = mapped_column(String(50))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class KbChunk(IdMixin, TimestampMixin, Base):
    __tablename__ = "kb_chunks"
    __table_args__ = (
        Index("ix_kb_chunks_tsv", "tsv", postgresql_using="gin"),
        Index("ix_kb_chunks_document_id_ordinal", "document_id", "ordinal"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("kb_documents.id", ondelete="CASCADE"), index=True
    )
    # dénormalisés pour filtrer sans jointure avant le classement
    org_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=True
    )
    classification: Mapped[Classification] = mapped_column(
        str_enum(Classification, "kb_classification")
    )
    ordinal: Mapped[int] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(String(200))
    page: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBED_DIM), nullable=True)
    embed_model: Mapped[str | None] = mapped_column(String(100))
    tsv: Mapped[str | None] = mapped_column(
        TSVECTOR, Computed("to_tsvector('french', text)", persisted=True)
    )
