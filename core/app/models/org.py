"""M1 — organisations, utilisateurs et journal d'audit."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, OrgScopedMixin, TimestampMixin, str_enum


class Role(enum.StrEnum):
    """Rôle principal d'un utilisateur. Des rôles additionnels (système ou personnalisés)
    peuvent s'y ajouter (`user_roles`) ; `ai_service` est réservé aux comptes de service."""

    ADMIN = "admin"
    RSSI = "rssi"
    ANALYST = "analyst"
    AUDITOR = "auditor"
    EXECUTIVE = "executive"
    AI_SERVICE = "ai_service"


class SizeBand(enum.StrEnum):
    MICRO = "micro"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class Organization(IdMixin, TimestampMixin, Base):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    # Profil : alimente l'applicabilité des exigences (phase 3D).
    sector: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(2))
    size_band: Mapped[SizeBand | None] = mapped_column(str_enum(SizeBand, "size_band"))
    scope_description: Mapped[str | None] = mapped_column(Text)
    profile: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


class User(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(
        Enum(
            Role,
            name="user_role",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=lambda e: [m.value for m in e],
        )
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Administrateur d'une entreprise : crée et suit ses dossiers d'étude.
    is_consultant: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Accordé uniquement en ligne de commande : gère les entreprises et voit leurs comptes.
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    organization: Mapped[Organization] = relationship(lazy="joined")


class AuditLog(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "audit_logs"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(100), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(100))
    entity_id: Mapped[uuid.UUID | None]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    ip: Mapped[str | None] = mapped_column(INET)
