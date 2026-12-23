"""Traçabilité et brouillons de l'IA : requêtes, analyses, plans de migration (jamais exécutés)."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, OrgScopedMixin, TimestampMixin, str_enum


class AiRequestStatus(enum.StrEnum):
    OK = "ok"
    REJECTED = "rejected"  # sortie reçue mais invalide (schéma, références)
    UNAVAILABLE = "unavailable"  # service absent, désactivé ou modèle injoignable
    ERROR = "error"


class AiRequest(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Une interaction avec le service IA : qui, quoi, quel contexte (empreinte), quel résultat."""

    __tablename__ = "ai_requests"

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    task: Mapped[str] = mapped_column(String(30))
    status: Mapped[AiRequestStatus] = mapped_column(str_enum(AiRequestStatus, "ai_request_status"))
    question: Mapped[str | None] = mapped_column(Text)
    bundle_sha256: Mapped[str | None] = mapped_column(String(64))
    entity_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    model: Mapped[str | None] = mapped_column(String(100))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    response_sha256: Mapped[str | None] = mapped_column(String(64))
    error_code: Mapped[str | None] = mapped_column(String(50))
    error_message: Mapped[str | None] = mapped_column(String(500))


class AiDraftStatus(enum.StrEnum):
    DRAFT = "draft"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"


class AiAnalysis(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Sortie de l'IA (analyse, réponse, synthèse) : toujours un brouillon, source = ai."""

    __tablename__ = "ai_analyses"

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_requests.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[AiDraftStatus] = mapped_column(
        str_enum(AiDraftStatus, "ai_draft_status"),
        default=AiDraftStatus.DRAFT,
        server_default=AiDraftStatus.DRAFT.value,
    )
    source: Mapped[str] = mapped_column(String(10), default="ai", server_default="ai")
    answer: Mapped[str] = mapped_column(Text)
    recommendations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    missing_info: Mapped[list[str]] = mapped_column(JSONB, default=list)
    confidence: Mapped[str | None] = mapped_column(String(10))
    limits: Mapped[str | None] = mapped_column(Text)
    verification: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    model: Mapped[str | None] = mapped_column(String(100))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlanStatus(enum.StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"


class MigrationPlan(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Plan de migration PQC proposé par l'IA, validé par le Core puis approuvé par un humain.
    Approuver n'exécute rien : l'exécution reste une action humaine hors de QAIROS."""

    __tablename__ = "migration_plans"

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_requests.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[PlanStatus] = mapped_column(
        str_enum(PlanStatus, "plan_status"),
        default=PlanStatus.DRAFT,
        server_default=PlanStatus.DRAFT.value,
    )
    source: Mapped[str] = mapped_column(String(10), default="ai", server_default="ai")
    # étapes + verdict du validateur déterministe (ok, errors, warnings) pour chacune
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    missing_info: Mapped[list[str]] = mapped_column(JSONB, default=list)
    confidence: Mapped[str | None] = mapped_column(String(10))
    verification: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    model: Mapped[str | None] = mapped_column(String(100))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(1000))


class AiConversation(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Dialogue d'un utilisateur avec l'assistant (4E) : privé à son auteur, mémoire bornée."""

    __tablename__ = "ai_conversations"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), default="Nouvelle conversation")
    summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    summarized_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    archived: Mapped[bool] = mapped_column(default=False, server_default="false")


class AiMessage(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Un tour de parole. Les réponses de l'IA pointent vers leur brouillon (`ai_analyses`)."""

    __tablename__ = "ai_messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(10))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    intent: Mapped[str | None] = mapped_column(String(20))
    entity_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ai_analyses.id", ondelete="SET NULL")
    )
