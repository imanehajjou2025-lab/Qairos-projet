"""M1 — RBAC en données, sessions, séparation des tâches, analyse et revues d'accès."""

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditedMixin, Base, IdMixin, OrgScopedMixin, TimestampMixin, str_enum
from app.models.collect import Confidence, Severity


class RoleDefinition(IdMixin, TimestampMixin, OrgScopedMixin, AuditedMixin, Base):
    """Rôle d'une organisation : système (amorcé) ou personnalisé."""

    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("org_id", "code"),
        CheckConstraint("code ~ '^[a-z][a-z0-9_]{1,49}$'", name="code_format"),
    )

    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class RolePermission(OrgScopedMixin, Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    permission_code: Mapped[str] = mapped_column(String(100), primary_key=True)


class UserRole(OrgScopedMixin, Base):
    """Rôles additionnels d'un utilisateur (en plus de son rôle principal)."""

    __tablename__ = "user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class SessionKind(enum.StrEnum):
    LOGIN = "login"
    SERVICE = "service"


class UserSession(IdMixin, OrgScopedMixin, Base):
    """Session révocable : son id est le `jti` du jeton."""

    __tablename__ = "user_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[SessionKind] = mapped_column(str_enum(SessionKind, "session_kind"))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(300))


class SodScope(enum.StrEnum):
    STATIC = "static"
    ENTITY = "entity"


class SodRule(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "sod_rules"
    __table_args__ = (UniqueConstraint("org_id", "code"),)

    code: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text)
    action_a: Mapped[str] = mapped_column(String(100))
    action_b: Mapped[str] = mapped_column(String(100))
    scope: Mapped[SodScope] = mapped_column(str_enum(SodScope, "sod_scope"))
    severity: Mapped[Severity] = mapped_column(str_enum(Severity, "sod_severity"))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class AccessFindingKind(enum.StrEnum):
    INACTIVE_ACCOUNT = "inactive_account"
    EXCESSIVE_PRIVILEGE = "excessive_privilege"
    SOD_CONFLICT = "sod_conflict"
    REVIEW_OVERDUE = "review_overdue"


class AccessFindingStatus(enum.StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class AccessFinding(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Anomalie de gouvernance des accès. Une suggestion : aucun droit n'est modifié seul."""

    __tablename__ = "access_findings"
    __table_args__ = (UniqueConstraint("org_id", "fingerprint"),)

    kind: Mapped[AccessFindingKind] = mapped_column(
        str_enum(AccessFindingKind, "access_finding_kind")
    )
    fingerprint: Mapped[str] = mapped_column(String(200))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    severity: Mapped[Severity] = mapped_column(str_enum(Severity, "access_finding_severity"))
    confidence: Mapped[Confidence] = mapped_column(
        str_enum(Confidence, "access_finding_confidence")
    )
    justification: Mapped[str] = mapped_column(Text)
    recommended_action: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    status: Mapped[AccessFindingStatus] = mapped_column(
        str_enum(AccessFindingStatus, "access_finding_status"),
        default=AccessFindingStatus.OPEN,
        server_default=AccessFindingStatus.OPEN.value,
    )
    first_detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decision_note: Mapped[str | None] = mapped_column(Text)


class AccessReviewStatus(enum.StrEnum):
    OPEN = "open"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class AccessReview(IdMixin, TimestampMixin, OrgScopedMixin, AuditedMixin, Base):
    __tablename__ = "access_reviews"

    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[AccessReviewStatus] = mapped_column(
        str_enum(AccessReviewStatus, "access_review_status"),
        default=AccessReviewStatus.OPEN,
        server_default=AccessReviewStatus.OPEN.value,
    )
    due_date: Mapped[date | None] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReviewDecision(enum.StrEnum):
    PENDING = "pending"
    KEEP = "keep"
    REVOKE = "revoke"
    MODIFY = "modify"


class AccessReviewItem(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "access_review_items"
    __table_args__ = (UniqueConstraint("review_id", "user_id"),)

    review_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("access_reviews.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    decision: Mapped[ReviewDecision] = mapped_column(
        str_enum(ReviewDecision, "review_decision"),
        default=ReviewDecision.PENDING,
        server_default=ReviewDecision.PENDING.value,
    )
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    comment: Mapped[str | None] = mapped_column(Text)
    applied_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
