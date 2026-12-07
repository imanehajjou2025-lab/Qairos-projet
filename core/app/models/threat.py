"""Q-THREAT : catalogue de vulnérabilités (global) et constats techniques (par organisation)."""

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, OrgScopedMixin, TimestampMixin, str_enum


class CveRecord(IdMixin, TimestampMixin, Base):
    """Fiche CVE de référence (commune à toutes les organisations)."""

    __tablename__ = "cve_records"

    cve_id: Mapped[str] = mapped_column(String(30), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    cvss_score: Mapped[float | None] = mapped_column(Float)
    published: Mapped[date | None] = mapped_column(Date)
    # Plages affectées : [{vendor, product, start_incl, start_excl, end_incl, end_excl}]
    affected: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    reference_import_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reference_imports.id", ondelete="SET NULL")
    )


class KevEntry(IdMixin, TimestampMixin, Base):
    """Vulnérabilité exploitée activement (catalogue KEV de la CISA)."""

    __tablename__ = "kev_entries"

    cve_id: Mapped[str] = mapped_column(String(30), unique=True)
    date_added: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    ransomware_use: Mapped[bool] = mapped_column(default=False, server_default="false")
    reference_import_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reference_imports.id", ondelete="SET NULL")
    )


class EpssScore(IdMixin, TimestampMixin, Base):
    """Probabilité d'exploitation (EPSS) à une date donnée."""

    __tablename__ = "epss_scores"

    cve_id: Mapped[str] = mapped_column(String(30), unique=True)
    score: Mapped[float] = mapped_column(Float)
    percentile: Mapped[float | None] = mapped_column(Float)
    scored_on: Mapped[date | None] = mapped_column(Date)
    reference_import_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reference_imports.id", ondelete="SET NULL")
    )


class Applicability(enum.StrEnum):
    DETECTED = "detected"  # signalé par un outil, pas encore évalué
    APPLICABLE = "applicable"
    UNCERTAIN = "uncertain"  # bannière seule, version inconnue… : à confirmer
    NOT_APPLICABLE = "not_applicable"


class FindingVerification(enum.StrEnum):
    UNVERIFIED = "unverified"
    CONFIRMED = "confirmed"  # décision humaine
    REJECTED = "rejected"


class FindingStatus(enum.StrEnum):
    OPEN = "open"
    FALSE_POSITIVE = "false_positive"
    ACCEPTED = "accepted"
    REMEDIATED = "remediated"


class TechnicalFinding(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Constat technique : une CVE sur un actif, avec trois états distincts
    (détecté par un outil · applicable selon les versions · vérifié par un humain)."""

    __tablename__ = "technical_findings"
    __table_args__ = (
        UniqueConstraint("org_id", "asset_id", "cve_id", "product", name="uq_finding_key"),
        Index("ix_technical_findings_priority", "org_id", "priority_score"),
    )

    asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    target: Mapped[str | None] = mapped_column(String(253))
    cve_id: Mapped[str] = mapped_column(String(30), index=True)
    product: Mapped[str] = mapped_column(String(200), default="", server_default="")
    version: Mapped[str | None] = mapped_column(String(100))
    applicability: Mapped[Applicability] = mapped_column(
        str_enum(Applicability, "finding_applicability")
    )
    verification: Mapped[FindingVerification] = mapped_column(
        str_enum(FindingVerification, "finding_verification"),
        default=FindingVerification.UNVERIFIED,
        server_default=FindingVerification.UNVERIFIED.value,
    )
    status: Mapped[FindingStatus] = mapped_column(
        str_enum(FindingStatus, "finding_status"),
        default=FindingStatus.OPEN,
        server_default=FindingStatus.OPEN.value,
    )
    reason: Mapped[str | None] = mapped_column(Text)
    sources: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    evidence_level: Mapped[str | None] = mapped_column(String(30))
    cvss_score: Mapped[float | None] = mapped_column(Float)
    in_kev: Mapped[bool] = mapped_column(default=False, server_default="false")
    epss: Mapped[float | None] = mapped_column(Float)
    priority_score: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    priority_band: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    priority_explanation: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decision_note: Mapped[str | None] = mapped_column(Text)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
