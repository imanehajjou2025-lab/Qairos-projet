"""Collecte — périmètres autorisés, observations, provenance, rattachements aux actifs."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, OrgScopedMixin, TimestampMixin, str_enum


class ObservationType(enum.StrEnum):
    VULNERABILITY = "vulnerability"
    EXPOSURE = "exposure"
    CRYPTO = "crypto"
    ALERT = "alert"
    # Contrat v1.1 (ajout seul) : configuration vérifiée, logiciel détecté, secret exposé.
    CONFIGURATION = "configuration"
    SOFTWARE = "software"
    SECRET = "secret"  # noqa: S105 - nom de type, pas une valeur secrète


class Severity(enum.StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ObservationStatus(enum.StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"
    IGNORED = "ignored"


class Confidence(enum.StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Verification(enum.StrEnum):
    UNVERIFIED = "unverified"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class MatchType(enum.StrEnum):
    CONFIRMED = "confirmed"
    UNCERTAIN = "uncertain"
    REJECTED = "rejected"  # décision de l'analyste : ce n'est pas cet actif


class Scope(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Périmètre autorisé : aucune collecte en dehors (principe n° 4)."""

    __tablename__ = "scopes"
    __table_args__ = (
        UniqueConstraint("org_id", "name"),
        CheckConstraint("rate_limit BETWEEN 1 AND 1000", name="rate_limit_range"),
    )

    name: Mapped[str] = mapped_column(String(200))
    # Entrées : IP, réseau CIDR, domaine exact, « *.domaine » (sous-domaines).
    targets: Mapped[list[str]] = mapped_column(JSONB)
    exclusions: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    rate_limit: Mapped[int] = mapped_column(Integer, default=10, server_default="10")  # req/s
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class Observation(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "observations"
    __table_args__ = (UniqueConstraint("org_id", "dedup_key"),)

    source_tool: Mapped[str] = mapped_column(String(50))
    connector_version: Mapped[str] = mapped_column(String(50))
    type: Mapped[ObservationType] = mapped_column(str_enum(ObservationType, "observation_type"))
    dedup_key: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(String(253), index=True)
    port: Mapped[int | None] = mapped_column(Integer)
    identifier: Mapped[str] = mapped_column(String(200))
    title: Mapped[str | None] = mapped_column(String(300))
    severity: Mapped[Severity] = mapped_column(str_enum(Severity, "severity"), index=True)
    status: Mapped[ObservationStatus] = mapped_column(
        str_enum(ObservationStatus, "observation_status"),
        default=ObservationStatus.OPEN,
        server_default=ObservationStatus.OPEN.value,
    )
    normalized: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    raw_ref: Mapped[str | None] = mapped_column(String(500))
    sha256: Mapped[str | None] = mapped_column(String(64))
    confidence: Mapped[Confidence] = mapped_column(str_enum(Confidence, "confidence"))
    verification: Mapped[Verification] = mapped_column(
        str_enum(Verification, "verification"),
        default=Verification.UNVERIFIED,
        server_default=Verification.UNVERIFIED.value,
    )
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    scope_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scopes.id", ondelete="SET NULL"), index=True
    )


class ObservationSighting(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Chaque réception d'une observation : la provenance n'est jamais écrasée (principe n° 3)."""

    __tablename__ = "observation_sightings"

    observation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("observations.id", ondelete="CASCADE"), index=True
    )
    source_tool: Mapped[str] = mapped_column(String(50))
    connector_version: Mapped[str] = mapped_column(String(50))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    raw_ref: Mapped[str | None] = mapped_column(String(500))
    sha256: Mapped[str | None] = mapped_column(String(64))
    scope_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("scopes.id", ondelete="SET NULL"))
    ingested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class ObservationMatch(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "observation_matches"
    __table_args__ = (UniqueConstraint("observation_id", "asset_id"),)

    observation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("observations.id", ondelete="CASCADE"), index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    match_type: Mapped[MatchType] = mapped_column(str_enum(MatchType, "match_type"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )  # null = rattachement automatique
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
